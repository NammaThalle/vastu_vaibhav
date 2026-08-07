"""Rules about catalog items that more than one screen needs."""
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CatalogItem
from app.models.enums import ItemKind


async def find_duplicate_item(db: AsyncSession, kind: ItemKind, name: str, size_ml: int | None,
                              except_id: str | None = None) -> CatalogItem | None:
    """The item with this name and size, ignoring case. The unique constraint cannot see
    duplicates without a size (SQLite treats NULLs as distinct), so this checks by name."""
    query = select(CatalogItem).where(
        CatalogItem.kind == kind, func.lower(CatalogItem.name) == name.strip().lower(),
        CatalogItem.size_ml.is_(None) if size_ml is None else CatalogItem.size_ml == size_ml)
    if except_id is not None:
        query = query.where(CatalogItem.id != except_id)
    return await db.scalar(query)
