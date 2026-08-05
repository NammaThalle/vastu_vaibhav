"""The Vastu wheel: every position with its direction and the catalog remedy for it, with stock."""
from fastapi import APIRouter
from sqlalchemy import select

from app.api.deps import DB
from app.models import CatalogItem
from app.models.enums import ItemKind
from app.reference.devtas import POSITIONS
from app.schemas.devtas import DevtaItem, DevtaPosition
from app.services.stock import stock_levels

router = APIRouter()


@router.get("", response_model=list[DevtaPosition])
async def wheel(db: DB) -> list[DevtaPosition]:
    items = list(await db.scalars(select(CatalogItem).where(CatalogItem.kind == ItemKind.REMEDY, CatalogItem.is_active)
                                  .order_by(CatalogItem.name, CatalogItem.size_ml)))
    levels = await stock_levels(db)

    def remedies(position) -> list[DevtaItem]:
        if position.code:
            found = [i for i in items if i.code == position.code]
        else:
            found = [i for i in items if i.name.upper().startswith(f"{position.key} DEVTA BALANCER")]
        return [DevtaItem(catalog_item_id=i.id, name=i.name, size_ml=i.size_ml, unit_price=i.unit_price,
                          in_stock=levels[i.id].in_stock, low=levels[i.id].low) for i in found]

    return [DevtaPosition(key=p.key, name=p.name, ring=p.ring, code=p.code, direction=p.direction,
                          start=p.start, end=p.end, items=remedies(p)) for p in POSITIONS]
