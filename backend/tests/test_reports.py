"""Reports: every figure is checked by hand against a small, known month."""
from tests.test_api_flow import catalog_item, new_client
from tests.test_stock import paste


async def known_month(api) -> str:
    """4 Toilet Blockers and 4 Virtual Door Openers bought at 600 (and a 300 pendulum for personal use)
    on 2 Nov; then 2 Toilet Blockers sold, a consultation, a discount, a payment and a piece taken home."""
    order = await paste(api)
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    opener = await catalog_item(api, "Virtual Door Opener", 5)
    for line, body in [("Toilet Blocker 5ml", {"parts": [{"catalog_item_id": toilet["id"]}]}),
                       ("Virtual Entry 5ml", {"parts": [{"catalog_item_id": opener["id"]}]}),
                       ("Pendulum Board 6 inch", {"not_for_business": True})]:
        product = next(l["product"] for l in order["lines"] if l["description"] == line)
        await api.post(f"/api/v1/supplier/products/{product['id']}/match", json=body)

    pid = (await new_client(api))["properties"][0]["id"]
    await api.post(f"/api/v1/properties/{pid}/charges", json={"charge_date": "2026-11-10", "lines": [
        {"catalog_item_id": toilet["id"], "quantity": 2, "note": "Both toilets"},
        {"description": "Initial consultation fee", "unit_price": 2000},
        {"kind": "discount", "description": "Special Discount", "unit_price": 500}]})
    await api.post(f"/api/v1/properties/{pid}/payments", json={"amount": 3000, "method": "upi", "paid_on": "2026-11-12"})
    await api.post("/api/v1/stock/adjustments", json={"catalog_item_id": toilet["id"], "kind": "home", "quantity": 1,
                                                       "reason": "Pooja room", "adjusted_on": "2026-11-15"})
    return pid


async def report(api, name, start="2026-04-01", end="2026-11-30"):
    response = await api.get(f"/api/v1/reports/{name}?from={start}&to={end}")
    assert response.status_code == 200, response.text
    return response.json()


async def test_sales_receipts_and_dues(api):
    await known_month(api)
    sales = await report(api, "sales")
    assert [(r["description"], r["amount"], r["type"]) for r in sales["rows"]] == [
        ("Toilet Blocker (5ml)", 3000, "goods"), ("Initial consultation fee", 2000, "services"),
        ("Special Discount", -500, "discount")]
    assert sales["totals"]["amount"] == 4500

    receipts = await report(api, "receipts")
    assert [(r["receipt"], r["method"], r["amount"]) for r in receipts["rows"]] == [("R/2026-27/0001", "upi", 3000)]

    dues = await report(api, "dues", end="2026-11-30")
    [row] = dues["rows"]
    assert (row["due"], row["current"], row["d31"], row["d90"]) == (1500, 1500, 0, 0)
    # Ninety days on, the same 1,500 is over ninety days old.
    assert (await report(api, "dues", end="2027-03-01"))["rows"][0]["d90"] == 1500


async def test_purchases_earnings_and_home_use(api):
    await known_month(api)
    [order] = (await report(api, "purchases"))["rows"]
    assert (order["business"], order["personal"], order["unmatched"], order["net"]) == (4800, 300, 0, 5100)

    [row] = (await report(api, "earnings"))["rows"]
    assert (row["remedy"], row["quantity"], row["sales"], row["cost"], row["earned"]) == ("Toilet Blocker 5ml", 2, 3000, 1200, 1800)

    home = await report(api, "home_use")
    assert [(r["quantity"], r["unit_cost"], r["cost"]) for r in home["rows"]] == [(1, 600, 600)]


async def test_stock_movement_ties_and_is_valued_at_average_cost(api):
    await known_month(api)
    stock = {r["remedy"]: r for r in (await report(api, "stock", "2026-11-01", "2026-11-30"))["rows"]}
    toilet = stock["Toilet Blocker 5ml"]
    assert (toilet["opening"], toilet["received"], toilet["sold"], toilet["home"], toilet["closing"]) == (0, 4, 2, 1, 1)
    assert (toilet["other"], toilet["average_cost"], toilet["value"]) == (0, 600, 600)
    assert stock["Virtual Door Opener 5ml"]["value"] == 2400
    # Opening plus what came in, less what went out, is closing, for every remedy.
    for row in stock.values():
        assert row["opening"] + row["received"] - row["sold"] - row["home"] + row["other"] == row["closing"]
    # Before the purchase there was nothing, and the following month starts from November's closing.
    assert (await report(api, "stock", "2026-10-01", "2026-10-31"))["rows"] == []
    december = {r["remedy"]: r for r in (await report(api, "stock", "2026-12-01", "2026-12-31"))["rows"]}
    assert december["Toilet Blocker 5ml"]["opening"] == 1


async def test_summary_and_month_by_month_agree(api):
    await known_month(api)
    summary = {r["label"]: r["amount"] for r in (await report(api, "summary"))["rows"]}
    assert summary["Sales of goods (remedies)"] == 3000 and summary["Sales of services"] == 2000
    assert (summary["Discounts"], summary["Sales after discounts"], summary["Money received"], summary["Received by upi"]) == (-500, 4500, 3000, 3000)
    assert (summary["Money pending at the end"], summary["Purchases, net"], summary["Profit on remedies sold"]) == (1500, 5100, 1800)
    assert (summary["Goods taken for own use, at cost"], summary["Closing stock, at average cost"]) == (600, 3000)
    # Net sales less collections is what is owed.
    assert summary["Sales after discounts"] - summary["Money received"] == summary["Money pending at the end"]
    keys = {r["key"]: r["amount"] for r in (await report(api, "summary"))["rows"]}
    assert (keys["net_sales"], keys["collected"], keys["dues"], keys["earned"]) == (4500, 3000, 1500, 1800)

    monthly = await report(api, "monthly")
    november = next(r for r in monthly["rows"] if r["month"] == "2026-11")
    assert (november["net"], november["collected"], november["purchases"], november["earned"]) == (4500, 3000, 5100, 1800)
    assert monthly["totals"]["net"] == summary["Sales after discounts"] and len(monthly["rows"]) == 8   # April to November


async def test_voided_lines_are_left_out_and_counted(api):
    pid = await known_month(api)
    charge = next(c for c in (await api.get(f"/api/v1/properties/{pid}")).json()["charges"] if c["description"] == "Initial consultation fee")
    await api.post(f"/api/v1/charges/{charge['id']}/void", json={"reason": "Waived"})
    sales = await report(api, "sales")
    assert sales["totals"]["amount"] == 2500 and any("1 voided line" in n for n in sales["notes"])


async def test_downloads_and_errors(api):
    await known_month(api)
    csv = await api.get("/api/v1/reports/sales?from=2026-04-01&to=2026-11-30&format=csv")
    assert csv.status_code == 200 and csv.headers["content-type"].startswith("text/csv")
    lines = csv.text.lstrip("﻿").splitlines()
    assert lines[0] == "Date,Client,Property,Description,Where,Qty,Rate,Amount,Type"
    assert lines[-1].startswith("Total") and lines[-1].endswith(",4500,")
    monthly = await api.get("/api/v1/reports/monthly?from=2026-10-01&to=2026-11-30&format=csv")
    assert monthly.text.lstrip("\ufeff").splitlines()[1].startswith("Oct 2026,")
    for name in ("summary", "monthly", "sales", "dues", "stock"):
        pdf = await api.get(f"/api/v1/reports/{name}?from=2026-04-01&to=2026-11-30&format=pdf")
        assert pdf.status_code == 200 and pdf.content.startswith(b"%PDF"), name
    assert (await api.get("/api/v1/reports/nope")).status_code == 404
    assert (await api.get("/api/v1/reports/sales?from=2026-12-01&to=2026-11-01")).status_code == 400
