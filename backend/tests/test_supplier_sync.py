"""The supplier sync against a fake Odoo portal (httpx MockTransport, synthetic pages)."""
from datetime import timedelta
from pathlib import Path

import httpx
import pytest
from sqlalchemy import select

from app.models import SupplierOrder, SyncRun
from app.services.supplier.client import PortalClient
from app.services.supplier.sync import SyncBusy, run_sync, start_run
from app.utils.clock import utc_now

FIXTURES = Path(__file__).parent / "fixtures" / "supplier"


def page(name: str) -> str:
    return (FIXTURES / name).read_text(encoding="utf-8")


class FakePortal:
    def __init__(self):
        self.order_1234 = "order_on_the_way.html"
        self.requests: list[str] = []
        self.signed_in = False
        self.mfa = False

    def __call__(self, request: httpx.Request) -> httpx.Response:
        path = request.url.path
        self.requests.append(f"{request.method} {path}")
        if path == "/web/login" and request.method == "GET":
            return httpx.Response(200, text=page("login.html"))
        if path == "/web/login":
            form = dict(httpx.QueryParams(request.content.decode()))
            if (form.get("login") == "buyer@example.com" and form.get("password") == "right"
                    and form.get("csrf_token") == "fake-csrf" and form.get("type") == "password"):
                self.signed_in = True
                return httpx.Response(303, headers={"location": "/my/orders"})
            return httpx.Response(200, text=page("login.html"))
        if path == "/website/action/msvi-login":
            form = dict(httpx.QueryParams(request.content.decode()))
            if form.get("csrf_token") != "fake-csrf":
                return httpx.Response(400, text="Session expired")
            if form.get("login") == "9876500000":
                return httpx.Response(200, json={"ok": False, "e": "multi"})
            if form.get("login") == "9876543210" and form.get("password") == "right":
                self.signed_in = True
                return httpx.Response(200, json={"ok": True, "mfa": self.mfa})
            return httpx.Response(200, json={"ok": False})
        if not self.signed_in:
            return httpx.Response(303, headers={"location": "/web/login?redirect=" + path})
        pages = {"/my/orders": "order_list_page1.html", "/my/orders/page/2": "order_list_page2.html",
                 "/my/orders/1300": "order_with_return.html", "/my/orders/1234": self.order_1234,
                 "/my/orders/1100": "order_does_not_add_up.html"}
        if path in pages:
            return httpx.Response(200, text=page(pages[path]))
        return httpx.Response(404, text="not found")


def client(portal: FakePortal, password: str = "right", login: str = "buyer@example.com") -> PortalClient:
    return PortalClient("https://shop.example.com", login, password,
                        transport=httpx.MockTransport(portal), pause=0)


async def test_sync_reads_new_orders_and_follows_them_to_received(db):
    portal = FakePortal()
    run = await run_sync(db, await start_run(db), client(portal))
    assert (run.orders_added, run.orders_updated, run.ok) == (2, 0, False)
    assert "S01310" in run.message  # the page that does not add up is reported, not saved
    assert (run.orders_to_read, run.orders_read) == (3, 3)
    from app.services.supplier.sync import problem_folder
    assert (problem_folder() / "order-1100.html").exists()  # kept so the reader can be fixed against it

    orders = {o.reference: o for o in await db.scalars(select(SupplierOrder))}
    assert set(orders) == {"S01234", "S01300"}
    assert orders["S01234"].status == "on_the_way" and orders["S01234"].external_id == "1234"
    assert orders["S01300"].status == "received" and "WH/IN/00007" in orders["S01300"].needs_review
    assert len(orders["S01234"].lines) == 5 and orders["S01234"].total == 5800

    portal.order_1234 = "order_received.html"
    portal.requests.clear()
    run = await run_sync(db, await start_run(db), client(portal))
    assert (run.orders_added, run.orders_updated) == (0, 1)
    await db.refresh(orders["S01234"])
    assert orders["S01234"].status == "received" and str(orders["S01234"].received_on) == "2026-11-14"
    assert "GET /my/orders/1300" not in portal.requests  # received orders are not fetched again


async def test_an_order_already_pasted_is_not_a_problem(api, db):
    # Paste the delivery of order 1300 first, then let the sync find the whole order.
    pasted = ("WH/OUT/00110\nDate: 13/11/2026\n[Toilet Blocker 5ml](https://shop.example.com/shop/toilet-blocker-5ml-36)\n"
              "5.00 Units\n₹ 600\n₹ 3,000\nTotal ₹ 3,000")
    assert (await api.post("/api/v1/supplier/orders/paste", json={"text": pasted})).status_code == 201
    run = await run_sync(db, await start_run(db), client(FakePortal()))
    assert "1 already pasted" in run.message and "S01300" not in run.message
    assert {o.reference for o in await db.scalars(select(SupplierOrder))} == {"WH/OUT/00110", "S01234"}


async def test_wrong_password_is_reported_and_nothing_else_is_fetched(db):
    portal = FakePortal()
    run = await run_sync(db, await start_run(db), client(portal, password="wrong"))
    assert run.ok is False and "did not accept the login" in run.message
    assert portal.requests == ["GET /web/login", "POST /web/login"]
    assert "wrong" not in run.message


async def test_sync_signs_in_with_a_phone_number(db):
    portal = FakePortal()
    run = await run_sync(db, await start_run(db), client(portal, login=" 9876543210 "))
    assert run.orders_added == 2, run.message
    assert portal.requests[:3] == ["GET /web/login", "POST /website/action/msvi-login", "GET /my/orders"]


@pytest.mark.parametrize("login, password, mfa, message", [
    ("9876543210", "wrong", False, "did not accept the login"),
    ("9876500000", "right", False, "More than one supplier account"),
    ("9876543210", "right", True, "one-time code"),
])
async def test_phone_sign_in_problems_are_reported(db, login, password, mfa, message):
    portal = FakePortal()
    portal.mfa = mfa
    run = await run_sync(db, await start_run(db), client(portal, password=password, login=login))
    assert run.ok is False and message in run.message
    assert not any(r.startswith("GET /my/orders/") for r in portal.requests)


async def test_only_one_sync_at_a_time(db):
    await start_run(db)
    with pytest.raises(SyncBusy):
        await start_run(db)
    stuck = await db.scalar(select(SyncRun))
    stuck.started_at = utc_now() -timedelta(hours=1)
    await db.commit()
    await start_run(db)  # a run stuck for an hour no longer blocks
    await db.refresh(stuck)
    assert stuck.ok is False and stuck.finished_at is not None


async def test_a_return_that_was_checked_is_not_flagged_again(db):
    from datetime import date
    from decimal import Decimal

    from app.models.enums import OrderSource
    from app.services.supplier.parse import ParsedDelivery, ParsedLine, ParsedOrder
    from app.services.supplier.store import save_order

    def order(*deliveries):
        return ParsedOrder(reference="S00500", order_date=date(2026, 11, 20), total=Decimal("600"),
                           lines=[ParsedLine("Toilet Blocker 5ml", 1, Decimal("600"), Decimal("600"), product_ref="36")],
                           deliveries=[ParsedDelivery(n, s, date(2026, 11, 22)) for n, s in deliveries])

    first = ("WH/OUT/00500", "Waiting")
    saved, _ = await save_order(db, order(first, ("WH/IN/00001", "Done")), OrderSource.SYNC)
    assert "WH/IN/00001" in saved.needs_review

    saved.needs_review = None   # the user marks it checked
    await db.commit()
    again, _ = await save_order(db, order(first, ("WH/IN/00001", "Done")), OrderSource.SYNC)
    assert again.needs_review is None   # the same return, seen again on the next sync

    newer, _ = await save_order(db, order(first, ("WH/IN/00001", "Done"), ("WH/IN/00002", "Done")), OrderSource.SYNC)
    assert "WH/IN/00002" in newer.needs_review and "WH/IN/00001" not in newer.needs_review
