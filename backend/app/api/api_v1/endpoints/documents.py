"""Receipts, bills, quotes and consultation reports, and their PDFs."""
from collections import OrderedDict
from datetime import datetime, timezone
from urllib.parse import quote as url_quote

from fastapi import APIRouter, HTTPException
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import Response
from sqlalchemy import select

from app.api.deps import DB, get_or_404
from app.documents.printing import printed_lines, printed_names, report_names
from app.documents.render import business, render_pdf, upi_qr
from app.models import Bill, BillLine, CatalogItem, Charge, Client, Payment, Property, Quote, QuoteLine, Visit
from app.models.enums import ChargeKind, ItemKind, PaymentMethod, VisitStatus
from app.schemas.documents import BillCreate, BillOut, QuoteAccept, QuoteApprove, QuoteCreate, QuoteOut
from app.schemas.ledger import VoidRequest
from app.services.ledger import today
from app.services.numbering import fiscal_year, next_seq
from app.services.payment_schedule import schedule

router = APIRouter()

PDF = {200: {"content": {"application/pdf": {}}, "description": "A4 PDF"}}
METHODS = {PaymentMethod.CASH: "Cash", PaymentMethod.UPI: "UPI", PaymentMethod.BANK_TRANSFER: "Bank transfer",
           PaymentMethod.CHEQUE: "Cheque"}
PROPERTY_TYPES = {"apartment": "Apartment", "house": "House", "shop": "Shop", "office": "Office",
                  "factory": "Factory", "plot": "Plot"}


def now() -> datetime:
    return datetime.now(timezone.utc)


def pdf_response(content: bytes, title: str) -> Response:
    """Inline PDF with a readable file name, e.g. 'Bill B-2026-27-0001 Girish Sawkar.pdf'."""
    name = f"{title.replace('/', '-')}.pdf"
    ascii_name = name.encode("ascii", "ignore").decode() or "document.pdf"
    disposition = f'inline; filename="{ascii_name}"; filename*=UTF-8\'\'{url_quote(name)}'
    return Response(content, media_type="application/pdf", headers={"Content-Disposition": disposition})


async def property_and_client(db: DB, property_id: str) -> tuple[Property, Client]:
    prop = await get_or_404(db, Property, property_id)
    return prop, await db.get(Client, prop.client_id)


async def live_charges(db: DB, property_id: str) -> list[Charge]:
    return list(await db.scalars(
        select(Charge).where(Charge.property_id == property_id, Charge.voided_at.is_(None))
        .order_by(Charge.charge_date, Charge.created_at)))


async def live_payments(db: DB, property_id: str) -> list[Payment]:
    return list(await db.scalars(
        select(Payment).where(Payment.property_id == property_id, Payment.voided_at.is_(None))
        .order_by(Payment.paid_on, Payment.fiscal_year, Payment.receipt_seq)))


# Receipts

@router.get("/payments/{payment_id}/receipt.pdf", responses=PDF, response_class=Response)
async def receipt_pdf(payment_id: str, db: DB) -> Response:
    """Receipt for one payment, with the balance as it stood on that day."""
    payment = await get_or_404(db, Payment, payment_id)
    if payment.voided_at:
        raise HTTPException(status_code=400, detail="This payment was cancelled; there is no receipt to share")
    prop, client = await property_and_client(db, payment.property_id)
    billed = sum(c.signed_amount for c in await live_charges(db, prop.id) if c.charge_date <= payment.paid_on)
    payments = await live_payments(db, prop.id)
    paid = sum(p.amount for p in payments[:payments.index(payment) + 1])
    due = billed - paid
    pdf = await run_in_threadpool(
        render_pdf, "receipt.html", payment=payment, client=client, prop=prop, methods=METHODS,
        billed=billed, paid=paid, due=due, upi_qr=upi_qr(business(), due, f"{prop.label} balance"))
    return pdf_response(pdf, f"Receipt {payment.receipt_no} {client.name}")


# Bills

@router.post("/properties/{property_id}/bills", response_model=BillOut, status_code=201)
async def create_bill(property_id: str, body: BillCreate, db: DB) -> Bill:
    """Issue a numbered bill: a frozen copy of every current charge and the amount paid so far."""
    prop = await get_or_404(db, Property, property_id)
    charges = await live_charges(db, prop.id)
    if not charges:
        raise HTTPException(status_code=400, detail="Nothing has been billed for this property yet")
    paid = sum(p.amount for p in await live_payments(db, prop.id) if p.paid_on <= body.issued_on)
    fy = fiscal_year(body.issued_on)
    bill = Bill(property_id=prop.id, issued_on=body.issued_on, fiscal_year=fy,
                bill_seq=await next_seq(db, "bill", fy), paid=paid)
    names = await printed_names(db)
    bill.lines = [
        BillLine(position=i, kind=c.kind, description=c.description, note=c.note, quantity=c.quantity,
                 unit_price=c.unit_price, charge_date=c.charge_date, printed_as=names.get(c.catalog_item_id))
        for i, c in enumerate(charges, start=1)
    ]
    db.add(bill)
    await db.commit()
    await db.refresh(bill)
    return bill


@router.post("/bills/{bill_id}/void", response_model=BillOut)
async def void_bill(bill_id: str, body: VoidRequest, db: DB) -> Bill:
    bill = await get_or_404(db, Bill, bill_id)
    bill.voided_at, bill.void_reason = now(), body.reason
    await db.commit()
    await db.refresh(bill)
    return bill


@router.get("/bills/{bill_id}/pdf", responses=PDF, response_class=Response)
async def bill_pdf(bill_id: str, db: DB, detail: bool = False) -> Response:
    """detail=true prints every line as recorded (for the installer); otherwise grouped items
    print as one line under the name they had when the bill was issued."""
    bill = await get_or_404(db, Bill, bill_id)
    lines = printed_lines(bill.lines, (lambda line: None) if detail else (lambda line: line.printed_as), by_date=True)
    prop, client = await property_and_client(db, bill.property_id)
    payments = [p for p in await live_payments(db, prop.id) if p.paid_on <= bill.issued_on]
    pdf = await run_in_threadpool(
        render_pdf, "bill.html", bill=bill, lines=lines, client=client, prop=prop, payments=payments, methods=METHODS,
        due=bill.balance, upi_qr=None if bill.voided_at else upi_qr(business(), bill.balance, bill.bill_no))
    return pdf_response(pdf, f"Bill {bill.bill_no} {client.name}")


# Quotes

async def quote_lines(db: DB, body: QuoteCreate) -> list[QuoteLine]:
    lines = []
    for i, line in enumerate(body.lines, start=1):
        item = await get_or_404(db, CatalogItem, line.catalog_item_id) if line.catalog_item_id else None
        lines.append(QuoteLine(
            position=i, catalog_item_id=item.id if item else None, kind=line.kind,
            description=line.description or (f"{item.name} ({item.size_ml}ml)" if item.size_ml else item.name),
            note=(line.note or "").strip() or None, quantity=line.quantity,
            unit_price=line.unit_price if line.unit_price is not None else item.unit_price))
    return lines


@router.post("/properties/{property_id}/quotes", response_model=QuoteOut, status_code=201)
async def create_quote(property_id: str, body: QuoteCreate, db: DB) -> QuoteOut:
    await get_or_404(db, Property, property_id)
    fy = fiscal_year(body.issued_on)
    quote = Quote(property_id=property_id, issued_on=body.issued_on, fiscal_year=fy,
                  quote_seq=await next_seq(db, "quote", fy), notes=(body.notes or "").strip() or None)
    quote.lines = await quote_lines(db, body)
    db.add(quote)
    await db.commit()
    return await quote_out(db, quote)


@router.put("/quotes/{quote_id}", response_model=QuoteOut)
async def edit_quote(quote_id: str, body: QuoteCreate, db: DB) -> QuoteOut:
    """Replace a quote's date, notes and lines. Its number stays. Once anything is on the bill the
    lines are tied to those charges, so a quote that has been part billed can no longer be edited."""
    quote = await open_quote(db, quote_id)
    if await db.scalar(select(Charge.id).where(Charge.quote_line_id.in_([line.id for line in quote.lines])).limit(1)):
        raise HTTPException(status_code=400, detail="Part of this quote is already on the bill, so it can no longer be edited")
    if fiscal_year(body.issued_on) != quote.fiscal_year:
        raise HTTPException(status_code=400, detail=f"The date must stay in the financial year {quote.fiscal_year}, which numbers this quote")
    quote.issued_on = body.issued_on
    quote.notes = (body.notes or "").strip() or None
    for line in quote.lines:
        await db.delete(line)
    await db.flush()
    quote.lines = await quote_lines(db, body)
    await db.commit()
    return await quote_out(db, quote)


async def open_quote(db: DB, quote_id: str) -> Quote:
    quote = await get_or_404(db, Quote, quote_id)
    if quote.voided_at or quote.fully_billed:
        raise HTTPException(status_code=400, detail="This quote is already on the bill or was declined")
    return quote


async def quote_out(db: DB, quote: Quote) -> QuoteOut:
    """The quote as stored now, with the charges just added counted on its lines."""
    quote_id = quote.id
    db.expire_all()
    return QuoteOut.of(await db.get(Quote, quote_id, populate_existing=True))


@router.post("/quotes/{quote_id}/approve", response_model=QuoteOut)
async def approve_quote(quote_id: str, body: QuoteApprove, db: DB) -> QuoteOut:
    """The client said yes: its remedies count as needed until they are on the bill.
    Nothing is due yet; an advance is recorded as a payment."""
    quote = await open_quote(db, quote_id)
    quote.approved_on = body.approved_on
    await db.commit()
    return await quote_out(db, quote)


@router.post("/quotes/{quote_id}/accept", response_model=QuoteOut)
async def accept_quote(quote_id: str, body: QuoteAccept, db: DB) -> QuoteOut:
    """Add what was installed on one visit to the bill. Without lines, everything still to bill.
    Discounts on the quote are shared in proportion to the value billed on each visit; the visit
    that completes the quote takes the rest, so the total always comes out as quoted."""
    quote = await open_quote(db, quote_id)
    items = [line for line in quote.lines if line.kind == ChargeKind.CHARGE]
    if body.lines is None:
        picked = {line.id: line.left_to_bill for line in items if line.left_to_bill}
    else:
        by_id = {line.id: line for line in items}
        picked = {}
        for pick in body.lines:
            line = by_id.get(pick.quote_line_id)
            if line is None:
                raise HTTPException(status_code=400, detail="That line is not an item on this quote")
            if pick.quantity > line.left_to_bill:
                raise HTTPException(status_code=400,
                                    detail=f"Only {line.left_to_bill} of {line.description} left to bill")
            picked[line.id] = pick.quantity
    if not any(picked.values()):
        raise HTTPException(status_code=400, detail="Pick at least one item installed on this visit")

    def charge(line: QuoteLine, quantity: int, unit_price: int) -> Charge:
        return Charge(property_id=quote.property_id, quote_line_id=line.id, catalog_item_id=line.catalog_item_id,
                      kind=line.kind, description=line.description, note=line.note, quantity=quantity,
                      unit_price=unit_price, charge_date=body.charge_date)

    for line in items:
        if picked.get(line.id):
            db.add(charge(line, picked[line.id], line.unit_price))
    completes = all(line.left_to_bill == picked.get(line.id, 0) for line in items)
    items_total = sum(line.amount for line in items)
    this_visit = sum(picked.get(line.id, 0) * line.unit_price for line in items)
    for discount in (line for line in quote.lines if line.kind == ChargeKind.DISCOUNT):
        share = discount.left_to_bill if completes or not items_total else \
            min(discount.left_to_bill, round(discount.amount * this_visit / items_total))
        if share:
            db.add(charge(discount, 1, share))
    if completes:
        quote.accepted_at = now()
    await db.commit()
    return await quote_out(db, quote)


@router.post("/quotes/{quote_id}/void", response_model=QuoteOut)
async def decline_quote(quote_id: str, body: VoidRequest, db: DB) -> QuoteOut:
    quote = await open_quote(db, quote_id)
    quote.voided_at, quote.void_reason = now(), body.reason
    await db.commit()
    return await quote_out(db, quote)


@router.get("/quotes/{quote_id}/pdf", responses=PDF, response_class=Response)
async def quote_pdf(quote_id: str, db: DB, detail: bool = False) -> Response:
    """detail=true prints every line as recorded; otherwise grouped items print as one line."""
    quote = await get_or_404(db, Quote, quote_id)
    prop, client = await property_and_client(db, quote.property_id)
    names = {} if detail else await printed_names(db)
    lines = printed_lines(quote.lines, lambda line: names.get(line.catalog_item_id))
    pdf = await run_in_threadpool(render_pdf, "quote.html", quote=quote, lines=lines, client=client, prop=prop,
                                 schedule=schedule(quote.total) if quote.total > 0 else [])
    return pdf_response(pdf, f"Quote {quote.quote_no} {client.name}")


# Consultation report

@router.get("/properties/{property_id}/report.pdf", responses=PDF, response_class=Response)
async def report_pdf(property_id: str, db: DB) -> Response:
    """Written summary, remedies with where they go, and every completed visit's observations.
    No prices: this is the document the client keeps."""
    prop, client = await property_and_client(db, property_id)
    visits = list(await db.scalars(
        select(Visit).where(Visit.property_id == prop.id, Visit.status == VisitStatus.DONE)
        .order_by(Visit.visit_date, Visit.created_at)))
    remedy_rows = await db.execute(
        select(Charge).join(CatalogItem, Charge.catalog_item_id == CatalogItem.id)
        .where(Charge.property_id == prop.id, Charge.voided_at.is_(None), CatalogItem.kind == ItemKind.REMEDY)
        .order_by(Charge.charge_date, Charge.created_at))
    # One line per remedy and place, so each note stays with its remedy. Devtas go by their code.
    names = await report_names(db)
    grouped: OrderedDict[tuple[str, str | None], dict] = OrderedDict()
    for (charge,) in remedy_rows:
        key = (charge.catalog_item_id, charge.note)
        if key not in grouped:
            grouped[key] = {"name": names.get(charge.catalog_item_id, charge.description), "note": charge.note, "quantity": 0}
        grouped[key]["quantity"] += charge.quantity
    remedies = list(grouped.values())
    pdf = await run_in_threadpool(
        render_pdf, "report.html", client=client, prop=prop, visits=visits, remedies=remedies,
        today=today(), property_type=PROPERTY_TYPES.get(prop.property_type))
    return pdf_response(pdf, f"Vastu report {prop.label} {client.name}")
