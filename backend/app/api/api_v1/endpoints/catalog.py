from fastapi import APIRouter, HTTPException, Response
from sqlalchemy import func, select, union, update
from sqlalchemy.exc import IntegrityError

from app.api.deps import DB, get_or_404
from app.models import CatalogItem, Charge, QuoteLine, StockAdjustment, SupplierProduct
from app.schemas.catalog import CatalogItemCreate, CatalogItemOut, CatalogItemUpdate

router = APIRouter()

# Records that need their catalog item to stay: deleting it would rewrite history.
# Bill lines are copies of charges, so charges cover bills too.
USES = (Charge, QuoteLine, StockAdjustment)


async def items_in_use(db: DB) -> set[str]:
    query = union(*(select(model.catalog_item_id).where(model.catalog_item_id.is_not(None)) for model in USES))
    return set(await db.scalars(query))


def out(item: CatalogItem, used: set[str]) -> CatalogItemOut:
    return CatalogItemOut.model_validate(item).model_copy(update={"in_use": item.id in used})


@router.get("", response_model=list[CatalogItemOut])
async def list_catalog(db: DB, include_inactive: bool = False) -> list[CatalogItemOut]:
    query = select(CatalogItem).order_by(CatalogItem.kind, CatalogItem.name, CatalogItem.size_ml)
    if not include_inactive:
        query = query.where(CatalogItem.is_active.is_(True))
    used = await items_in_use(db)
    return [out(item, used) for item in await db.scalars(query)]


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
    for field, value in body.model_dump(exclude_unset=True).items():
        setattr(item, field, value)
    await db.commit()
    await db.refresh(item)
    return out(item, await items_in_use(db))


@router.delete("/{item_id}", status_code=204)
async def delete_catalog_item(item_id: str, db: DB) -> Response:
    """Delete an item that was never used. Supplier products matched to it go back to the
    list of products to match. Items used on a charge, bill, quote or stock count can only be hidden."""
    item = await get_or_404(db, CatalogItem, item_id)
    if item.id in await items_in_use(db):
        raise HTTPException(status_code=409, detail=f"{item.name} is on past charges, bills, quotes or stock counts, "
                                                    "so it can only be hidden")
    await db.execute(update(SupplierProduct).where(SupplierProduct.catalog_item_id == item.id).values(catalog_item_id=None))
    await db.delete(item)
    await db.commit()
    return Response(status_code=204)
