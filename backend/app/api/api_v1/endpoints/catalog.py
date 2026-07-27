from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select, union
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, get_or_404
from app.models import (
    CatalogGroup, CatalogItem, Charge, Client, Property, QuoteLine, StockAdjustment, SupplierProduct,
    SupplierProductPart,
)
from app.models.enums import AdjustmentKind
from app.schemas.catalog import (
    CatalogGroupIn, CatalogGroupOut, CatalogItemCreate, CatalogItemOut, CatalogItemUpdate, HomeUse, ItemUsage, ItemUse,
)
from app.services.stock import cost_on, purchase_history

router = APIRouter()

# Records that need their catalog item to stay: deleting it would rewrite history.
# Bill lines are copies of charges, so charges cover bills too.
USES = (Charge, QuoteLine, StockAdjustment)


async def items_in_use(db: DB) -> set[str]:
    query = union(*(select(model.catalog_item_id).where(model.catalog_item_id.is_not(None)) for model in USES))
    return set(await db.scalars(query))


def out(item: CatalogItem, used: set[str]) -> CatalogItemOut:
    return CatalogItemOut.model_validate(item).model_copy(update={"in_use": item.id in used})


# Groups

async def _group_or_400(db: DB, group_id: str | None) -> None:
    if group_id is not None and await db.get(CatalogGroup, group_id) is None:
        raise HTTPException(status_code=400, detail="That group does not exist")


@router.get("/groups", response_model=list[CatalogGroupOut])
async def list_groups(db: DB) -> list[CatalogGroup]:
    return list(await db.scalars(select(CatalogGroup).order_by(CatalogGroup.position, CatalogGroup.name)))


@router.post("/groups", response_model=CatalogGroupOut, status_code=201)
async def add_group(body: CatalogGroupIn, db: DB) -> CatalogGroup:
    if await db.scalar(select(CatalogGroup.id).where(func.lower(CatalogGroup.name) == body.name.strip().lower())):
        raise HTTPException(status_code=409, detail="There is already a group with that name")
    last = await db.scalar(select(func.max(CatalogGroup.position))) or 0
    group = CatalogGroup(name=body.name.strip(), printed_name=(body.printed_name or "").strip() or None, position=last + 1)
    db.add(group)
    await db.commit()
    return group


@router.patch("/groups/{group_id}", response_model=CatalogGroupOut)
async def update_group(group_id: str, body: CatalogGroupIn, db: DB) -> CatalogGroup:
    """Renaming the printed name changes quotes printed from now on; issued bills keep theirs."""
    group = await get_or_404(db, CatalogGroup, group_id)
    group.name, group.printed_name = body.name.strip(), (body.printed_name or "").strip() or None
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="There is already a group with that name")
    return group


@router.delete("/groups/{group_id}", status_code=204)
async def delete_group(group_id: str, db: DB) -> Response:
    group = await get_or_404(db, CatalogGroup, group_id)
    if await db.scalar(select(CatalogItem.id).where(CatalogItem.group_id == group.id).limit(1)):
        raise HTTPException(status_code=409, detail="Move its items to another group first")
    await db.delete(group)
    await db.commit()
    return Response(status_code=204)


# Items

@router.get("", response_model=list[CatalogItemOut])
async def list_catalog(db: DB, include_inactive: bool = False) -> list[CatalogItemOut]:
    query = select(CatalogItem).order_by(CatalogItem.kind, CatalogItem.name, CatalogItem.size_ml)
    if not include_inactive:
        query = query.where(CatalogItem.is_active.is_(True))
    used = await items_in_use(db)
    return [out(item, used) for item in await db.scalars(query)]


@router.get("/{item_id}/usage", response_model=ItemUsage)
async def item_usage(item_id: str, db: DB) -> ItemUsage:
    """Every client and property this item was charged to, with the note on each line and what
    it earned: its price minus the item's cost on the day of the charge."""
    item = await get_or_404(db, CatalogItem, item_id)
    rows = await db.execute(
        select(Charge, Property, Client)
        .join(Property, Property.id == Charge.property_id)
        .join(Client, Client.id == Property.client_id)
        .where(Charge.catalog_item_id == item.id)
        .order_by(Charge.charge_date.desc(), Charge.created_at.desc())
    )
    purchases = (await purchase_history(db)).get(item.id, [])

    def earned(charge: Charge) -> int | None:
        cost = cost_on(purchases, charge.charge_date)
        return None if charge.voided_at or cost is None else (charge.unit_price - cost) * charge.quantity

    uses = [ItemUse(charge_id=charge.id, charge_date=charge.charge_date, client_id=client.id, client_name=client.name,
                    property_id=prop.id, property_label=prop.label, quantity=charge.quantity,
                    unit_price=charge.unit_price, note=charge.note, voided=charge.voided_at is not None,
                    earned=earned(charge))
            for charge, prop, client in rows]
    active = [use for use in uses if not use.voided]
    home = await db.scalars(select(StockAdjustment).where(
        StockAdjustment.catalog_item_id == item.id, StockAdjustment.kind == AdjustmentKind.HOME)
        .order_by(StockAdjustment.adjusted_on.desc(), StockAdjustment.created_at.desc()))
    home_uses = [HomeUse(adjustment_id=adj.id, adjusted_on=adj.adjusted_on, quantity=adj.quantity, note=adj.reason,
                         cost=None if (cost := cost_on(purchases, adj.adjusted_on)) is None else cost * adj.quantity)
                 for adj in home]
    return ItemUsage(item=out(item, await items_in_use(db)), total_quantity=sum(use.quantity for use in active),
                     property_count=len({use.property_id for use in active}), uses=uses, home_uses=home_uses)


@router.post("", response_model=CatalogItemOut, status_code=201)
async def add_catalog_item(body: CatalogItemCreate, db: DB) -> CatalogItem:
    # The unique constraint cannot see duplicates without a size (SQLite treats NULLs as
    # distinct), so check by name here as well.
    same = await db.scalar(select(CatalogItem.id).where(
        CatalogItem.kind == body.kind,
        func.lower(CatalogItem.name) == body.name.strip().lower(),
        CatalogItem.size_ml.is_(None) if body.size_ml is None else CatalogItem.size_ml == body.size_ml,
    ))
    if same:
        raise HTTPException(status_code=409, detail="That item is already in the catalog")
    await _group_or_400(db, body.group_id)
    body.code = (body.code or "").strip().upper() or None
    item = CatalogItem(**body.model_dump())
    db.add(item)
    try:
        await db.commit()
    except IntegrityError:
        raise HTTPException(status_code=409, detail="That item is already in the catalog")
    return item


@router.patch("/{item_id}", response_model=CatalogItemOut)
async def update_catalog_item(item_id: str, body: CatalogItemUpdate, db: DB) -> CatalogItemOut:
    """Price changes apply to new charges only; past bills keep the price they were sold at."""
    item = await get_or_404(db, CatalogItem, item_id)
    await _group_or_400(db, body.group_id)
    if body.code is not None:
        body.code = body.code.strip().upper() or None
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    await db.commit()
    await db.refresh(item)
    return out(item, await items_in_use(db))


@router.delete("/{item_id}", status_code=204)
async def delete_catalog_item(item_id: str, db: DB) -> Response:
    """Delete an item that was never used. Supplier products holding it, alone or in a set,
    go back to the list of products to match. Items used on a charge, bill, quote or stock count can only be hidden."""
    item = await get_or_404(db, CatalogItem, item_id)
    if item.id in await items_in_use(db):
        raise HTTPException(status_code=409, detail=f"{item.name} is on past charges, bills, quotes or stock counts, "
                                                    "so it can only be hidden")
    holders = await db.scalars(select(SupplierProduct).join(SupplierProductPart)
                               .where(SupplierProductPart.catalog_item_id == item.id))
    for product in holders:
        product.parts.clear()
    await db.flush()
    await db.delete(item)
    await db.commit()
    return Response(status_code=204)
