"""Admin operations (M6.7): trips (API-250/251/254), live drivers (API-212), customers
(API-220…223), dashboard and alerts (API-210/211) and the audit viewer (API-320)."""

import datetime as dt
import uuid
from collections.abc import AsyncIterator, Callable

import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import db
from telalaki.core.config import get_settings
from telalaki.modules.notifications.api import Delivery, process_outbox
from tests.integration.test_dispatch import _book
from tests.integration.test_driver_review import Env, _staff
from tests.integration.test_driver_review import env as env
from tests.integration.test_quotes import _cargo, _furniture_body
from tests.integration.test_support import other_city as other_city
from tests.integration.test_trip_progress import AT_PICKUP, _assigned, _event
from tests.integration.test_trips import _key

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory() -> AsyncIterator[Callable[[], AsyncSession]]:
    engine = db.create_engine(get_settings().database_url.get_secret_value())
    try:
        yield db.create_session_factory(engine)
    finally:
        await engine.dispose()


async def _notified(env: Env, user_id: str, event_code: str) -> int:
    return int(
        await env.auth.db.fetchval(
            "SELECT count(*) FROM notifications WHERE user_id = $1 AND event_code = $2",
            uuid.UUID(user_id),
            event_code,
        )
    )


async def test_trip_desk_and_admin_cancellation_with_fee(
    env: Env, other_city: uuid.UUID, factory: Callable[[], AsyncSession]
) -> None:
    async with env.auth.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env.auth, c)
        reference = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()["reference"]
        dispatcher = await _staff(env, c, "DISPATCHER")

        page = (await dispatcher.get("/trips", status="ACTIVE", reference=reference)).json()
        assert page["total"] == 1
        row = page["items"][0]
        assert (row["id"], row["status"], row["driver"]["id"]) == (
            trip_id,
            "DRIVER_ASSIGNED",
            driver_id,
        )
        assert (await dispatcher.get("/trips", status="COMPLETED", reference=reference)).json()[
            "total"
        ] == 0

        detail = (await dispatcher.get(f"/trips/{trip_id}")).json()
        assert detail["trip"]["delivery_code"] is None  # staff override POD instead
        assert [t["to_status"] for t in detail["timeline"]] == ["SEARCHING", "DRIVER_ASSIGNED"]
        assert detail["timeline"][-1]["actor_type"] == "DRIVER"
        assert [o["status"] for o in detail["offers"]] == ["ACCEPTED"]
        assert detail["customer"]["phone"].startswith("+2519")
        customer_id = detail["customer"]["id"]

        away = await _staff(env, c, "DISPATCHER", other_city)
        assert (await away.get(f"/trips/{trip_id}")).status_code == 404
        assert (await away.get("/trips", reference=reference)).json()["total"] == 0
        analyst = await _staff(env, c, "ANALYST")  # trips.view, not trips.cancel
        assert (await analyst.get(f"/trips/{trip_id}")).status_code == 200
        assert (await analyst.get(f"/trips/{trip_id}/cancellation")).status_code == 403

        # Live map: the driver is on this trip.
        live = (await dispatcher.get("/live/drivers")).json()["items"]
        me = next(i for i in live if i["driver_id"] == driver_id)
        assert (me["state"], me["current_trip_id"]) == ("ON_TRIP", trip_id)
        assert me["plate"]
        assert me["lat"] is not None

        # After arrival the fee may be up to C3; more is refused.
        assert (await _event(d, trip_id, "ARRIVED_AT_PICKUP", AT_PICKUP)).status_code == 200
        options = (await dispatcher.get(f"/trips/{trip_id}/cancellation")).json()
        assert options["allowed"] is True
        ceiling = options["max_fee"]["amount"]
        assert ceiling > 0
        body = {
            "on_behalf_of": "CUSTOMER",
            "reason_code": "CUSTOMER_REQUEST",
            "note": "Customer called support to cancel",
            "fee": {"amount": ceiling + 1},
        }
        r = await dispatcher.post_i(f"/trips/{trip_id}/cancel", body)
        assert r.status_code == 422
        assert r.json()["max_fee"]["amount"] == ceiling
        r = await dispatcher.post_i(f"/trips/{trip_id}/cancel", body | {"note": "x"})
        assert r.status_code == 422  # a reason note is required

        fee = ceiling // 2
        r = await dispatcher.post_i(f"/trips/{trip_id}/cancel", body | {"fee": {"amount": fee}})
        assert r.status_code == 200, r.text
        out = r.json()
        assert out["trip"]["status"] == "CANCELLED"
        assert (out["cancelled_by"], out["cancel_reason_code"]) == ("ADMIN", "CUSTOMER_REQUEST")
        assert out["money"]["cancellation_fee"]["amount"] == fee
        posting = next(p for p in out["postings"] if p["tx_type"] == "CANCELLATION_FEE")
        assert sum(line["amount"] for line in posting["lines"]) == 0
        assert max(line["amount"] for line in posting["lines"]) == fee
        assert out["timeline"][-1]["actor_type"] == "ADMIN"
        assert (await dispatcher.post_i(f"/trips/{trip_id}/cancel", body)).status_code == 409

    assert (
        await env.auth.db.fetchval(
            "SELECT current_trip_id FROM drivers WHERE user_id = $1", uuid.UUID(driver_id)
        )
        is None
    )
    audit = await env.auth.db.fetchrow(
        "SELECT reason, after_state->>'fee_santim' AS fee FROM audit_logs"
        " WHERE action = 'trip.cancel' AND entity_id = $1",
        trip_id,
    )
    assert audit is not None
    assert (audit["reason"], int(audit["fee"])) == ("Customer called support to cancel", fee)
    await process_outbox(factory, dt.datetime.now(dt.UTC), Delivery())
    assert await _notified(env, customer_id, "trip.cancelled_by_admin") >= 1
    assert await _notified(env, driver_id, "trip.cancelled_by_admin") >= 1


async def test_free_admin_cancellation_while_searching(env: Env) -> None:
    async with env.auth.client() as c:
        _, trip_id = await _book(env.auth, c)
        manager = await _staff(env, c, "OPERATIONS_MANAGER")
        options = (await manager.get(f"/trips/{trip_id}/cancellation")).json()
        assert (options["allowed"], options["max_fee"]["amount"]) == (True, 0)
        body = {
            "on_behalf_of": "PLATFORM",
            "reason_code": "DUPLICATE_BOOKING",
            "note": "Booked twice by mistake",
            "fee": {"amount": 1},
        }
        assert (await manager.post_i(f"/trips/{trip_id}/cancel", body)).status_code == 422
        r = await manager.post_i(f"/trips/{trip_id}/cancel", body | {"fee": {"amount": 0}})
        assert r.status_code == 200, r.text
        assert r.json()["postings"] == []


async def test_customer_suspension_blocks_booking(
    env: Env, other_city: uuid.UUID, factory: Callable[[], AsyncSession]
) -> None:
    async with env.auth.client() as c:
        _, _, customer, trip_id = await _assigned(env.auth, c)
        manager = await _staff(env, c, "OPERATIONS_MANAGER")
        trip = (await manager.get(f"/trips/{trip_id}")).json()
        customer_id, phone = trip["customer"]["id"], trip["customer"]["phone"]

        agent = await _staff(env, c, "SUPPORT_AGENT")
        found = (await agent.get("/customers", q=phone)).json()
        assert found["total"] == 1
        assert found["items"][0]["user_id"] == customer_id
        detail = (await agent.get(f"/customers/{customer_id}")).json()
        assert detail["trips"]["total"] == 1
        assert detail["trips"]["items"][0]["id"] == trip_id
        assert detail["balance_owed"]["amount"] == 0
        away = await _staff(env, c, "SUPPORT_AGENT", other_city)
        assert (await away.get(f"/customers/{customer_id}")).status_code == 404
        assert (await away.get("/customers", q=phone)).json()["total"] == 0
        analyst = await _staff(env, c, "ANALYST")
        assert (await analyst.get("/customers")).status_code == 403

        reason = {"reason": "Repeated abusive calls to drivers"}
        assert (await agent.post(f"/customers/{customer_id}/suspend", reason)).status_code == 403
        r = await manager.post(f"/customers/{customer_id}/suspend", reason)
        assert r.status_code == 204, r.text
        assert (await manager.post(f"/customers/{customer_id}/suspend", reason)).status_code == 409
        suspended = (await agent.get("/customers", status="SUSPENDED", q=phone)).json()
        assert suspended["items"][0]["suspended_reason"] == reason["reason"]

        cargo = await _cargo(c, customer)
        r = await c.post("/v1/quotes", headers=customer, json=_furniture_body(cargo))
        assert r.status_code == 403
        assert r.json()["code"] == "CUSTOMER_SUSPENDED"
        # The booked trip continues and stays visible.
        assert (await c.get(f"/v1/trips/{trip_id}", headers=customer)).status_code == 200

        r = await manager.post(f"/customers/{customer_id}/reactivate", reason)
        assert r.status_code == 204
        r = await c.post("/v1/quotes", headers=customer, json=_furniture_body(cargo))
        assert r.status_code == 200, r.text

        # The audit viewer (API-320) shows both changes; it needs an all-city grant.
        boss = await _staff(env, c, "SUPER_ADMIN")
        logs = (await boss.get("/audit-logs", action="customer.", entity_id=customer_id)).json()
        assert [i["action"] for i in logs["items"]] == [
            "customer.reactivated",
            "customer.suspended",
        ]
        assert logs["items"][1]["reason"] == reason["reason"]
        first = (await boss.get("/audit-logs", entity_id=customer_id, limit=1)).json()
        assert first["next_before_id"] == first["items"][0]["id"]
        older = await boss.get(
            "/audit-logs", entity_id=customer_id, before_id=first["next_before_id"]
        )
        assert [i["action"] for i in older.json()["items"]] == ["customer.suspended"]
        assert (await manager.get("/audit-logs")).status_code == 403

    await process_outbox(factory, dt.datetime.now(dt.UTC), Delivery())
    assert await _notified(env, customer_id, "account.suspended") >= 1
    assert await _notified(env, customer_id, "account.reactivated") >= 1


async def test_dashboard_and_alerts(env: Env, other_city: uuid.UUID) -> None:
    async with env.auth.client() as c:
        d, driver_id, _, trip_id = await _assigned(env.auth, c)
        analyst = await _staff(env, c, "ANALYST")
        r = await analyst.get("/dashboard/summary")
        assert r.status_code == 200, r.text
        summary = r.json()
        assert summary["period"]["name"] == "today"
        assert summary["trips"]["active_by_status"]["DRIVER_ASSIGNED"] >= 1
        assert summary["trips"]["active"] >= 1
        assert summary["online_drivers"] >= 1
        assert summary["customers"]["total"] >= 1
        assert summary["drivers"]["by_status"]["ACTIVE"] >= 1
        assert summary["trips"]["match_rate"] is not None
        for period in ("7d", "30d", "12m"):
            assert (await analyst.get("/dashboard/summary", period=period)).status_code == 200
        today = dt.datetime.now(dt.UTC).date()
        r = await analyst.get(
            "/dashboard/summary", period="custom", **{"from": str(today), "to": str(today)}
        )
        assert r.status_code == 200
        r = await analyst.get(
            "/dashboard/summary",
            period="custom",
            **{"from": str(today), "to": str(today - dt.timedelta(days=1))},
        )
        assert r.status_code == 422

        # No status change for an hour (limit 45 min) and no GPS for 10 min (limit 5).
        await env.auth.db.execute(
            "UPDATE trip_status_history SET created_at = created_at - interval '60 minutes'"
            " WHERE trip_id = $1",
            uuid.UUID(trip_id),
        )
        await env.auth.db.execute(
            "UPDATE driver_locations SET recorded_at = now() - interval '10 minutes'"
            " WHERE driver_id = $1",
            uuid.UUID(driver_id),
        )
        sos = {"location": {"lat": 9.0112, "lng": 38.7613, "accuracy_m": 12}, "note": "Help"}
        assert (
            await c.post("/v1/driver/sos", headers=d.auth | _key(), json=sos)
        ).status_code == 201

        alerts = (await analyst.get("/dashboard/alerts")).json()
        mine = [a for a in alerts["items"] if a["trip_id"] == trip_id]
        assert {a["kind"] for a in mine} == {"SOS", "STUCK_TRIP", "GPS_LOST"}
        assert mine[0]["kind"] == "SOS"  # most urgent first
        assert alerts["counts"]["SOS"] >= 1
        away = await _staff(env, c, "DISPATCHER", other_city)
        elsewhere = (await away.get("/dashboard/alerts")).json()
        assert all(a["trip_id"] != trip_id for a in elsewhere["items"])
        assert (await away.get("/dashboard/summary")).json()["trips"]["active"] == 0
