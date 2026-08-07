"""Save read orders: create supplier products, lines and deliveries, and keep status current."""
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import settings
from app.models import (
    CatalogItem, Supplier, SupplierDelivery, SupplierOrder, SupplierOrderLine, SupplierProduct, SupplierProductPart,
)
from app.models.enums import DeliveryKind, OrderLineKind, OrderSource, SupplierOrderStatus
from app.services.supplier.parse import ParsedOrder, whole_rupees


class DuplicateOrder(ValueError):
    """The order, or one of its deliveries, is already saved (for example pasted earlier)."""


async def get_supplier(db: AsyncSession) -> Supplier:
    supplier = await db.scalar(select(Supplier).where(Supplier.name == settings.SUPPLIER_NAME))
    if supplier is None:
        supplier = Supplier(name=settings.SUPPLIER_NAME, base_url=settings.SUPPLIER_BASE_URL)
        db.add(supplier)
        await db.flush()
    return supplier


WALLET_WORDS = ("wallet", "gift card")


def money_line_kind(description: str, amount: int) -> OrderLineKind:
    """How a line that is not a product starts out; the user can change it on the order page.
    Wallet payments are a way of paying; other negative lines are discounts; the rest are charges."""
    if any(word in description.lower() for word in WALLET_WORDS):
        return OrderLineKind.PAYMENT
    return OrderLineKind.DISCOUNT if amount < 0 else OrderLineKind.CHARGE


def status_of(parsed: ParsedOrder) -> tuple[SupplierOrderStatus, date | None]:
    """Received once every outgoing delivery has shipped; the latest shipping date counts.
    Cancelled deliveries are left out: the supplier replaces them with a new one."""
    if parsed.cancelled:
        return SupplierOrderStatus.CANCELLED, None
    if not any(line.is_product for line in parsed.lines):
        # Courses and other purchases with nothing to ship: done on the day they were bought.
        return SupplierOrderStatus.RECEIVED, parsed.order_date
    outgoing = [d for d in parsed.deliveries if not d.is_return and d.status.strip().lower() != "cancelled"]
    if not outgoing:
        return SupplierOrderStatus.ON_THE_WAY, None
    if all(d.shipped for d in outgoing):
        days = [d.delivery_date for d in outgoing if d.delivery_date]
        return SupplierOrderStatus.RECEIVED, max(days) if days else parsed.order_date
    return SupplierOrderStatus.ON_THE_WAY, None


def review_note(parsed: ParsedOrder, known: set[str] = frozenset()) -> str | None:
    """Something to check on a return the order did not have before (known: deliveries already saved)."""
    returns = [d.number for d in parsed.deliveries if d.is_return and d.number not in known]
    if returns:
        return (f"Has a return ({', '.join(returns)}). The order page does not say which items went back: "
                "correct the quantity of any line that was returned.")
    return None


async def _product(db: AsyncSession, supplier: Supplier, ref: str, name: str, size_ml: int | None) -> SupplierProduct:
    product = await db.scalar(select(SupplierProduct).where(
        SupplierProduct.supplier_id == supplier.id, SupplierProduct.external_ref == ref))
    if product is None:
        product = SupplierProduct(supplier_id=supplier.id, external_ref=ref, name=name, size_ml=size_ml,
                                  not_for_business=False, parts=[])
        db.add(product)
        await db.flush()
    return product


async def _sync_deliveries(db: AsyncSession, supplier: Supplier, order: SupplierOrder, parsed: ParsedOrder) -> None:
    existing = {d.delivery_no: d for d in order.deliveries}
    for delivery in parsed.deliveries:
        row = existing.get(delivery.number)
        if row is None:
            other = await db.scalar(select(SupplierDelivery).where(
                SupplierDelivery.supplier_id == supplier.id, SupplierDelivery.delivery_no == delivery.number))
            if other is not None:
                continue  # already recorded on another order; save_order refuses that case for new orders
            row = SupplierDelivery(supplier_id=supplier.id, order_id=order.id, delivery_no=delivery.number,
                                   kind=DeliveryKind.RETURN if delivery.is_return else DeliveryKind.OUTGOING,
                                   status=delivery.status, delivery_date=delivery.delivery_date)
            db.add(row)
            order.deliveries.append(row)
        else:
            row.status, row.delivery_date = delivery.status, delivery.delivery_date


async def save_order(db: AsyncSession, parsed: ParsedOrder, source: OrderSource) -> tuple[SupplierOrder, bool]:
    """Create the order, or refresh the deliveries and status of one still on the way.
    Returns (order, created). Received and cancelled orders are never changed by a sync,
    so corrections made by hand stay."""
    supplier = await get_supplier(db)
    order = await db.scalar(select(SupplierOrder).where(
        SupplierOrder.supplier_id == supplier.id, SupplierOrder.reference == parsed.reference))

    if order is not None:
        if source != OrderSource.SYNC:
            raise DuplicateOrder(f"{parsed.reference} is already saved")
        if order.status == SupplierOrderStatus.ON_THE_WAY:
            known = {d.delivery_no for d in order.deliveries}
            await _sync_deliveries(db, supplier, order, parsed)
            order.status, order.received_on = status_of(parsed)
            # Only a return seen for the first time asks for a check: one already checked stays checked.
            order.needs_review = order.needs_review or review_note(parsed, known)
        return order, False

    numbers = [d.number for d in parsed.deliveries]
    if numbers:
        clash = await db.scalar(select(SupplierDelivery).where(
            SupplierDelivery.supplier_id == supplier.id, SupplierDelivery.delivery_no.in_(numbers)))
        if clash is not None:
            owner = await db.get(SupplierOrder, clash.order_id)
            raise DuplicateOrder(f"Delivery {clash.delivery_no} is already in {owner.reference}")

    status, received_on = status_of(parsed)
    if source == OrderSource.PASTE and status == SupplierOrderStatus.ON_THE_WAY and not parsed.deliveries:
        # A pasted order without delivery details: the user pastes what has arrived.
        status, received_on = SupplierOrderStatus.RECEIVED, parsed.order_date
    order = SupplierOrder(
        supplier_id=supplier.id, reference=parsed.reference, external_id=parsed.external_id,
        order_date=parsed.order_date, status=status, received_on=received_on, total=whole_rupees(parsed.total),
        source=source, needs_review=review_note(parsed), lines=[], deliveries=[],
    )
    db.add(order)
    await db.flush()
    lines = []
    for position, line in enumerate(parsed.lines, start=1):
        if line.is_product:
            product = await _product(db, supplier, line.product_ref, line.description, line.size_ml)
            lines.append(SupplierOrderLine(order_id=order.id, position=position, kind=OrderLineKind.PRODUCT,
                                           supplier_product_id=product.id, description=line.description,
                                           quantity=line.quantity, unit_cost=whole_rupees(line.unit_price)))
        else:
            amount = whole_rupees(line.amount)
            lines.append(SupplierOrderLine(order_id=order.id, position=position,
                                           kind=money_line_kind(line.description, amount),
                                           description=line.description, quantity=1, unit_cost=amount))
    order.lines.extend(lines)
    await _sync_deliveries(db, supplier, order, parsed)
    return order, True


async def vendor_names(db: AsyncSession) -> dict[str, str]:
    """Vendor id to name."""
    return dict((await db.execute(select(Supplier.id, Supplier.name))).all())


async def vendor_named(db: AsyncSession, name: str) -> Supplier:
    """The vendor with this name, ignoring case, created on first use."""
    name = name.strip()
    vendor = await db.scalar(select(Supplier).where(func.lower(Supplier.name) == name.lower()))
    if vendor is None:
        vendor = Supplier(name=name)
        db.add(vendor)
        await db.flush()
    return vendor


async def save_purchase(db: AsyncSession, vendor: Supplier, purchased_on: date, reference: str | None,
                        lines: list[tuple[CatalogItem, int, int]]) -> SupplierOrder:
    """A purchase typed in by hand: (item, quantity, unit cost) lines, received on the day bought.
    The user picks each catalog item, so its product is matched from the start."""
    reference = (reference or "").strip() or f"Bought {purchased_on:%d %b %Y}"
    taken = set(await db.scalars(select(SupplierOrder.reference).where(SupplierOrder.supplier_id == vendor.id)))
    if reference in taken:
        reference = next(f"{reference} ({n})" for n in range(2, len(taken) + 3) if f"{reference} ({n})" not in taken)
    order = SupplierOrder(supplier_id=vendor.id, reference=reference, order_date=purchased_on,
                          status=SupplierOrderStatus.RECEIVED, received_on=purchased_on,
                          total=sum(quantity * cost for _, quantity, cost in lines), source=OrderSource.MANUAL,
                          lines=[], deliveries=[])
    db.add(order)
    await db.flush()
    for position, (item, quantity, cost) in enumerate(lines, start=1):
        product = await _product(db, vendor, f"catalog:{item.id}", item.name, item.size_ml)
        if not product.parts:
            product.parts.append(SupplierProductPart(catalog_item_id=item.id, position=1, quantity=1))
        order.lines.append(SupplierOrderLine(order_id=order.id, position=position, kind=OrderLineKind.PRODUCT,
                                             supplier_product_id=product.id,
                                             description=f"{item.name} {item.size_ml}ml" if item.size_ml else item.name,
                                             quantity=quantity, unit_cost=cost))
    return order
