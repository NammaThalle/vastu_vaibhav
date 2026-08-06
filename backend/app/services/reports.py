"""Reports for the owner and the accountant, worked out from charges, payments, purchases and stock.
Nothing is stored. Every report is a table: columns, rows, and a totals row, so one screen, one PDF
template and one CSV writer serve them all.

Sales count on the charge date (what was earned) and receipts on the payment date (what was
collected). Voided charges and payments and cancelled orders are left out, and each report says
how many it left out."""
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import (
    CatalogItem, Charge, Client, Payment, Property, StockAdjustment, SupplierOrder,
)
from app.models.enums import (
    AdjustmentKind, ChargeKind, ItemKind, OrderLineKind, PaymentMethod, SupplierOrderStatus,
)
from app.services.stock import (
    average_cost_on, cost_on, products_by_id, purchase_history, received_pieces, stock_levels,
)
from app.services.supplier.store import vendor_names


@dataclass
class Column:
    key: str
    label: str
    kind: str = "text"   # text, date, month (YYYY-MM), money or int


@dataclass
class Report:
    name: str
    title: str
    start: date
    end: date
    columns: list[Column]
    rows: list[dict]
    totals: dict = field(default_factory=dict)
    notes: list[str] = field(default_factory=list)


def fiscal_year_bounds(day: date) -> tuple[date, date]:
    """First and last day of the Indian financial year (April to March) that contains the day."""
    start = date(day.year if day.month >= 4 else day.year - 1, 4, 1)
    return start, date(start.year + 1, 3, 31)


def month_of(day: date) -> str:
    return f"{day:%Y-%m}"


def _totals(rows: list[dict], *keys: str) -> dict:
    return {key: sum(row.get(key) or 0 for row in rows) for key in keys}


# Sales

async def sales(db: AsyncSession, start: date, end: date) -> Report:
    rows = await db.execute(
        select(Charge, Property, Client, CatalogItem.kind)
        .join(Property, Property.id == Charge.property_id).join(Client, Client.id == Property.client_id)
        .outerjoin(CatalogItem, CatalogItem.id == Charge.catalog_item_id)
        .where(Charge.charge_date.between(start, end), Charge.voided_at.is_(None))
        .order_by(Charge.charge_date, Client.name, Charge.created_at))
    out = []
    for charge, prop, client, item_kind in rows:
        kind = "discount" if charge.kind == ChargeKind.DISCOUNT else "goods" if item_kind == ItemKind.REMEDY else "services"
        out.append({"date": charge.charge_date, "client": client.name, "property": prop.label,
                    "description": charge.description, "note": charge.note or "", "quantity": charge.quantity,
                    "rate": charge.unit_price, "amount": charge.signed_amount, "type": kind})
    voided = await db.scalar(select(func.count()).select_from(Charge).where(
        Charge.charge_date.between(start, end), Charge.voided_at.is_not(None)))
    return Report(
        "sales", "Sales register", start, end,
        [Column("date", "Date", "date"), Column("client", "Client"), Column("property", "Property"),
         Column("description", "Description"), Column("note", "Where"), Column("quantity", "Qty", "int"),
         Column("rate", "Rate", "money"), Column("amount", "Amount", "money"), Column("type", "Type")],
        out, _totals(out, "amount"),
        [f"Type is goods (remedies), services (everything else) or a discount, which is negative.",
         *([f"{voided} voided line{'s' if voided != 1 else ''} left out."] if voided else [])])


# Receipts

async def receipts(db: AsyncSession, start: date, end: date) -> Report:
    rows = await db.execute(
        select(Payment, Property, Client).join(Property, Property.id == Payment.property_id)
        .join(Client, Client.id == Property.client_id)
        .where(Payment.paid_on.between(start, end), Payment.voided_at.is_(None))
        .order_by(Payment.paid_on, Payment.receipt_seq))
    out = [{"date": p.paid_on, "receipt": p.receipt_no, "client": c.name, "property": prop.label,
            "method": p.method.value.replace("_", " "), "reference": p.reference or "", "amount": p.amount}
           for p, prop, c in rows]
    voided = await db.scalar(select(func.count()).select_from(Payment).where(
        Payment.paid_on.between(start, end), Payment.voided_at.is_not(None)))
    return Report(
        "receipts", "Receipts register", start, end,
        [Column("date", "Date", "date"), Column("receipt", "Receipt"), Column("client", "Client"),
         Column("property", "Property"), Column("method", "Method"), Column("reference", "Reference"),
         Column("amount", "Amount", "money")],
        out, _totals(out, "amount"),
        [f"{voided} voided receipt{'s' if voided != 1 else ''} left out."] if voided else [])


# Dues

BUCKETS = (("current", 30), ("d31", 60), ("d61", 90))


async def dues(db: AsyncSession, start: date, end: date) -> Report:
    """What each property owed at the end of the period, by how old it is. Payments are taken
    against the oldest charges first, so what is left is the newest."""
    charges: dict[str, list[tuple[date, int]]] = defaultdict(list)
    for c in await db.scalars(select(Charge).where(Charge.charge_date <= end, Charge.voided_at.is_(None))):
        charges[c.property_id].append((c.charge_date, c.signed_amount))
    paid: dict[str, int] = defaultdict(int)
    for p in await db.scalars(select(Payment).where(Payment.paid_on <= end, Payment.voided_at.is_(None))):
        paid[p.property_id] += p.amount
    clients = {c.id: c for c in await db.scalars(select(Client))}
    out = []
    for prop in await db.scalars(select(Property)):
        entries = charges.get(prop.id, [])
        owed = sum(amount for _, amount in entries) - paid.get(prop.id, 0)
        if owed <= 0:
            continue
        row = {"client": clients[prop.client_id].name, "property": prop.label, "phone": clients[prop.client_id].phone or "",
               "last_charge": max(day for day, _ in entries), "current": 0, "d31": 0, "d61": 0, "d90": 0, "due": owed}
        left = owed
        for day, amount in sorted(entries, reverse=True):
            take = min(left, amount) if amount > 0 else 0
            if take:
                age = (end - day).days
                bucket = next((key for key, limit in BUCKETS if age <= limit), "d90")
                row[bucket] += take
                left -= take
        out.append(row)
    out.sort(key=lambda r: -r["due"])
    return Report(
        "dues", "Dues by age", start, end,
        [Column("client", "Client"), Column("property", "Property"), Column("phone", "Phone"),
         Column("last_charge", "Last charge", "date"), Column("current", "0 to 30 days", "money"),
         Column("d31", "31 to 60", "money"), Column("d61", "61 to 90", "money"), Column("d90", "Over 90", "money"),
         Column("due", "Due", "money")],
        out, _totals(out, "current", "d31", "d61", "d90", "due"),
        [f"As at {end:%d %b %Y}. Age counts from the charge date; payments clear the oldest charges first."])


# Purchases

async def purchases(db: AsyncSession, start: date, end: date) -> Report:
    products = await products_by_id(db)
    orders = await db.scalars(
        select(SupplierOrder).where(SupplierOrder.order_date.between(start, end),
                                    SupplierOrder.status != SupplierOrderStatus.CANCELLED)
        .order_by(SupplierOrder.order_date, SupplierOrder.reference))
    vendors = await vendor_names(db)
    out = []
    for order in orders:
        row = {"date": order.order_date, "vendor": vendors[order.supplier_id], "reference": order.reference,
               "source": order.source.value, "status": order.status.value.replace("_", " "),
               "business": 0, "personal": 0, "unmatched": 0, "discounts": 0, "delivery": 0}
        for line in order.lines:
            if line.kind == OrderLineKind.PRODUCT:
                product = products[line.supplier_product_id]
                key = "business" if product.parts else "personal" if product.not_for_business else "unmatched"
                row[key] += line.amount
            elif line.kind == OrderLineKind.DISCOUNT:
                row["discounts"] += line.amount
            elif line.kind == OrderLineKind.CHARGE:
                row["delivery"] += line.amount
        row["net"] = row["business"] + row["personal"] + row["unmatched"] + row["discounts"] + row["delivery"]
        out.append(row)
    return Report(
        "purchases", "Purchases register", start, end,
        [Column("date", "Date", "date"), Column("vendor", "Vendor"), Column("reference", "Reference"),
         Column("source", "Source"), Column("status", "Status"), Column("business", "Remedies", "money"),
         Column("personal", "Not for business", "money"), Column("unmatched", "Not matched yet", "money"),
         Column("discounts", "Discounts", "money"), Column("delivery", "Delivery", "money"),
         Column("net", "Net", "money")],
        out, _totals(out, "business", "personal", "unmatched", "discounts", "delivery", "net"),
        ["Net is items less discounts plus delivery, by order date. How an order was paid (eWallet, an advance) is not shown.",
         "Items marked not for business are included in net, in their own column."])


# Earnings on remedies

async def earnings(db: AsyncSession, start: date, end: date, history: dict | None = None) -> Report:
    history = history if history is not None else await purchase_history(db)
    names = {i.id: i for i in await db.scalars(select(CatalogItem).where(CatalogItem.kind == ItemKind.REMEDY))}
    groups: dict[tuple[str, str], dict] = {}
    rows = await db.scalars(select(Charge).where(
        Charge.charge_date.between(start, end), Charge.voided_at.is_(None), Charge.kind == ChargeKind.CHARGE,
        Charge.catalog_item_id.in_(list(names))).order_by(Charge.charge_date))
    for charge in rows:
        item = names[charge.catalog_item_id]
        key = (month_of(charge.charge_date), item.id)
        row = groups.setdefault(key, {
            "month": month_of(charge.charge_date), "remedy": item.label,
            "quantity": 0, "sales": 0, "cost": 0, "earned": 0, "no_cost": 0})
        row["quantity"] += charge.quantity
        row["sales"] += charge.amount
        cost = cost_on(history.get(item.id, []), charge.charge_date)
        if cost is None:
            row["no_cost"] += charge.quantity
        else:
            row["cost"] += cost * charge.quantity
            row["earned"] += charge.amount - cost * charge.quantity
    out = sorted(groups.values(), key=lambda r: (r["month"], r["remedy"]))
    return Report(
        "earnings", "Profit on remedies", start, end,
        [Column("month", "Month", "month"), Column("remedy", "Remedy"), Column("quantity", "Sold", "int"),
         Column("sales", "Sales", "money"), Column("cost", "Cost", "money"), Column("earned", "Profit", "money"),
         Column("no_cost", "Sold with no cost known", "int")],
        out, _totals(out, "quantity", "sales", "cost", "earned", "no_cost"),
        ["Cost is the cost in the latest purchase on or before each sale. Discounts on the bill are not taken off here.",
         "Pieces sold before any purchase is recorded have no cost and are left out of profit."])


# Home use

async def home_use(db: AsyncSession, start: date, end: date, history: dict | None = None) -> Report:
    history = history if history is not None else await purchase_history(db)
    names = {i.id: i for i in await db.scalars(select(CatalogItem))}
    rows = await db.scalars(select(StockAdjustment).where(
        StockAdjustment.kind == AdjustmentKind.HOME, StockAdjustment.adjusted_on.between(start, end))
        .order_by(StockAdjustment.adjusted_on, StockAdjustment.created_at))
    out = []
    for adj in rows:
        item = names[adj.catalog_item_id]
        unit = cost_on(history.get(item.id, []), adj.adjusted_on)
        out.append({"date": adj.adjusted_on, "remedy": item.label,
                    "quantity": adj.quantity, "unit_cost": unit, "cost": unit * adj.quantity if unit is not None else 0,
                    "note": adj.reason or ""})
    return Report(
        "home_use", "Goods taken for own use", start, end,
        [Column("date", "Date", "date"), Column("remedy", "Remedy"), Column("quantity", "Qty", "int"),
         Column("unit_cost", "Unit cost", "money"), Column("cost", "Cost", "money"), Column("note", "Note")],
        out, _totals(out, "quantity", "cost"),
        ["Valued at the cost in the latest purchase on or before the day. Not a sale."])


# Stock movement

async def stock_movement(db: AsyncSession, start: date, end: date, history: dict | None = None) -> Report:
    products = await products_by_id(db)
    history = history if history is not None else await purchase_history(db, products)
    items = {i.id: i for i in await db.scalars(select(CatalogItem).where(CatalogItem.kind == ItemKind.REMEDY))}
    opening = await stock_levels(db, as_of=start - timedelta(days=1), products=products, history=history)
    closing = await stock_levels(db, as_of=end, products=products, history=history)
    got: dict[str, int] = defaultdict(int)
    for item_id, lots in (await received_pieces(db, products)).items():
        got[item_id] = sum(q for day, q in lots if start <= day <= end)
    sold: dict[str, int] = defaultdict(int)
    for c in await db.scalars(select(Charge).where(
            Charge.charge_date.between(start, end), Charge.voided_at.is_(None), Charge.kind == ChargeKind.CHARGE,
            Charge.catalog_item_id.in_(list(items)))):
        sold[c.catalog_item_id] += c.quantity
    home: dict[str, int] = defaultdict(int)
    for a in await db.scalars(select(StockAdjustment).where(
            StockAdjustment.kind == AdjustmentKind.HOME, StockAdjustment.adjusted_on.between(start, end))):
        home[a.catalog_item_id] += a.quantity
    out = []
    for item_id, item in sorted(items.items(), key=lambda kv: (kv[1].name, kv[1].size_ml or 0)):
        open_, close = opening[item_id].in_stock, closing[item_id].in_stock
        other = close - open_ - got[item_id] + sold[item_id] + home[item_id]
        if not any((open_, close, got[item_id], sold[item_id], home[item_id], other)):
            continue
        average = average_cost_on(history.get(item_id, []), end)
        out.append({"remedy": item.label, "opening": open_,
                    "received": got[item_id], "sold": sold[item_id], "home": home[item_id], "other": other,
                    "closing": close, "average_cost": average,
                    "value": max(close, 0) * average if average is not None else 0})
    return Report(
        "stock", "Stock movement", start, end,
        [Column("remedy", "Remedy"), Column("opening", "Opening", "int"), Column("received", "Received", "int"),
         Column("sold", "Sold", "int"), Column("home", "Used at home", "int"), Column("other", "Counts and corrections", "int"),
         Column("closing", "Closing", "int"), Column("average_cost", "Average cost", "money"), Column("value", "Value", "money")],
        out, _totals(out, "opening", "received", "sold", "home", "other", "closing", "value"),
        ["Opening and closing follow the last stock count before each date. Counts and corrections is what a count changed.",
         "Value is closing pieces at the average cost of every purchase up to the end date; negative stock is valued at zero."])


# Summary and month by month

async def summary(db: AsyncSession, start: date, end: date) -> Report:
    history = await purchase_history(db)
    sale, receipt, due, buy, earn, home, stock = (
        await sales(db, start, end), await receipts(db, start, end), await dues(db, start, end),
        await purchases(db, start, end), await earnings(db, start, end, history), await home_use(db, start, end, history),
        await stock_movement(db, start, end, history))
    goods = sum(r["amount"] for r in sale.rows if r["type"] == "goods")
    services = sum(r["amount"] for r in sale.rows if r["type"] == "services")
    discounts = sum(r["amount"] for r in sale.rows if r["type"] == "discount")
    by_method: dict[str, int] = defaultdict(int)
    for r in receipt.rows:
        by_method[r["method"]] += r["amount"]
    rows = [{"key": "goods", "label": "Sales of goods (remedies)", "amount": goods},
            {"key": "services", "label": "Sales of services", "amount": services},
            {"key": "discounts", "label": "Discounts", "amount": discounts},
            {"key": "net_sales", "label": "Sales after discounts", "amount": goods + services + discounts}]
    rows += [{"key": f"collected_{method}", "label": f"Received by {method}", "amount": by_method[method]}
             for method in (m.value.replace("_", " ") for m in PaymentMethod) if by_method[method]]
    rows += [{"key": "collected", "label": "Money received", "amount": receipt.totals["amount"]},
             {"key": "dues", "label": "Money pending at the end", "amount": due.totals["due"]},
             {"key": "purchases", "label": "Purchases, net", "amount": buy.totals["net"]},
             {"key": "earned", "label": "Profit on remedies sold", "amount": earn.totals["earned"]},
             {"key": "home_use", "label": "Goods taken for own use, at cost", "amount": home.totals["cost"]},
             {"key": "stock_value", "label": "Closing stock, at average cost", "amount": stock.totals["value"]}]
    return Report("summary", "Summary", start, end, [Column("label", "Item"), Column("amount", "Amount", "money")],
                  rows, {}, ["Sales count on the date they were charged, and money received on the date it was paid."])


def _months(start: date, end: date) -> list[str]:
    months, day = [], date(start.year, start.month, 1)
    while day <= end:
        months.append(month_of(day))
        day = date(day.year + (day.month == 12), day.month % 12 + 1, 1)
    return months


async def monthly(db: AsyncSession, start: date, end: date) -> Report:
    sale, receipt, buy, earn = (await sales(db, start, end), await receipts(db, start, end),
                                await purchases(db, start, end), await earnings(db, start, end))
    table = {m: {"month": m, "sales": 0, "discounts": 0, "net": 0, "collected": 0, "purchases": 0, "earned": 0}
             for m in _months(start, end)}
    for r in sale.rows:
        row = table[month_of(r["date"])]
        row["discounts" if r["type"] == "discount" else "sales"] += r["amount"]
        row["net"] += r["amount"]
    for r in receipt.rows:
        table[month_of(r["date"])]["collected"] += r["amount"]
    for r in buy.rows:
        table[month_of(r["date"])]["purchases"] += r["net"]
    for r in earn.rows:
        table[r["month"]]["earned"] += r["earned"]
    rows = list(table.values())
    return Report("monthly", "Month by month", start, end,
                  [Column("month", "Month", "month"), Column("sales", "Sales", "money"), Column("discounts", "Discounts", "money"),
                   Column("net", "Sales after discounts", "money"), Column("collected", "Money received", "money"),
                   Column("purchases", "Purchases", "money"), Column("earned", "Profit on remedies", "money")],
                  rows, _totals(rows, "sales", "discounts", "net", "collected", "purchases", "earned"))


REPORTS = {
    "summary": summary, "monthly": monthly, "sales": sales, "receipts": receipts, "dues": dues,
    "purchases": purchases, "earnings": earnings, "stock": stock_movement, "home_use": home_use,
}


def default_period(today: date) -> tuple[date, date]:
    """The financial year so far."""
    return fiscal_year_bounds(today)[0], today
