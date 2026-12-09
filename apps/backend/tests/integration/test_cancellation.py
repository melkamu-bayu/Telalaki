"""Cancellation after assignment, fees and no-show (M6.5): API-042/043, FR-CUS-19, FR-DRV-13,
DOC-16 §7 (C1-C4) and the ledger posting, the late-driver waiver, the unpaid fee carried onto
the next cash trip, and refusing cancellation after pickup."""

import datetime as dt
import uuid
from typing import Any

import httpx
import pytest

from telalaki.core import db
from telalaki.core.config import get_settings
from telalaki.modules.ledger.api import reconcile
from telalaki.modules.notifications.api import process_outbox
from tests.integration.auth_helpers import AuthEnv
from tests.integration.test_dispatch import _driver
from tests.integration.test_quotes import _customer
from tests.integration.test_trip_progress import AT_DROPOFF, AT_PICKUP, _assigned, _event
from tests.integration.test_trip_progress import env as env
from tests.integration.test_trips import _booking, _key, _quote

pytestmark = pytest.mark.integration


async def _preview(c: httpx.AsyncClient, customer: dict[str, str], trip_id: str) -> dict[str, Any]:
    r = await c.get(f"/v1/trips/{trip_id}/cancellation-preview", headers=customer)
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    return dict(r.json())


async def _cancel(
    c: httpx.AsyncClient, customer: dict[str, str], trip_id: str, fee: int | None = None
) -> httpx.Response:
    body: dict[str, Any] = {"reason_code": "CHANGED_MIND"}
    if fee is not None:
        body["accepted_fee"] = {"amount": fee}
    return await c.post(f"/v1/trips/{trip_id}/cancel", headers=customer | _key(), json=body)


async def _shift(env: AuthEnv, trip_id: str, column: str, minutes: int) -> None:
    await env.db.execute(
        f"UPDATE trips SET {column} = {column} - make_interval(mins => $2) WHERE id = $1",  # noqa: S608
        uuid.UUID(trip_id),
        minutes,
    )


async def _basis(env: AuthEnv, trip_id: str) -> tuple[int, int, int]:
    """Transport fare, base fare and commission bps of the trip's quote."""
    b = await env.db.fetchval(
        "SELECT q.breakdown FROM trips t JOIN quotes q ON q.id = t.quote_id WHERE t.id = $1",
        uuid.UUID(trip_id),
    )
    import json

    b = json.loads(b) if isinstance(b, str) else b
    base = next(ln["amount"] for ln in b["lines"] if ln["code"] == "BASE_FARE")
    return b["transport_fare"], base, b["commission_bps"]


def _bps(amount: int, bps: int) -> int:
    return (amount * bps + 5000) // 10_000


async def _wallet(d: Any) -> int:
    r = await d.get("/wallet")
    assert r.status_code == 200, r.text
    return int(r.json()["balance"]["amount"])


async def _receivable(env: AuthEnv, customer_id: uuid.UUID) -> int:
    return int(
        await env.db.fetchval(
            "SELECT coalesce(sum(balance_santim), 0) FROM ledger_accounts"
            " WHERE account_type = 'CUSTOMER_RECEIVABLE' AND owner_user_id = $1",
            customer_id,
        )
    )


async def _customer_id(env: AuthEnv, trip_id: str) -> uuid.UUID:
    return uuid.UUID(
        str(
            await env.db.fetchval("SELECT customer_id FROM trips WHERE id = $1", uuid.UUID(trip_id))
        )
    )


async def test_free_within_grace_frees_the_driver(env: AuthEnv) -> None:
    async with env.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env, c)
        p = await _preview(c, customer, trip_id)
        assert (p["allowed"], p["scenario"], p["fee"]["amount"]) == (True, "WITHIN_GRACE", 0)
        assert p["free_until"] is not None
        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert "CANCEL" in trip["allowed_actions"]
        r = await _cancel(c, customer, trip_id)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "CANCELLED"
        assert r.json()["payment"]["cancellation_fee"] is None
        assert (await d.get("/trips/active")).status_code == 204
    row = await env.db.fetchrow(
        "SELECT end_reason, ended_at FROM driver_assignments WHERE trip_id = $1", uuid.UUID(trip_id)
    )
    assert row["end_reason"] == "TRIP_CANCELLED"
    current = await env.db.fetchval(
        "SELECT current_trip_id FROM drivers WHERE user_id = $1", uuid.UUID(driver_id)
    )
    assert current is None
    event = await env.db.fetchrow(
        "SELECT payload FROM outbox_events"
        " WHERE aggregate_id = $1 AND event_type = 'trip.cancelled'",
        uuid.UUID(trip_id),
    )
    assert '"driver_id"' in str(event["payload"])
    assert await _receivable(env, await _customer_id(env, trip_id)) == 0


async def test_fee_after_grace_is_shared_and_collected_on_the_next_cash_trip(env: AuthEnv) -> None:
    async with env.client() as c:
        d, _, customer, trip_id = await _assigned(env, c)
        await _shift(env, trip_id, "assigned_at", 5)
        p = await _preview(c, customer, trip_id)
        assert (p["scenario"], p["fee"]["amount"]) == ("CUSTOMER_AFTER_GRACE", 5000)
        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert trip["cancellation"] == {"allowed": True, "fee": {"amount": 5000, "currency": "ETB"}}

        r = await _cancel(c, customer, trip_id)
        assert r.status_code == 409  # the fee must be accepted
        assert r.json()["code"] == "CANCELLATION_FEE_CHANGED"
        assert r.json()["fee"]["amount"] == 5000
        r = await _cancel(c, customer, trip_id, fee=4000)
        assert r.status_code == 409
        before = await _wallet(d)
        r = await _cancel(c, customer, trip_id, fee=5000)
        assert r.status_code == 200, r.text
        assert r.json()["payment"]["cancellation_fee"]["amount"] == 5000

        _, _, commission_bps = await _basis(env, trip_id)
        share = 5000 - _bps(5000, commission_bps)
        assert await _wallet(d) == before + share
        customer_id = await _customer_id(env, trip_id)
        assert await _receivable(env, customer_id) == 5000

        # The fee is owed: digital bookings are refused, the next cash trip carries it.
        quote_id = await _quote(c, customer)
        r = await c.post(
            "/v1/trips",
            headers=customer | _key(),
            json=_booking(quote_id, payment_method="DIGITAL"),
        )
        assert r.status_code == 409
        assert r.json()["code"] == "OUTSTANDING_BALANCE"
        r = await c.post("/v1/trips", headers=customer | _key(), json=_booking(quote_id))
        assert r.status_code == 201, r.text
        second = r.json()
        assert second["payment"]["previous_balance"]["amount"] == 5000

        # Deliver it with a new driver and collect fare plus the old fee.
        from tests.integration.test_dispatch import _offer, _tick

        d2, _ = await _driver(env, c, 0.5)
        await _tick(env)
        offer = await _offer(d2)
        if offer is None:  # the first driver may be nearer; either can take it
            offer, d2 = await _offer(d), d
        assert offer is not None
        r = await c.post(f"/v1/driver/offers/{offer['id']}/accept", headers=d2.auth | _key())
        assert r.status_code == 200, r.text
        code = (await c.get(f"/v1/trips/{second['id']}", headers=customer)).json()["delivery_code"]
        for kind, where, extra in (
            ("ARRIVED_AT_PICKUP", AT_PICKUP, {}),
            ("START_LOADING", AT_PICKUP, {}),
            ("PICKED_UP", AT_PICKUP, {"photo_file_ids": [await d2.upload("PICKUP_PHOTO")]}),
            ("ARRIVED_AT_DROPOFF", AT_DROPOFF, {}),
        ):
            assert (await _event(d2, second["id"], kind, where, **extra)).status_code == 200
        r = await _event(
            d2, second["id"], "DELIVERED", AT_DROPOFF, delivery_code=code, receiver_name="Mulu",
            photo_file_ids=[await d2.upload("DELIVERY_PHOTO")],
        )  # fmt: skip
        due = r.json()["cash_to_collect"]["amount"]
        assert due == second["payment"]["quoted_total"]["amount"] + 5000
        r = await c.post(
            f"/v1/driver/trips/{second['id']}/cash-confirmation",
            headers=d2.auth | _key(),
            json={"amount": {"amount": due}},
        )
        assert r.status_code == 200, r.text
        assert await _receivable(env, customer_id) == 0

    engine = db.create_engine(get_settings().database_url.get_secret_value())
    try:
        async with db.create_session_factory(engine)() as session:
            assert (await reconcile(session)).ok
    finally:
        await engine.dispose()


async def test_late_driver_waives_the_fee(env: AuthEnv) -> None:
    async with env.client() as c:
        _, _, customer, trip_id = await _assigned(env, c)
        await _shift(env, trip_id, "assigned_at", 40)
        await _shift(env, trip_id, "pickup_eta_at", 40)  # ETA passed 40 min ago (> 10 min)
        p = await _preview(c, customer, trip_id)
        assert (p["scenario"], p["fee"]["amount"], p["fee_waived_driver_late"]) == (
            "CUSTOMER_AFTER_GRACE", 0, True,
        )  # fmt: skip
        r = await _cancel(c, customer, trip_id)
        assert r.status_code == 200, r.text
        assert await _receivable(env, await _customer_id(env, trip_id)) == 0


async def test_after_arrival_and_after_pickup(env: AuthEnv) -> None:
    async with env.client() as c:
        d, _, customer, trip_id = await _assigned(env, c)
        assert (await _event(d, trip_id, "ARRIVED_AT_PICKUP", AT_PICKUP)).status_code == 200
        transport, base, _ = await _basis(env, trip_id)
        expected = max(_bps(transport, 2000), base)
        p = await _preview(c, customer, trip_id)
        assert (p["scenario"], p["fee"]["amount"]) == ("CUSTOMER_AFTER_ARRIVAL", expected)

        assert (await _event(d, trip_id, "START_LOADING", AT_PICKUP)).status_code == 200
        r = await _event(
            d, trip_id, "PICKED_UP", AT_PICKUP, photo_file_ids=[await d.upload("PICKUP_PHOTO")]
        )
        assert r.status_code == 200
        p = await _preview(c, customer, trip_id)
        assert (p["allowed"], p["scenario"]) == (False, "NOT_ALLOWED")
        r = await _cancel(c, customer, trip_id, fee=expected)
        assert r.status_code == 409
        assert r.json()["code"] == "INVALID_STATE_TRANSITION"
        other = await _customer(env, c)
        r = await c.get(f"/v1/trips/{trip_id}/cancellation-preview", headers=other)
        assert r.status_code == 404


async def test_customer_no_show(env: AuthEnv) -> None:
    async with env.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env, c)
        assert (await _event(d, trip_id, "ARRIVED_AT_PICKUP", AT_PICKUP)).status_code == 200
        now = dt.datetime.now(dt.UTC)
        calls = [(now - dt.timedelta(minutes=m)).isoformat() for m in (10, 4)]
        r = await _event(d, trip_id, "CUSTOMER_NO_SHOW", AT_PICKUP, call_attempts=calls)
        assert r.status_code == 409
        assert r.json()["code"] == "NO_SHOW_TOO_EARLY"

        await _shift(env, trip_id, "arrived_pickup_at", 16)
        old = [(now - dt.timedelta(minutes=30)).isoformat()] * 2  # before arrival: not counted
        r = await _event(d, trip_id, "CUSTOMER_NO_SHOW", AT_PICKUP, call_attempts=old)
        assert r.status_code == 422
        assert r.json()["code"] == "CALLS_REQUIRED"

        before = await _wallet(d)
        r = await _event(d, trip_id, "CUSTOMER_NO_SHOW", AT_PICKUP, call_attempts=calls)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "CANCELLED"
        transport, base, commission_bps = await _basis(env, trip_id)
        fee = max(_bps(transport, 2000), base)
        assert await _wallet(d) == before + fee - _bps(fee, commission_bps)

        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert trip["status"] == "CANCELLED"
        assert trip["payment"]["cancellation_fee"]["amount"] == fee
        row = await env.db.fetchrow(
            "SELECT cancelled_by, cancel_reason_code FROM trips WHERE id = $1", uuid.UUID(trip_id)
        )
        assert tuple(row) == ("SYSTEM", "CUSTOMER_NO_SHOW")
        assert (await d.get("/trips/active")).status_code == 204
        engine = db.create_engine(get_settings().database_url.get_secret_value())
        try:
            await process_outbox(db.create_session_factory(engine), dt.datetime.now(dt.UTC))
        finally:
            await engine.dispose()
        inbox = (await c.get("/v1/notifications", headers=customer)).json()["items"]
        notice = next(n for n in inbox if n["event_code"] == "trip.cancelled_no_show")
        assert f"{fee / 100:,.2f}" in notice["body"]
        perf = (await d.get("/performance")).json()
        assert perf["driver_cancellations"] == 0  # not the driver's cancellation
        assert driver_id
