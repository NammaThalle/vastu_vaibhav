from sqlalchemy import Boolean, CheckConstraint, ForeignKey, Integer, String, UniqueConstraint, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.enums import ItemKind, db_enum


def sized_name(name: str, size_ml: int | None, parens: bool = False) -> str:
    """'Toilet Blocker 5ml', or 'Toilet Blocker (5ml)' as it is written on bills and quotes."""
    if not size_ml:
        return name
    return f"{name} ({size_ml}ml)" if parens else f"{name} {size_ml}ml"


class CatalogGroup(IdMixin, TimestampMixin, Base):
    """A family of catalog items (Devta Balancers, Blockers), for sorting the catalog and the
    pickers. With a printed name, client documents show the group's items as one line per size
    and price ("Devta Balancer (5ml) x 21") instead of each name; the app keeps every item."""

    __tablename__ = "catalog_groups"

    name: Mapped[str] = mapped_column(String(100), unique=True)
    printed_name: Mapped[str | None] = mapped_column(String(100))
    position: Mapped[int] = mapped_column(Integer, default=0)


class CatalogItem(IdMixin, TimestampMixin, Base):
    """Something we sell: a remedy in a 5ml or 15ml bottle or sold per piece (a Surya
    Pratima, for example), or a service.

    Prices are whole rupees. The price here is the current list price; charges copy it
    when they are added, so changing a price never rewrites old bills.
    """

    __tablename__ = "catalog_items"
    __table_args__ = (
        UniqueConstraint("kind", "name", "size_ml"),
        CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
        CheckConstraint(
            "(kind = 'remedy' AND (size_ml IS NULL OR size_ml IN (5, 15))) OR (kind = 'service' AND size_ml IS NULL)",
            name="size_ml_matches_kind",
        ),
    )

    kind: Mapped[ItemKind] = mapped_column(db_enum(ItemKind, "item_kind"))
    name: Mapped[str] = mapped_column(String(200))
    size_ml: Mapped[int | None] = mapped_column(Integer)
    unit_price: Mapped[int] = mapped_column(Integer)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    group_id: Mapped[str | None] = mapped_column(ForeignKey("catalog_groups.id", ondelete="RESTRICT"), index=True)
    # Zone code of a Devta (E1, N8). The consultation report names a Devta by its group and code
    # ("Devta Balancer E1") rather than by the Devta's name.
    code: Mapped[str | None] = mapped_column(String(10))

    @property
    def label(self) -> str:
        return sized_name(self.name, self.size_ml)

    @property
    def line_text(self) -> str:
        """What a charge or quote line says when it is added from this item."""
        return sized_name(self.name, self.size_ml, parens=True)
