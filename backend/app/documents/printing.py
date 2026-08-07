"""How charge lines print on client documents: items of a group with a printed name become one
line per printed name, price (and date, on a bill), so a client reads "Devta Balancer (5ml) x 21"
rather than each Devta. The detailed version prints every line as recorded."""
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models import CatalogGroup, CatalogItem
from app.models.catalog import sized_name
from app.models.enums import ChargeKind


@dataclass
class PrintedLine:
    description: str
    note: str | None
    quantity: int
    unit_price: int
    kind: ChargeKind
    charge_date: date | None = None

    @property
    def signed_amount(self) -> int:
        amount = self.quantity * self.unit_price
        return -amount if self.kind == ChargeKind.DISCOUNT else amount


async def printed_names(db: AsyncSession) -> dict[str, str]:
    """Catalog item id to the name it prints as, for items in a group that has a printed name."""
    rows = await db.execute(select(CatalogItem.id, CatalogItem.size_ml, CatalogGroup.printed_name)
                            .join(CatalogGroup, CatalogItem.group_id == CatalogGroup.id)
                            .where(CatalogGroup.printed_name.is_not(None)))
    return {item_id: sized_name(printed, size, parens=True) for item_id, size, printed in rows}


async def report_names(db: AsyncSession) -> dict[str, str]:
    """Catalog item id to its name on the consultation report, for items with a code in a group
    with a printed name: "Devta Balancer E1 (5ml)" instead of the Devta's own name."""
    rows = await db.execute(select(CatalogItem.id, CatalogItem.size_ml, CatalogItem.code, CatalogGroup.printed_name)
                            .join(CatalogGroup, CatalogItem.group_id == CatalogGroup.id)
                            .where(CatalogGroup.printed_name.is_not(None), CatalogItem.code.is_not(None)))
    return {item_id: sized_name(f"{printed} {code}", size, parens=True) for item_id, size, code, printed in rows}


def printed_lines(lines: Iterable, printed_as: Callable[[object], str | None], by_date: bool = False) -> list[PrintedLine]:
    out: list[PrintedLine] = []
    combined: dict[tuple, PrintedLine] = {}
    for line in lines:
        day = getattr(line, "charge_date", None)
        name = printed_as(line) if line.kind == ChargeKind.CHARGE else None
        if name is None:
            out.append(PrintedLine(line.description, line.note, line.quantity, line.unit_price, line.kind, day))
            continue
        key = (name, line.unit_price, day if by_date else None)
        if key in combined:
            combined[key].quantity += line.quantity
        else:
            combined[key] = PrintedLine(name, None, line.quantity, line.unit_price, line.kind, day)
            out.append(combined[key])
    return out
