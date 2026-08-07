from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

from app.models.enums import ChargeKind
from app.schemas.common import OptionalText, ORMModel
from app.schemas.ledger import ChargeLine
from app.services.payment_schedule import due_stages, schedule


class BillCreate(BaseModel):
    issued_on: date


class BillOut(ORMModel):
    id: str
    property_id: str
    bill_no: str
    issued_on: date
    total: int
    paid: int
    balance: int
    voided_at: datetime | None
    void_reason: str | None


class QuoteStatus(StrEnum):
    OPEN = "open"            # sent, waiting for an answer
    APPROVED = "approved"    # the client said yes; remedies to order and install
    PART_BILLED = "part_billed"  # installed over several visits, some of it on the bill
    ACCEPTED = "accepted"    # on the bill
    DECLINED = "declined"


class QuoteCreate(BaseModel):
    issued_on: date
    notes: OptionalText = None
    lines: list[ChargeLine] = Field(min_length=1)


class QuoteApprove(BaseModel):
    approved_on: date | None = Field(description="Day the client said yes; null takes the approval back")


class QuoteBillLine(BaseModel):
    quote_line_id: str
    quantity: int = Field(gt=0)


class QuoteAccept(BaseModel):
    charge_date: date = Field(description="Day of the visit: the date of the charges")
    lines: list[QuoteBillLine] | None = Field(
        default=None, description="Items installed on this visit; leave out to bill everything still to bill")


class QuoteLineOut(ORMModel):
    id: str
    catalog_item_id: str | None
    kind: ChargeKind
    description: str
    note: str | None
    quantity: int
    unit_price: int
    amount: int
    billed_quantity: int
    left_to_bill: int = Field(description="Pieces still to install for an item; rupees still to give for a discount")


class ScheduleStage(BaseModel):
    label: str
    percent: int
    amount: int


class QuoteOut(ORMModel):
    id: str
    property_id: str
    quote_no: str
    issued_on: date
    notes: str | None
    total: int
    status: QuoteStatus
    approved_on: date | None
    accepted_at: datetime | None
    voided_at: datetime | None
    void_reason: str | None
    lines: list[QuoteLineOut]
    schedule: list[ScheduleStage] = Field(description="What share of the total is asked for when")
    received: int = Field(description="Payments marked as advances for this quote")
    due_now: int = Field(description="What should have been received by this stage and has not been")
    due_label: str | None = Field(description="The stage the amount due belongs to")

    @classmethod
    def of(cls, quote) -> "QuoteOut":
        status = (QuoteStatus.DECLINED if quote.voided_at else
                  QuoteStatus.ACCEPTED if quote.fully_billed else
                  QuoteStatus.PART_BILLED if quote.partly_billed else
                  QuoteStatus.APPROVED if quote.approved_on else QuoteStatus.OPEN)
        fields = ("id", "property_id", "quote_no", "issued_on", "notes", "total",
                  "approved_on", "accepted_at", "voided_at", "void_reason")
        stages = schedule(quote.total)
        counted = due_stages(status.value, len(stages))
        due = max(0, sum(s.amount for s in stages[:counted]) - quote.received)
        return cls(**{f: getattr(quote, f) for f in fields}, status=status,
                   lines=[QuoteLineOut.model_validate(line) for line in quote.lines],
                   schedule=[ScheduleStage(label=s.label, percent=s.percent, amount=s.amount) for s in stages],
                   received=quote.received, due_now=due, due_label=stages[counted - 1].label if due else None)
