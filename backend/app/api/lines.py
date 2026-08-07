"""Turning the lines a user entered into the fields of a charge or a quote line."""
from app.api.deps import DB, get_or_404
from app.models import CatalogItem
from app.schemas.ledger import ChargeLine


async def line_fields(db: DB, line: ChargeLine) -> dict:
    """Charges and quote lines are built the same way: a catalog item supplies the description
    and price unless the line gives its own."""
    item = await get_or_404(db, CatalogItem, line.catalog_item_id) if line.catalog_item_id else None
    return dict(
        catalog_item_id=item.id if item else None, kind=line.kind,
        description=line.description or item.line_text, note=line.note, quantity=line.quantity,
        unit_price=line.unit_price if line.unit_price is not None else item.unit_price)
