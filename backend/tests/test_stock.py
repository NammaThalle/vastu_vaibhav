"""Supplier orders through the API: paste, match, receive, and the stock and cost they give."""
from pathlib import Path

from tests.test_api_flow import catalog_item, new_client

FIXTURES = Path(__file__).parent / "fixtures" / "supplier"


async def paste(api, name="pasted_delivery.txt"):
    response = await api.post("/api/v1/supplier/orders/paste", json={"text": (FIXTURES / name).read_text()})
    assert response.status_code == 201, response.text
    return response.json()


def level(overview, name, size_ml=5):
    return next(i for i in overview["items"] if i["name"] == name and i["size_ml"] == size_ml)


async def test_paste_then_match_products(api):
    order = await paste(api)
    assert (order["reference"], order["status"], order["received_on"]) == ("WH/OUT/00950", "received", "2026-11-02")
    assert order["unmatched_lines"] == 3 and order["business_cost"] == 0

    products = {p["name"]: p for p in (await api.get("/api/v1/supplier/products?unmatched_only=true")).json()}
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    opener = await catalog_item(api, "Virtual Door Opener", 5)
    # Same name and size as a catalog item: suggested straight away.
    assert products["Toilet Blocker 5ml"]["suggested_catalog_item_id"] == toilet["id"]

    for name, body in [("Toilet Blocker 5ml", {"parts": [{"catalog_item_id": toilet["id"]}]}),
                       ("Virtual Entry 5ml", {"parts": [{"catalog_item_id": opener["id"]}]}),
                       ("Pendulum Board 6 inch", {"not_for_business": True})]:
        response = await api.post(f"/api/v1/supplier/products/{products[name]['id']}/match", json=body)
        assert response.status_code == 200 and response.json()["matched"]

    detail = (await api.get(f"/api/v1/supplier/orders/{order['id']}")).json()
    assert detail["unmatched_lines"] == 0 and detail["business_cost"] == 4800

    overview = (await api.get("/api/v1/stock")).json()
    assert overview["products_to_match"] == 0
    toilet_level = level(overview, "Toilet Blocker")
    assert (toilet_level["in_stock"], toilet_level["latest_cost"], toilet_level["margin"]) == (4, 600, 900)


async def test_pasting_the_same_delivery_twice_is_refused(api):
    await paste(api)
    again = await api.post("/api/v1/supplier/orders/paste", json={"text": (FIXTURES / "pasted_delivery.txt").read_text()})
    assert again.status_code == 400 and "already" in again.json()["detail"]


async def test_new_catalog_item_from_supplier_product(api):
    await paste(api, "pasted_order_tabs.txt")
    products = {p["name"]: p for p in (await api.get("/api/v1/supplier/products")).json()}
    created = await api.post(f"/api/v1/supplier/products/{products['Door Blocker 15ml']['id']}/match",
                             json={"new_item": {"name": "Door Blocker", "size_ml": 15, "unit_price": 2500}})
    assert created.status_code == 409  # already in the catalog: pick it instead
    created = await api.post(f"/api/v1/supplier/products/{products['Door Blocker 15ml']['id']}/match",
                             json={"new_item": {"name": "Shutter Guard", "size_ml": 15, "unit_price": 2500}})
    assert created.status_code == 200 and created.json()["parts"][0]["name"] == "Shutter Guard 15ml"
    bad = await api.post(f"/api/v1/supplier/products/{products['Toilet Blocker 5ml']['id']}/match",
                         json={"not_for_business": True, "parts": [{"catalog_item_id": "x"}]})
    assert bad.status_code == 422


async def test_count_then_sales_then_delivery(api):
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    count = await api.post("/api/v1/stock/counts", json={"adjusted_on": "2026-11-03",
                                                         "counts": [{"catalog_item_id": toilet["id"], "quantity": 10}]})
    assert count.status_code == 201

    # The pasted delivery is dated 2 Nov, before the count, so it is already on the shelf.
    order = await paste(api)
    product = next(l["product"] for l in order["lines"] if l["description"] == "Toilet Blocker 5ml")
    await api.post(f"/api/v1/supplier/products/{product['id']}/match", json={"parts": [{"catalog_item_id": toilet["id"]}]})

    pid = (await new_client(api))["properties"][0]["id"]
    await api.post(f"/api/v1/properties/{pid}/charges", json={"charge_date": "2026-11-05", "lines": [
        {"catalog_item_id": toilet["id"], "quantity": 3}]})
    voided = (await api.post(f"/api/v1/properties/{pid}/charges", json={"charge_date": "2026-11-05", "lines": [
        {"catalog_item_id": toilet["id"], "quantity": 5}]})).json()[0]
    await api.post(f"/api/v1/charges/{voided['id']}/void", json={"reason": "wrong"})
    await api.post("/api/v1/stock/adjustments", json={"catalog_item_id": toilet["id"], "kind": "remove",
                                                      "quantity": 1, "reason": "Broken", "adjusted_on": "2026-11-06"})

    toilet_level = level((await api.get("/api/v1/stock")).json(), "Toilet Blocker")
    assert (toilet_level["in_stock"], toilet_level["counted_on"], toilet_level["billed"]) == (6, "2026-11-03", 3)
    assert toilet_level["low"] is False

    await api.post("/api/v1/stock/counts", json={"adjusted_on": "2026-11-07",
                                                 "counts": [{"catalog_item_id": toilet["id"], "quantity": 2}]})
    overview = (await api.get("/api/v1/stock")).json()
    assert level(overview, "Toilet Blocker")["in_stock"] == 2 and level(overview, "Toilet Blocker")["low"]
    home = (await api.get("/api/v1/home")).json()
    assert home["stock_counted"] and [i["name"] for i in home["low_stock"]] == ["Toilet Blocker"]


async def test_services_cannot_be_counted(api):
    inspection = await catalog_item(api, "Site Inspection")
    response = await api.post("/api/v1/stock/counts", json={"adjusted_on": "2026-11-03",
                                                            "counts": [{"catalog_item_id": inspection["id"], "quantity": 1}]})
    assert response.status_code == 400


async def test_correct_a_returned_line_and_clear_the_review(api):
    order = await paste(api)
    line = next(l for l in order["lines"] if l["description"] == "Toilet Blocker 5ml")
    fixed = (await api.patch(f"/api/v1/supplier/order-lines/{line['id']}", json={"quantity": 3})).json()
    assert next(l for l in fixed["lines"] if l["id"] == line["id"])["quantity"] == 3
    cancelled = (await api.patch(f"/api/v1/supplier/orders/{order['id']}", json={"status": "cancelled"})).json()
    assert (cancelled["status"], cancelled["received_on"]) == ("cancelled", None)


async def test_sync_needs_a_login(api):
    response = await api.post("/api/v1/supplier/sync")
    assert response.status_code == 400
    assert (await api.get("/api/v1/stock")).json()["sync"]["enabled"] is False


async def test_delete_unused_catalog_items_and_only_hide_used_ones(api):
    order = await paste(api)
    products = {p["name"]: p for p in (await api.get("/api/v1/supplier/products?unmatched_only=true")).json()}
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    await api.post(f"/api/v1/supplier/products/{products['Toilet Blocker 5ml']['id']}/match",
                   json={"parts": [{"catalog_item_id": toilet["id"]}]})
    assert toilet["in_use"] is False  # matched to a supplier product, but on no bill or count

    # Deleting it sends the supplier product back to the list to match.
    assert (await api.delete(f"/api/v1/catalog/{toilet['id']}")).status_code == 204
    assert all(i["id"] != toilet["id"] for i in (await api.get("/api/v1/catalog?include_inactive=true")).json())
    unmatched = {p["name"] for p in (await api.get("/api/v1/supplier/products?unmatched_only=true")).json()}
    assert "Toilet Blocker 5ml" in unmatched
    assert (await api.get(f"/api/v1/supplier/orders/{order['id']}")).status_code == 200

    # Counted stock is history: the item can be hidden but not deleted.
    opener = await catalog_item(api, "Virtual Door Opener", 5)
    await api.post("/api/v1/stock/counts", json={"adjusted_on": "2026-11-20",
                                                  "counts": [{"catalog_item_id": opener["id"], "quantity": 2}]})
    assert (await catalog_item(api, "Virtual Door Opener", 5))["in_use"] is True
    refused = await api.delete(f"/api/v1/catalog/{opener['id']}")
    assert refused.status_code == 409 and "only be hidden" in refused.json()["detail"]
    hidden = await api.patch(f"/api/v1/catalog/{opener['id']}", json={"is_active": False})
    assert hidden.status_code == 200 and hidden.json()["in_use"] is True


async def test_a_set_counts_each_remedy_in_it_at_an_equal_share(api):
    order = await paste(api)
    product = next(l["product"] for l in order["lines"] if l["description"] == "Virtual Entry 5ml")
    diti, shikhi = [(await api.post("/api/v1/catalog", json={"kind": "remedy", "name": name, "size_ml": 5,
                                                          "unit_price": 1500})).json()
                    for name in ("DITI Devta Balancer", "SHIKHI Devta Balancer")]

    # 4 sets at 600, each holding one DITI and two SHIKHI: 200 a bottle.
    matched = await api.post(f"/api/v1/supplier/products/{product['id']}/match", json={"parts": [
        {"catalog_item_id": diti["id"], "quantity": 1}, {"catalog_item_id": shikhi["id"], "quantity": 2}]})
    assert matched.status_code == 200
    assert [(p["name"], p["quantity"]) for p in matched.json()["parts"]] == [
        ("DITI Devta Balancer 5ml", 1), ("SHIKHI Devta Balancer 5ml", 2)]

    overview = (await api.get("/api/v1/stock")).json()
    assert [(l["in_stock"], l["latest_cost"]) for l in (level(overview, "DITI Devta Balancer"),
                                                         level(overview, "SHIKHI Devta Balancer"))] == [(4, 200), (8, 200)]
    detail = (await api.get(f"/api/v1/supplier/orders/{order['id']}")).json()
    assert detail["business_cost"] == 2400

    twice = await api.post(f"/api/v1/supplier/products/{product['id']}/match", json={"parts": [
        {"catalog_item_id": diti["id"]}, {"catalog_item_id": diti["id"]}]})
    assert twice.status_code == 422

    # Deleting one remedy of the set sends the whole set back to be matched again.
    assert (await api.delete(f"/api/v1/catalog/{diti['id']}")).status_code == 204
    unmatched = {p["name"] for p in (await api.get("/api/v1/supplier/products?unmatched_only=true")).json()}
    assert "Virtual Entry 5ml" in unmatched


async def test_used_at_home_leaves_stock_at_cost_and_is_no_sale(api):
    order = await paste(api)   # 4 Toilet Blockers at 600, received 2 Nov
    product = next(l["product"] for l in order["lines"] if l["description"] == "Toilet Blocker 5ml")
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    await api.post(f"/api/v1/supplier/products/{product['id']}/match", json={"parts": [{"catalog_item_id": toilet["id"]}]})

    home = await api.post("/api/v1/stock/adjustments", json={"catalog_item_id": toilet["id"], "kind": "home",
                                                             "quantity": 1, "reason": "Pooja room", "adjusted_on": "2026-11-10"})
    assert home.status_code == 201
    assert level((await api.get("/api/v1/stock")).json(), "Toilet Blocker")["in_stock"] == 3

    usage = (await api.get(f"/api/v1/catalog/{toilet['id']}/usage")).json()
    assert usage["uses"] == [] and usage["total_quantity"] == 0   # not a sale
    [use] = usage["home_uses"]
    assert (use["adjusted_on"], use["quantity"], use["note"], use["cost"]) == ("2026-11-10", 1, "Pooja room", 600)

    # Entered by mistake: taking it back puts the piece back in stock.
    assert (await api.delete(f"/api/v1/stock/adjustments/{use['adjustment_id']}")).status_code == 204
    assert level((await api.get("/api/v1/stock")).json(), "Toilet Blocker")["in_stock"] == 4


async def test_approved_quotes_say_what_to_order(api):
    pid = (await new_client(api))["properties"][0]["id"]
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    quote = (await api.post(f"/api/v1/properties/{pid}/quotes", json={"issued_on": "2026-11-20", "lines": [
        {"catalog_item_id": toilet["id"], "quantity": 6},
        {"kind": "discount", "description": "BNI Member Discount", "unit_price": 900}]})).json()
    assert quote["total"] == 8100
    assert (await api.get("/api/v1/stock")).json()["to_order"] == []   # sent, not approved: nothing promised

    approved = (await api.post(f"/api/v1/quotes/{quote['id']}/approve", json={"approved_on": "2026-11-22"})).json()
    assert (approved["status"], approved["approved_on"]) == ("approved", "2026-11-22")
    assert (await api.get(f"/api/v1/properties/{pid}")).json()["summary"]["billed"] == 0   # nothing due yet
    [line] = (await api.get("/api/v1/stock")).json()["to_order"]
    assert (line["name"], line["needed"], line["in_stock"], line["on_the_way"], line["to_order"]) == ("Toilet Blocker", 6, 0, 0, 6)

    # 4 arrive: only 2 left to order.
    order = await paste(api)
    product = next(l["product"] for l in order["lines"] if l["description"] == "Toilet Blocker 5ml")
    await api.post(f"/api/v1/supplier/products/{product['id']}/match", json={"parts": [{"catalog_item_id": toilet["id"]}]})
    [line] = (await api.get("/api/v1/stock")).json()["to_order"]
    assert (line["in_stock"], line["to_order"]) == (4, 2)

    # Taking the approval back, then installing: once on the bill, it is no longer to order.
    reopened = (await api.post(f"/api/v1/quotes/{quote['id']}/approve", json={"approved_on": None})).json()
    assert reopened["status"] == "open"
    await api.post(f"/api/v1/quotes/{quote['id']}/approve", json={"approved_on": "2026-11-22"})
    await api.post(f"/api/v1/quotes/{quote['id']}/accept", json={"charge_date": "2026-11-26"})
    assert (await api.get("/api/v1/stock")).json()["to_order"] == []
    assert (await api.get(f"/api/v1/properties/{pid}")).json()["summary"]["billed"] == 8100


async def test_cost_comes_from_orders_on_the_way_too(api):
    opener = await catalog_item(api, "Virtual Door Opener", 5)
    pasted = ("WH/OUT/00120\nDate: 20/11/2026\nPreparation\n"
              "[Virtual Entry 5ml](https://shop.example.com/shop/virtual-entry-5ml-34)\n"
              "4.00 Units\n₹ 650\n₹ 2,600\nTotal ₹ 2,600")
    order = (await api.post("/api/v1/supplier/orders/paste", json={"text": pasted})).json()
    assert order["status"] == "on_the_way" and order["supplier_name"] == "Grace Mystics"
    product = order["lines"][0]["product"]
    await api.post(f"/api/v1/supplier/products/{product['id']}/match", json={"parts": [{"catalog_item_id": opener["id"]}]})

    # Not received yet: no stock, but the price is already known.
    opener_level = level((await api.get("/api/v1/stock")).json(), "Virtual Door Opener")
    assert (opener_level["in_stock"], opener_level["on_the_way"], opener_level["latest_cost"]) == (0, 4, 650)


async def _order(db, reference, day, lines):
    """Save an order the way the sync does: (description, quantity, unit price, product number or None)."""
    from datetime import date
    from decimal import Decimal
    from app.models.enums import OrderSource
    from app.services.supplier.parse import ParsedLine, ParsedOrder
    from app.services.supplier.store import save_order
    parsed = [ParsedLine(name, qty, Decimal(price), Decimal(qty * price), product_ref=ref) for name, qty, price, ref in lines]
    order, _ = await save_order(db, ParsedOrder(reference=reference, order_date=date.fromisoformat(day),
                                                total=sum(l.amount for l in parsed), lines=parsed), OrderSource.SYNC)
    await db.commit()
    return order


async def test_discounts_spread_over_products_and_payments_do_not(api, db):
    toilet = await catalog_item(api, "Toilet Blocker", 5)
    await _order(db, "S00100", "2026-06-01", [("Toilet Blocker 5ml", 10, 600, "36")])
    order = await _order(db, "S00200", "2026-09-01", [
        ("Toilet Blocker 5ml", 8, 650, "36"), ("Pendulum Board", 1, 800, "99"),
        ("10% on your order", 1, -600, None), ("Standard delivery", 1, 0, None), ("Pay with eWallet", 1, -1000, None)])
    products = {p["name"]: p for p in (await api.get("/api/v1/supplier/products")).json()}
    await api.post(f"/api/v1/supplier/products/{products['Toilet Blocker 5ml']['id']}/match",
                   json={"parts": [{"catalog_item_id": toilet["id"]}]})
    await api.post(f"/api/v1/supplier/products/{products['Pendulum Board']['id']}/match", json={"not_for_business": True})

    detail = (await api.get(f"/api/v1/supplier/orders/{order.id}")).json()
    assert [l["kind"] for l in detail["lines"]] == ["product", "product", "discount", "charge", "payment"]
    # 600 off 6,000 of products is 10%: each 650 bottle really cost 585. The wallet only paid for it.
    assert level((await api.get("/api/v1/stock")).json(), "Toilet Blocker")["latest_cost"] == 585
    assert detail["business_cost"] == 8 * 585

    # A "discount" that was really paid from an advance: mark it as a payment and the cost is the list price.
    discount = next(l for l in detail["lines"] if l["kind"] == "discount")
    changed = (await api.patch(f"/api/v1/supplier/order-lines/{discount['id']}", json={"kind": "payment"})).json()
    assert changed["business_cost"] == 8 * 650
    assert level((await api.get("/api/v1/stock")).json(), "Toilet Blocker")["latest_cost"] == 650
    product_line = detail["lines"][0]
    assert (await api.patch(f"/api/v1/supplier/order-lines/{product_line['id']}", json={"kind": "charge"})).status_code == 400
    assert (await api.patch(f"/api/v1/supplier/order-lines/{discount['id']}", json={"quantity": 2})).status_code == 400

    # A sale earns its price minus the cost on its own date: 600 before the September order, 650 after.
    pid = (await new_client(api))["properties"][0]["id"]
    for day in ("2026-07-10", "2026-10-10"):
        await api.post(f"/api/v1/properties/{pid}/charges", json={"charge_date": day, "lines": [
            {"catalog_item_id": toilet["id"], "quantity": 2, "unit_price": 1500}]})
    usage = (await api.get(f"/api/v1/catalog/{toilet['id']}/usage")).json()
    assert [(u["charge_date"], u["earned"]) for u in usage["uses"]] == [("2026-10-10", 1700), ("2026-07-10", 1800)]


async def test_purchase_from_another_vendor(api):
    surya = await catalog_item(api, "Surya Pratima")
    body = {"vendor": "Murti Kendra ", "purchased_on": "2026-11-10", "lines": [
        {"catalog_item_id": surya["id"], "quantity": 3, "unit_cost": 400}]}
    first = (await api.post("/api/v1/supplier/purchases", json=body))
    assert first.status_code == 201, first.text
    first = first.json()
    assert (first["supplier_name"], first["reference"], first["status"], first["received_on"], first["source"]) == (
        "Murti Kendra", "Bought 10 Nov 2026", "received", "2026-11-10", "manual")
    assert first["unmatched_lines"] == 0 and first["business_cost"] == 1200

    # Same vendor in other capitals, same day: one vendor, a second reference, and the newer price.
    second = (await api.post("/api/v1/supplier/purchases", json={**body, "vendor": "murti kendra", "lines": [
        {"catalog_item_id": surya["id"], "quantity": 1, "unit_cost": 450}]})).json()
    assert (second["supplier_name"], second["reference"]) == ("Murti Kendra", "Bought 10 Nov 2026 (2)")
    surya_level = level((await api.get("/api/v1/stock")).json(), "Surya Pratima", size_ml=None)
    assert (surya_level["in_stock"], surya_level["latest_cost"]) == (4, 450)
    assert (await api.get("/api/v1/stock")).json()["products_to_match"] == 0

    service = await catalog_item(api, "Site Inspection")
    refused = await api.post("/api/v1/supplier/purchases", json={**body, "lines": [
        {"catalog_item_id": service["id"], "quantity": 1, "unit_cost": 10}]})
    assert refused.status_code == 400
