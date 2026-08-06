"""Stock and cost per remedy, derived from counts, supplier orders and bills. Nothing is stored.

stock = last count + bottles received since + added since - removed since - billed since

A count taken on a day includes everything dated that day, so only later events move it.
Without any count, stock starts at zero and can go negative: that is the prompt to count.
Cost comes from purchases: every order that is not cancelled, received or on the way, from
the supplier sync, a paste, or a purchase recorded by hand from another vendor. An order's
discounts and charges are spread over its products in proportion to their amounts; payment
lines (eWallet, an advance) are how it was paid and change nothing. The cost of an item on a
day is its unit cost in the latest purchase ordered on or before that day: the catalog shows
today's, and a sale's earnings use the one from the day of the sale.
"""
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    CatalogItem, Charge, Quote, StockAdjustment, SupplierOrder, SupplierOrderLine, SupplierProduct,
)
from app.models.enums import AdjustmentKind, ChargeKind, ItemKind, OrderLineKind, SupplierOrderStatus


def low_stock_level() -> int:
    return int(settings.APP_CONFIG.get("stock", {}).get("lowStockAt", 3))


@dataclass(frozen=True)
class StockLevel:
    catalog_item_id: str
    in_stock: int
    counted_on: date | None
    received: int        # since the last count (or ever, without a count)
    on_the_way: int      # in orders placed but not received yet
    billed: int          # since the last count (or ever)
    latest_cost: int | None   # unit cost in the latest purchase
    margin: int | None        # list price minus latest cost
    low: bool


@dataclass(frozen=True)
class Purchase:
    day: date            # the order date: the price is agreed when the order is placed
    unit_cost: int       # after the order's discounts and charges
    quantity: int = 1    # pieces of the item in the order, to weight an average


def cost_factor(lines: Iterable[SupplierOrderLine]) -> Decimal:
    """What each rupee of products really cost once the order's discounts and charges are spread over them."""
    lines = list(lines)
    products = sum(line.amount for line in lines if line.kind == OrderLineKind.PRODUCT)
    adjustments = sum(line.amount for line in lines if line.kind in (OrderLineKind.DISCOUNT, OrderLineKind.CHARGE))
    return Decimal(products + adjustments) / products if products > 0 else Decimal(1)


async def products_by_id(db: AsyncSession) -> dict[str, SupplierProduct]:
    return {p.id: p for p in await db.scalars(select(SupplierProduct))}


async def purchase_history(db: AsyncSession, products: dict[str, SupplierProduct] | None = None) -> dict[str, list[Purchase]]:
    """Unit cost per catalog item in each purchase, oldest first. A set's price is shared
    equally over the pieces in it."""
    products = products if products is not None else await products_by_id(db)
    orders = await db.scalars(select(SupplierOrder).where(SupplierOrder.status != SupplierOrderStatus.CANCELLED)
                              .order_by(SupplierOrder.order_date, SupplierOrder.created_at))
    history: dict[str, list[Purchase]] = defaultdict(list)
    for order in orders:
        factor = cost_factor(order.lines)
        spent: dict[str, Decimal] = defaultdict(Decimal)
        bought: dict[str, int] = defaultdict(int)
        for line in order.lines:
            product = products.get(line.supplier_product_id)
            if line.kind != OrderLineKind.PRODUCT or product is None or not line.quantity:
                continue
            for part in product.parts:
                spent[part.catalog_item_id] += line.amount * factor * part.quantity / product.pieces
                bought[part.catalog_item_id] += line.quantity * part.quantity
        for item_id, quantity in bought.items():
            history[item_id].append(Purchase(order.order_date, round(spent[item_id] / quantity), quantity))
    return history


def cost_on(purchases: list[Purchase], day: date) -> int | None:
    """Unit cost in the latest purchase on or before the day; None before the first purchase."""
    earlier = [p.unit_cost for p in purchases if p.day <= day]
    return earlier[-1] if earlier else None


def average_cost_on(purchases: list[Purchase], day: date) -> int | None:
    """Weighted average unit cost of every purchase ordered on or before the day, for valuing stock."""
    earlier = [p for p in purchases if p.day <= day]
    pieces = sum(p.quantity for p in earlier)
    return round(sum(p.unit_cost * p.quantity for p in earlier) / pieces) if pieces else None


@dataclass(frozen=True)
class _Event:
    day: date
    order: int           # tie-breaker within a day for adjustments
    delta: int


async def received_pieces(db: AsyncSession, products: dict[str, SupplierProduct] | None = None,
                          as_of: date | None = None) -> dict[str, list[tuple[date, int]]]:
    """Pieces per catalog item and the day each lot was received (orders still on the way are not stock)."""
    products = products if products is not None else await products_by_id(db)
    received: dict[str, list[tuple[date, int]]] = defaultdict(list)
    rows = await db.execute(
        select(SupplierOrderLine.quantity, SupplierOrderLine.supplier_product_id, SupplierOrder.received_on)
        .join(SupplierOrder, SupplierOrderLine.order_id == SupplierOrder.id)
        .where(SupplierOrderLine.kind == OrderLineKind.PRODUCT, SupplierOrder.status == SupplierOrderStatus.RECEIVED))
    for qty, product_id, received_on in rows:
        if as_of and received_on > as_of:
            continue
        for part in products[product_id].parts:
            received[part.catalog_item_id].append((received_on, qty * part.quantity))
    return received


async def stock_levels(db: AsyncSession, as_of: date | None = None, *,
                       products: dict[str, SupplierProduct] | None = None,
                       history: dict[str, list[Purchase]] | None = None) -> dict[str, StockLevel]:
    """Stock now, or as it stood at the end of a day (as_of) for reports. A caller that asks
    several times passes the products and purchase history it already has."""
    items = list(await db.scalars(select(CatalogItem).where(CatalogItem.kind == ItemKind.REMEDY)))
    ids = {item.id for item in items}

    counts: dict[str, StockAdjustment] = {}
    changes: dict[str, list[StockAdjustment]] = defaultdict(list)
    adjustments = select(StockAdjustment).order_by(StockAdjustment.adjusted_on, StockAdjustment.created_at)
    if as_of:
        adjustments = adjustments.where(StockAdjustment.adjusted_on <= as_of)
    for adj in await db.scalars(adjustments):
        if adj.kind == AdjustmentKind.COUNT:
            counts[adj.catalog_item_id] = adj   # the latest wins, given the ordering
        else:
            changes[adj.catalog_item_id].append(adj)

    products = products if products is not None else await products_by_id(db)
    received = await received_pieces(db, products, as_of)
    coming: dict[str, int] = defaultdict(int)
    for qty, product_id in await db.execute(
            select(SupplierOrderLine.quantity, SupplierOrderLine.supplier_product_id)
            .join(SupplierOrder, SupplierOrderLine.order_id == SupplierOrder.id)
            .where(SupplierOrderLine.kind == OrderLineKind.PRODUCT, SupplierOrder.status == SupplierOrderStatus.ON_THE_WAY)):
        for part in products[product_id].parts:
            coming[part.catalog_item_id] += qty * part.quantity
    history = history if history is not None else await purchase_history(db, products)

    billed: dict[str, list[tuple[date, int]]] = defaultdict(list)
    sold_query = select(Charge).where(
        Charge.catalog_item_id.in_(ids), Charge.voided_at.is_(None), Charge.kind == ChargeKind.CHARGE)
    if as_of:
        sold_query = sold_query.where(Charge.charge_date <= as_of)
    for charge in await db.scalars(sold_query):
        billed[charge.catalog_item_id].append((charge.charge_date, charge.quantity))

    levels = {}
    threshold = low_stock_level()
    for item in items:
        count = counts.get(item.id)
        since = count.adjusted_on if count else None
        after = (lambda day: since is None or day > since)
        got = sum(q for day, q in received[item.id] if after(day))
        sold = sum(q for day, q in billed[item.id] if after(day))
        moved = 0
        for adj in changes[item.id]:
            later = count is None or (adj.adjusted_on, adj.created_at) > (count.adjusted_on, count.created_at)
            if later:
                moved += adj.quantity if adj.kind == AdjustmentKind.ADD else -adj.quantity
        in_stock = (count.quantity if count else 0) + got - sold + moved
        known = [p for p in history[item.id] if as_of is None or p.day <= as_of]
        latest = known[-1].unit_cost if known else None
        levels[item.id] = StockLevel(
            catalog_item_id=item.id, in_stock=in_stock, counted_on=since, received=got, on_the_way=coming[item.id],
            billed=sold,
            latest_cost=latest, margin=item.unit_price - latest if latest is not None else None,
            low=item.is_active and in_stock <= threshold,
        )
    return levels


async def needed_for_quotes(db: AsyncSession) -> dict[str, int]:
    """Remedies on approved quotes that are not on the bill yet: promised, not yet installed."""
    needed: dict[str, int] = defaultdict(int)
    quotes = await db.scalars(select(Quote).where(Quote.approved_on.is_not(None), Quote.voided_at.is_(None)))
    remedies = set(await db.scalars(select(CatalogItem.id).where(CatalogItem.kind == ItemKind.REMEDY)))
    for quote in quotes:
        for line in quote.lines:
            if line.kind == ChargeKind.CHARGE and line.catalog_item_id in remedies and line.left_to_bill:
                needed[line.catalog_item_id] += line.left_to_bill
    return needed
