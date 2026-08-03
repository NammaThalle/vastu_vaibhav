from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import CheckConstraint, Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, IdMixin, TimestampMixin
from app.models.enums import ChargeKind, db_enum

if TYPE_CHECKING:
    from app.models.charge import Charge
    from app.models.payment import Payment


class LineFields:
    """Columns shared by bill and quote lines: a copy of a charge, frozen when issued."""

    position: Mapped[int] = mapped_column(Integer)
    kind: Mapped[ChargeKind] = mapped_column(db_enum(ChargeKind, "charge_kind"), default=ChargeKind.CHARGE)
    description: Mapped[str] = mapped_column(String(300))
    note: Mapped[str | None] = mapped_column(String(200))
    quantity: Mapped[int] = mapped_column(Integer, default=1)
    unit_price: Mapped[int] = mapped_column(Integer)

    @property
    def amount(self) -> int:
        return self.unit_price * self.quantity

    @property
    def signed_amount(self) -> int:
        return -self.amount if self.kind == ChargeKind.DISCOUNT else self.amount


class Bill(IdMixin, TimestampMixin, Base):
    """A numbered bill for a property: a frozen copy of its charges on the day it was issued.

    Later edits to charges never change an issued bill; issue a new one instead. Bills are
    numbered per financial year (B/2026-27/0001) and cancelled, never deleted, so a number
    is never reused.
    """

    __tablename__ = "bills"
    __table_args__ = (
        UniqueConstraint("fiscal_year", "bill_seq"),
        CheckConstraint("bill_seq > 0", name="bill_seq_positive"),
        CheckConstraint("paid >= 0", name="paid_non_negative"),
    )

    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="RESTRICT"), index=True)
    issued_on: Mapped[date] = mapped_column(Date)
    fiscal_year: Mapped[str] = mapped_column(String(7))
    bill_seq: Mapped[int] = mapped_column(Integer)
    paid: Mapped[int] = mapped_column(Integer)  # payments received up to the issue date
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(String(300))

    lines: Mapped[list["BillLine"]] = relationship(order_by="BillLine.position", lazy="selectin")

    @property
    def bill_no(self) -> str:
        return f"B/{self.fiscal_year}/{self.bill_seq:04d}"

    @property
    def total(self) -> int:
        return sum(line.signed_amount for line in self.lines)

    @property
    def balance(self) -> int:
        return self.total - self.paid


class BillLine(LineFields, IdMixin, Base):
    __tablename__ = "bill_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
    )

    bill_id: Mapped[str] = mapped_column(ForeignKey("bills.id", ondelete="RESTRICT"), index=True)
    charge_date: Mapped[date] = mapped_column(Date)
    # How the line prints for the client ("Devta Balancer (5ml)"), kept from the day the bill was
    # issued so a reprint never changes. None prints the description.
    printed_as: Mapped[str | None] = mapped_column(String(300))


class Quote(IdMixin, TimestampMixin, Base):
    """A priced proposal for a property. Approved when the client says yes (its remedies then
    count as needed, so the stock screen can say what to order); accepting it adds its lines to
    the bill as charges, on the day they are installed; declining it keeps it on record.
    Numbered per financial year (Q/2026-27/0001)."""

    __tablename__ = "quotes"
    __table_args__ = (
        UniqueConstraint("fiscal_year", "quote_seq"),
        CheckConstraint("quote_seq > 0", name="quote_seq_positive"),
        CheckConstraint("accepted_at IS NULL OR voided_at IS NULL", name="accepted_or_declined"),
    )

    property_id: Mapped[str] = mapped_column(ForeignKey("properties.id", ondelete="RESTRICT"), index=True)
    issued_on: Mapped[date] = mapped_column(Date)
    fiscal_year: Mapped[str] = mapped_column(String(7))
    quote_seq: Mapped[int] = mapped_column(Integer)
    notes: Mapped[str | None] = mapped_column(Text)
    approved_on: Mapped[date | None] = mapped_column(Date)
    accepted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    voided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    void_reason: Mapped[str | None] = mapped_column(String(300))

    lines: Mapped[list["QuoteLine"]] = relationship(order_by="QuoteLine.position", lazy="selectin")
    # Payments marked as advances for this quote, voided ones included; only the others count.
    payments: Mapped[list["Payment"]] = relationship(
        "Payment", primaryjoin="Quote.id == Payment.quote_id", viewonly=True, lazy="selectin")

    @property
    def quote_no(self) -> str:
        return f"Q/{self.fiscal_year}/{self.quote_seq:04d}"

    @property
    def received(self) -> int:
        return sum(p.amount for p in self.payments if p.voided_at is None)

    @property
    def fully_billed(self) -> bool:
        return bool(self.lines) and all(line.left_to_bill == 0 for line in self.lines)

    @property
    def partly_billed(self) -> bool:
        return any(line.billed_amount for line in self.lines)

    @property
    def total(self) -> int:
        return sum(line.signed_amount for line in self.lines)


class QuoteLine(LineFields, IdMixin, Base):
    __tablename__ = "quote_lines"
    __table_args__ = (
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_price >= 0", name="unit_price_non_negative"),
    )

    quote_id: Mapped[str] = mapped_column(ForeignKey("quotes.id", ondelete="RESTRICT"), index=True)
    catalog_item_id: Mapped[str | None] = mapped_column(ForeignKey("catalog_items.id", ondelete="RESTRICT"))

    # Charges added from this line, voided ones included; only the others count as billed.
    charges: Mapped[list["Charge"]] = relationship(
        "Charge", primaryjoin="QuoteLine.id == Charge.quote_line_id", viewonly=True, lazy="selectin")

    @property
    def billed_quantity(self) -> int:
        return sum(c.quantity for c in self.charges if c.voided_at is None)

    @property
    def billed_amount(self) -> int:
        return sum(c.amount for c in self.charges if c.voided_at is None)

    @property
    def left_to_bill(self) -> int:
        """Pieces still to install for an item; rupees still to give for a discount."""
        if self.kind == ChargeKind.DISCOUNT:
            return max(0, self.amount - self.billed_amount)
        return max(0, self.quantity - self.billed_quantity)
