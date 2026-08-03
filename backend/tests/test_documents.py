"""Receipts, numbered bills, quotes and the consultation report."""
from datetime import date
from types import SimpleNamespace

import pytest

from app.documents.printing import printed_lines
from app.documents.render import Business, indian_number, render_html, upi_link
from app.documents.words import rupees_in_words
from tests.test_api_flow import catalog_item, new_client


async def billed_property(api) -> str:
    pid = (await new_client(api))["properties"][0]["id"]
    door = await catalog_item(api, "Door Blocker", 15)
    inspection = await catalog_item(api, "Site Inspection")
    response = await api.post(f"/api/v1/properties/{pid}/charges", json={
        "charge_date": "2026-11-20", "lines": [
            {"catalog_item_id": inspection["id"]},
            {"catalog_item_id": door["id"], "quantity": 2, "note": "Shutter"},
        ]})
    assert response.status_code == 201
    return pid


def is_pdf(response) -> bool:
    return (response.status_code == 200 and response.headers["content-type"] == "application/pdf"
            and response.content.startswith(b"%PDF"))


async def test_receipt_pdf(api):
    pid = await billed_property(api)
    payment = (await api.post(f"/api/v1/properties/{pid}/payments", json={
        "amount": 5000, "method": "upi", "paid_on": "2026-11-21"})).json()
    response = await api.get(f"/api/v1/payments/{payment['id']}/receipt.pdf")
    assert is_pdf(response)
    assert "Receipt R-2026-27-0001 Asha Naik.pdf" in response.headers["content-disposition"]

    await api.post(f"/api/v1/payments/{payment['id']}/void", json={"reason": "entered twice"})
    assert (await api.get(f"/api/v1/payments/{payment['id']}/receipt.pdf")).status_code == 400


async def test_bill_is_numbered_and_frozen(api):
    pid = await billed_property(api)
    await api.post(f"/api/v1/properties/{pid}/payments", json={"amount": 3000, "method": "cash", "paid_on": "2026-11-21"})

    first = (await api.post(f"/api/v1/properties/{pid}/bills", json={"issued_on": "2026-11-22"})).json()
    assert (first["bill_no"], first["total"], first["paid"], first["balance"]) == ("B/2026-27/0001", 7000, 3000, 4000)

    # Editing a charge later does not change an issued bill.
    detail = (await api.get(f"/api/v1/properties/{pid}")).json()
    await api.patch(f"/api/v1/charges/{detail['charges'][0]['id']}", json={"unit_price": 1})
    detail = (await api.get(f"/api/v1/properties/{pid}")).json()
    assert detail["bills"][0]["total"] == 7000

    await api.post(f"/api/v1/bills/{first['id']}/void", json={"reason": "wrong price"})
    second = (await api.post(f"/api/v1/properties/{pid}/bills", json={"issued_on": "2026-11-23"})).json()
    assert second["bill_no"] == "B/2026-27/0002"
    assert is_pdf(await api.get(f"/api/v1/bills/{second['id']}/pdf"))
    assert is_pdf(await api.get(f"/api/v1/bills/{first['id']}/pdf"))


async def test_bill_needs_charges(api):
    pid = (await new_client(api))["properties"][0]["id"]
    response = await api.post(f"/api/v1/properties/{pid}/bills", json={"issued_on": "2026-11-22"})
    assert response.status_code == 400


async def test_quote_accept_adds_charges(api):
    pid = (await new_client(api))["properties"][0]["id"]
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    quote = (await api.post(f"/api/v1/properties/{pid}/quotes", json={
        "issued_on": "2026-11-20", "notes": "Valid for 30 days",
        "lines": [{"catalog_item_id": toilet["id"], "quantity": 4, "note": "Both toilets"},
                  {"description": "Installation", "unit_price": 1000}]})).json()
    assert (quote["quote_no"], quote["total"], quote["status"]) == ("Q/2026-27/0001", 7000, "open")
    assert is_pdf(await api.get(f"/api/v1/quotes/{quote['id']}/pdf"))

    accepted = (await api.post(f"/api/v1/quotes/{quote['id']}/accept", json={"charge_date": "2026-11-25"})).json()
    assert accepted["status"] == "accepted"
    detail = (await api.get(f"/api/v1/properties/{pid}")).json()
    assert detail["summary"]["billed"] == 7000
    assert {(c["description"], c["note"]) for c in detail["charges"]} == {
        ("Toilet Blocker (5ml)", "Both toilets"), ("Installation", None)}

    again = await api.post(f"/api/v1/quotes/{quote['id']}/accept", json={"charge_date": "2026-11-25"})
    assert again.status_code == 400


async def test_quote_installed_over_two_visits(api):
    pid = (await new_client(api))["properties"][0]["id"]
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    door = await catalog_item(api, "Door Blocker", 5)
    quote = (await api.post(f"/api/v1/properties/{pid}/quotes", json={"issued_on": "2026-11-20", "lines": [
        {"catalog_item_id": toilet["id"], "quantity": 4}, {"catalog_item_id": door["id"], "quantity": 2},
        {"kind": "discount", "description": "BNI Member Discount", "unit_price": 900}]})).json()
    assert quote["total"] == 8100
    toilet_line, door_line, _ = quote["lines"]

    # First visit: 2 toilet blockers. 3,000 of 9,000 is a third, so a third of the discount.
    first = (await api.post(f"/api/v1/quotes/{quote['id']}/accept", json={"charge_date": "2026-11-25", "lines": [
        {"quote_line_id": toilet_line["id"], "quantity": 2}]})).json()
    assert first["status"] == "part_billed"
    assert [l["left_to_bill"] for l in first["lines"]] == [2, 2, 600]
    assert (await api.get(f"/api/v1/properties/{pid}")).json()["summary"]["billed"] == 3000 - 300

    too_many = await api.post(f"/api/v1/quotes/{quote['id']}/accept", json={"charge_date": "2026-11-30", "lines": [
        {"quote_line_id": toilet_line["id"], "quantity": 3}]})
    assert too_many.status_code == 400 and "Only 2" in too_many.json()["detail"]

    # Last visit: the rest. The bill comes to the quoted total exactly.
    last = (await api.post(f"/api/v1/quotes/{quote['id']}/accept", json={"charge_date": "2026-11-30"})).json()
    assert last["status"] == "accepted" and all(l["left_to_bill"] == 0 for l in last["lines"])
    detail = (await api.get(f"/api/v1/properties/{pid}")).json()
    assert detail["summary"]["billed"] == 8100
    assert sorted((c["charge_date"], c["kind"], c["quantity"], c["unit_price"]) for c in detail["charges"]) == [
        ("2026-11-25", "charge", 2, 1500), ("2026-11-25", "discount", 1, 300),
        ("2026-11-30", "charge", 2, 1500), ("2026-11-30", "charge", 2, 1500), ("2026-11-30", "discount", 1, 600)]

    # Voiding a charge puts that piece back on the quote, still to bill.
    toilet_charge = next(c for c in detail["charges"] if c["charge_date"] == "2026-11-25" and c["kind"] == "charge")
    await api.post(f"/api/v1/charges/{toilet_charge['id']}/void", json={"reason": "Not installed after all"})
    reopened = (await api.get(f"/api/v1/properties/{pid}")).json()["quotes"][0]
    assert reopened["status"] == "part_billed" and reopened["lines"][0]["left_to_bill"] == 2


async def test_quote_decline(api):
    pid = (await new_client(api))["properties"][0]["id"]
    quote = (await api.post(f"/api/v1/properties/{pid}/quotes", json={
        "issued_on": "2026-11-20", "lines": [{"description": "Plot Vastu", "unit_price": 2500}]})).json()
    declined = (await api.post(f"/api/v1/quotes/{quote['id']}/void", json={"reason": "Too costly"})).json()
    assert declined["status"] == "declined"
    detail = (await api.get(f"/api/v1/properties/{pid}")).json()
    assert detail["summary"]["billed"] == 0 and detail["quotes"][0]["status"] == "declined"


async def test_quote_edit(api):
    pid = (await new_client(api))["properties"][0]["id"]
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    door = await catalog_item(api, "Door Blocker", 5)
    quote = (await api.post(f"/api/v1/properties/{pid}/quotes", json={
        "issued_on": "2026-11-20", "lines": [{"catalog_item_id": toilet["id"], "quantity": 2}]})).json()

    edited = await api.put(f"/api/v1/quotes/{quote['id']}", json={
        "issued_on": "2026-11-22", "notes": "Valid for 30 days", "lines": [
            {"catalog_item_id": toilet["id"], "quantity": 1, "unit_price": 1200},
            {"catalog_item_id": door["id"], "quantity": 3, "note": "Main door"}]})
    body = edited.json()
    assert edited.status_code == 200
    assert (body["quote_no"], body["issued_on"], body["notes"], body["total"]) == (quote["quote_no"], "2026-11-22", "Valid for 30 days", 5700)
    assert [(l["description"], l["note"], l["unit_price"]) for l in body["lines"]] == [
        ("Toilet Blocker (5ml)", None, 1200), ("Door Blocker (5ml)", "Main door", 1500)]

    # The financial year numbers the quote, so the date cannot leave it.
    assert (await api.put(f"/api/v1/quotes/{quote['id']}", json={
        "issued_on": "2027-04-02", "lines": [{"catalog_item_id": toilet["id"]}]})).status_code == 400

    # Once part of it is on the bill it is no longer editable.
    await api.post(f"/api/v1/quotes/{quote['id']}/accept", json={"charge_date": "2026-11-25", "lines": [
        {"quote_line_id": body["lines"][0]["id"], "quantity": 1}]})
    locked = await api.put(f"/api/v1/quotes/{quote['id']}", json={
        "issued_on": "2026-11-22", "lines": [{"catalog_item_id": toilet["id"]}]})
    assert locked.status_code == 400 and "no longer be edited" in locked.json()["detail"]


async def test_cancel_several_charges_at_once(api):
    pid = await billed_property(api)
    charges = (await api.get(f"/api/v1/properties/{pid}")).json()["charges"]
    ids = [c["id"] for c in charges]
    done = await api.post("/api/v1/charges/void", json={"charge_ids": ids, "reason": "Entered by mistake"})
    assert done.status_code == 200 and all(c["void_reason"] == "Entered by mistake" for c in done.json())
    assert (await api.get(f"/api/v1/properties/{pid}")).json()["summary"]["billed"] == 0
    again = await api.post("/api/v1/charges/void", json={"charge_ids": ids, "reason": "Twice"})
    assert again.status_code == 400
    assert (await api.post("/api/v1/charges/void", json={"charge_ids": ["nope"], "reason": "x"})).status_code == 404


async def test_quote_advance_schedule_and_payments(api):
    pid = (await new_client(api))["properties"][0]["id"]
    other = (await new_client(api, "Someone Else"))["properties"][0]["id"]
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    quote = (await api.post(f"/api/v1/properties/{pid}/quotes", json={"issued_on": "2026-11-20", "lines": [
        {"catalog_item_id": toilet["id"], "quantity": 7}, {"kind": "discount", "description": "BNI", "unit_price": 501}]})).json()
    assert quote["total"] == 9999
    # 50% and 20% are rounded, the last stage takes the rest, so they add up exactly.
    assert [(s["percent"], s["amount"]) for s in quote["schedule"]] == [(50, 5000), (20, 2000), (30, 2999)]
    assert (quote["received"], quote["due_now"], quote["due_label"]) == (0, 5000, "Advance to confirm the order")

    # A part payment leaves the rest of the advance due.
    first = await api.post(f"/api/v1/properties/{pid}/payments", json={
        "amount": 2000, "method": "upi", "paid_on": "2026-11-21", "quote_id": quote["id"]})
    assert first.status_code == 201 and first.json()["quote_id"] == quote["id"]
    shown = (await api.get(f"/api/v1/properties/{pid}")).json()["quotes"][0]
    assert (shown["received"], shown["due_now"]) == (2000, 3000)

    # A payment not marked for the quote does not count towards it, and it must belong to this property.
    await api.post(f"/api/v1/properties/{pid}/payments", json={"amount": 500, "method": "cash", "paid_on": "2026-11-21"})
    assert (await api.get(f"/api/v1/properties/{pid}")).json()["quotes"][0]["received"] == 2000
    wrong = await api.post(f"/api/v1/properties/{other}/payments", json={
        "amount": 100, "method": "upi", "paid_on": "2026-11-21", "quote_id": quote["id"]})
    assert wrong.status_code == 400

    # An earlier payment can be marked afterwards, and the quote's stages move with its progress.
    loose = (await api.get(f"/api/v1/properties/{pid}")).json()["payments"]
    cash = next(p for p in loose if p["amount"] == 500)
    await api.patch(f"/api/v1/payments/{cash['id']}", json={"quote_id": quote["id"]})
    await api.post(f"/api/v1/quotes/{quote['id']}/approve", json={"approved_on": "2026-11-22"})
    await api.post(f"/api/v1/quotes/{quote['id']}/accept", json={"charge_date": "2026-11-25", "lines": [
        {"quote_line_id": quote["lines"][0]["id"], "quantity": 3}]})
    started = (await api.get(f"/api/v1/properties/{pid}")).json()["quotes"][0]
    assert (started["status"], started["received"], started["due_now"], started["due_label"]) == (
        "part_billed", 2500, 4500, "Before installation")

    # Cancelling a payment takes it off again; the PDF prints the schedule.
    await api.post(f"/api/v1/payments/{first.json()['id']}/void", json={"reason": "Bounced"})
    assert (await api.get(f"/api/v1/properties/{pid}")).json()["quotes"][0]["received"] == 500
    assert is_pdf(await api.get(f"/api/v1/quotes/{quote['id']}/pdf"))


async def test_report_pdf(api):
    pid = await billed_property(api)
    await api.post(f"/api/v1/properties/{pid}/visits", json={
        "visit_date": "2026-11-20", "purpose": "Site inspection", "observations": "Toilet in north-east"})
    await api.patch(f"/api/v1/properties/{pid}", json={"recommendations": "Shift the mandir to the north-east."})
    detail = (await api.get(f"/api/v1/properties/{pid}")).json()
    assert detail["recommendations"] == "Shift the mandir to the north-east."
    assert is_pdf(await api.get(f"/api/v1/properties/{pid}/report.pdf"))


@pytest.mark.parametrize("amount, words", [
    (0, "Rupees Zero Only"),
    (1500, "Rupees One Thousand Five Hundred Only"),
    (25500, "Rupees Twenty Five Thousand Five Hundred Only"),
    (465800, "Rupees Four Lakh Sixty Five Thousand Eight Hundred Only"),
    (10500000, "Rupees One Crore Five Lakh Only"),
])
def test_rupees_in_words(amount, words):
    assert rupees_in_words(amount) == words


def test_indian_number_grouping():
    assert [indian_number(n) for n in (500, 1500, 465800, 12345678)] == ["500", "1,500", "4,65,800", "1,23,45,678"]


def business(**overrides) -> Business:
    blank = {name: "" for name in Business.__dataclass_fields__}
    return Business(**blank | {"phones": [], "name": "Shree Vastu Vaibhav", "logo_data_uri": None,
                               "member_logo_data_uri": None, "gpay_data_uri": None} | overrides)


def test_upi_link_only_with_an_id_and_amount():
    assert upi_link(business(), 1000, "x") is None
    assert upi_link(business(upi_id="shop@okhdfcbank"), 0, "x") is None
    assert upi_link(business(upi_id="shop@okhdfcbank"), 4000, "B/2026-27/0001") == (
        "upi://pay?pa=shop%40okhdfcbank&pn=Shree%20Vastu%20Vaibhav&am=4000.00&cu=INR&tn=B%2F2026-27%2F0001")


def test_bill_html_shows_where_each_remedy_goes():
    line = SimpleNamespace(kind="charge", description="Door Blocker (15ml)", note="Shutter", quantity=2,
                           unit_price=2500, signed_amount=5000, charge_date=date(2026, 11, 20))
    bill = SimpleNamespace(bill_no="B/2026-27/0001", total=5000, paid=0, balance=5000, voided_at=None,
                           issued_on=date(2026, 11, 22), lines=[line])
    person = SimpleNamespace(name="Asha Naik", label="Flat 4", address=None, phone=None)
    html = render_html("bill.html", bill=bill, lines=bill.lines, client=person, prop=person, payments=[], methods={},
                       due=5000, upi_qr=None)
    assert "Door Blocker (15ml)" in html and "· Shutter" in html and "₹5,000" in html


def test_grouped_items_print_as_one_line():
    day = date(2026, 11, 20)
    line = lambda description, qty, price, kind="charge", printed=None, note=None: SimpleNamespace(
        description=description, note=note, quantity=qty, unit_price=price, kind=kind, charge_date=day, printed_as=printed)
    lines = [line("ADITI Devta (N7) Balancer (5ml)", 1, 1500, printed="Devta Balancer (5ml)", note="North"),
             line("Door Blocker (5ml)", 2, 1500, note="Entrance"),
             line("BRAHMA Devta Balancer (5ml)", 2, 1500, printed="Devta Balancer (5ml)"),
             line("BRAHMA Devta Balancer (15ml)", 1, 2500, printed="Devta Balancer (15ml)"),
             line("BNI Member Discount", 1, 650, kind="discount")]
    printed = printed_lines(lines, lambda l: l.printed_as, by_date=True)
    assert [(p.description, p.quantity, p.unit_price, p.note) for p in printed] == [
        ("Devta Balancer (5ml)", 3, 1500, None), ("Door Blocker (5ml)", 2, 1500, "Entrance"),
        ("Devta Balancer (15ml)", 1, 2500, None), ("BNI Member Discount", 1, 650, None)]
    assert sum(p.signed_amount for p in printed) == 3 * 1500 + 3000 + 2500 - 650
    detailed = printed_lines(lines, lambda l: None)
    assert [p.description for p in detailed] == [l.description for l in lines]


async def test_catalog_groups(api):
    groups = (await api.get("/api/v1/catalog/groups")).json()
    assert [(g["name"], g["printed_name"]) for g in groups][:4] == [
        ("Golden Devata Balancers", "Devta Balancer"), ("Major Devata Balancers", "Devta Balancer"),
        ("Devta Balancers", "Devta Balancer"), ("Direction Balancers", "Direction Balancer")]
    yantras = (await api.post("/api/v1/catalog/groups", json={"name": "Pyramids", "printed_name": "Vastu Pyramid"})).json()
    assert (yantras["printed_name"], yantras["position"]) == ("Vastu Pyramid", len(groups) + 1)
    assert (await api.post("/api/v1/catalog/groups", json={"name": "pyramids"})).status_code == 409

    toilet = await catalog_item(api, "Toilet Blocker", 5)
    moved = await api.patch(f"/api/v1/catalog/{toilet['id']}", json={"group_id": yantras["id"]})
    assert moved.status_code == 200 and moved.json()["group_id"] == yantras["id"]
    assert (await api.patch(f"/api/v1/catalog/{toilet['id']}", json={"group_id": "nope"})).status_code == 400
    assert (await api.delete(f"/api/v1/catalog/groups/{yantras['id']}")).status_code == 409   # not empty

    renamed = (await api.patch(f"/api/v1/catalog/groups/{yantras['id']}", json={"name": "Pyramids", "printed_name": ""})).json()
    assert renamed["printed_name"] is None


async def test_report_names_devtas_by_code_one_line_per_place(api):
    pid = (await new_client(api))["properties"][0]["id"]
    devtas = next(g for g in (await api.get("/api/v1/catalog/groups")).json() if g["name"] == "Devta Balancers")
    shikhi = (await api.post("/api/v1/catalog", json={"kind": "remedy", "name": "SHIKHI Devta Balancer", "size_ml": 5,
                                                       "unit_price": 1500, "group_id": devtas["id"], "code": " e1 "})).json()
    assert shikhi["code"] == "E1"
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    await api.post(f"/api/v1/properties/{pid}/charges", json={"charge_date": "2026-11-20", "lines": [
        {"catalog_item_id": shikhi["id"], "quantity": 1, "note": "Kitchen"},
        {"catalog_item_id": shikhi["id"], "quantity": 1, "note": "Bedroom"},
        {"catalog_item_id": toilet["id"], "quantity": 2, "note": "Both toilets"}]})
    from app.api.api_v1.endpoints import documents
    captured = {}
    original = documents.render_pdf
    documents.render_pdf = lambda template, **context: captured.update(context) or b"%PDF-"
    try:
        assert (await api.get(f"/api/v1/properties/{pid}/report.pdf")).status_code == 200
    finally:
        documents.render_pdf = original
    assert [(r["name"], r["note"], r["quantity"]) for r in captured["remedies"]] == [
        ("Devta Balancer E1 (5ml)", "Kitchen", 1), ("Devta Balancer E1 (5ml)", "Bedroom", 1),
        ("Toilet Blocker (5ml)", "Both toilets", 2)]


async def test_wheel_lists_every_position_with_its_remedy(api):
    wheel = (await api.get("/api/v1/devtas")).json()
    assert [p["ring"] for p in wheel].count("outer") == 32 and len(wheel) == 45
    by_key = {p["key"]: p for p in wheel}
    # The outer padas run clockwise from North, 11.25 degrees each; E4 is Mahendra, East.
    assert (by_key["N5"]["start"], by_key["E4"]["name"], by_key["E4"]["direction"]) == (0, "Mahendra", "East")
    assert by_key["N4"]["end"] == 360 and by_key["E2"]["direction"] == "East of North East"
    # A catalog Devta is found by its code, and the inner ones by name; one without a catalog item has none.
    shikhi = await api.post("/api/v1/catalog", json={"kind": "remedy", "name": "SHIKHI Devta (E1) Balancer",
                                                     "size_ml": 5, "unit_price": 1500, "code": "E1"})
    assert shikhi.status_code == 201
    await api.post("/api/v1/catalog", json={"kind": "remedy", "name": "BRAHMA Devta Balancer", "size_ml": 5, "unit_price": 1500})
    wheel = {p["key"]: p for p in (await api.get("/api/v1/devtas")).json()}
    assert [(i["name"], i["unit_price"]) for i in wheel["E1"]["items"]] == [("SHIKHI Devta (E1) Balancer", 1500)]
    assert [i["name"] for i in wheel["BRAHMA"]["items"]] == ["BRAHMA Devta Balancer"]
    assert wheel["E2"]["items"] == [] or all("E2" in i["name"] for i in wheel["E2"]["items"])
