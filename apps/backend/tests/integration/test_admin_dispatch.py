"""Manual assignment and proof-of-delivery override (M6.10): API-253, API-255."""

import datetime as dt
import os
import uuid
from collections.abc import AsyncIterator, Callable

import asyncpg
import pytest
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import db
from telalaki.core.config import get_settings
from telalaki.modules.notifications.api import Delivery, process_outbox
from tests.integration.test_dispatch import _book, _driver
from tests.integration.test_driver_review import Env, _staff
from tests.integration.test_driver_review import env as env
from tests.integration.test_trip_progress import _assigned, _to_dropoff

pytestmark = pytest.mark.integration


@pytest.fixture
async def factory() -> AsyncIterator[Callable[[], AsyncSession]]:
    engine = db.create_engine(get_settings().database_url.get_secret_value())
    try:
        yield db.create_session_factory(engine)
    finally:
        await engine.dispose()


def _assign(driver_id: str, *overrides: str) -> dict[str, object]:
    return {
        "driver_id": driver_id, "reason": "Customer called; nearest driver phoned and agreed",
        "override_fit": list(overrides),
    }  # fmt: skip


async def _migrator() -> asyncpg.Connection:
    dsn = os.environ["MIGRATOR_DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://")
    return await asyncpg.connect(dsn)


async def test_manual_assign_fit_overrides_and_reassign(
    env: Env, factory: Callable[[], AsyncSession]
) -> None:
    a = env.auth
    async with a.client() as c:
        first, first_id = await _driver(a, c, 1.0)
        _small, small_id = await _driver(a, c, None, capacity_kg=1)
        _moto, moto_id = await _driver(
            a, c, None, category_code="MOTORCYCLE", capacity_kg=10, cargo_length_cm=40,
            cargo_width_cm=30, cargo_height_cm=30,
        )  # fmt: skip
        _, trip_id = await _book(a, c)
        dispatcher = await _staff(env, c, "DISPATCHER")
        path = f"/trips/{trip_id}/assign"

        assert (await dispatcher.post(path, _assign(first_id))).status_code == 400  # no key
        agent = await _staff(env, c, "SUPPORT_AGENT")
        assert (await agent.post_i(path, _assign(first_id))).status_code == 403
        r = await dispatcher.post_i(path, _assign(moto_id))
        assert (r.status_code, r.json()["code"]) == (422, "VEHICLE_CATEGORY_MISMATCH")
        r = await dispatcher.post_i(path, _assign(small_id))
        assert (r.status_code, r.json()["code"]) == (422, "FIT_OVERRIDE_REQUIRED")
        assert "WEIGHT_EXCEEDED" in r.json()["fit_reasons"]
        bad = _assign(small_id, "CATEGORY_NOT_ALLOWED")
        assert (await dispatcher.post_i(path, bad)).status_code == 422  # F1 cannot be named

        # Assign a searching trip; the same key replays, another body with it is refused.
        key = str(uuid.uuid4())
        r = await dispatcher.post_i(path, _assign(first_id), key)
        assert r.status_code == 200, r.text
        assert (r.json()["trip"]["status"], r.json()["driver"]["id"]) == (
            "DRIVER_ASSIGNED",
            first_id,
        )
        again = await dispatcher.post_i(path, _assign(first_id), key)
        assert again.json() == r.json()
        assert (await dispatcher.post_i(path, _assign(small_id), key)).status_code == 409
        r = await dispatcher.post_i(path, _assign(first_id))
        assert (r.status_code, r.json()["code"]) == (409, "ALREADY_ASSIGNED")
        assert (await first.get("/trips/active")).status_code == 200

        # Reassign to a vehicle that fails F2-F7: only with each failing rule named.
        reasons = (await dispatcher.post_i(path, _assign(small_id))).json()["fit_reasons"]
        r = await dispatcher.post_i(path, _assign(small_id, *reasons))
        assert r.status_code == 200, r.text
        assert r.json()["driver"]["id"] == small_id
        assert r.json()["fit_override_by"] is not None
        assert r.json()["fit_override_reason"].startswith(reasons[0])
        assert (await first.get("/trips/active")).status_code in (204, 404)
        rows = await a.db.fetch(
            "SELECT driver_id, source, end_reason FROM driver_assignments WHERE trip_id = $1"
            " ORDER BY assigned_at",
            uuid.UUID(trip_id),
        )
        assert [(str(x["driver_id"]), x["source"], x["end_reason"]) for x in rows] == [
            (first_id, "ADMIN_MANUAL", "REASSIGNED"),
            (small_id, "ADMIN_MANUAL", None),
        ]
        assert (
            await a.db.fetchval(
                "SELECT current_trip_id FROM drivers WHERE user_id = $1", uuid.UUID(first_id)
            )
            is None
        )
        audit = await a.db.fetch(
            "SELECT action, after_state->'fit_overridden' AS o FROM audit_logs"
            " WHERE entity_type = 'trip' AND entity_id = $1 ORDER BY id",
            trip_id,
        )
        assert [x["action"] for x in audit] == ["trip.assign", "trip.reassign"]

        # F1 (goods the category may not carry) is never overridable.
        cargo = [
            r["cargo_category_id"]
            for r in await a.db.fetch(
                "SELECT DISTINCT cargo_category_id FROM trip_items WHERE trip_id = $1",
                uuid.UUID(trip_id),
            )
        ]
        category = await a.db.fetchval("SELECT id FROM vehicle_categories WHERE code = 'PICKUP'")
        mig = await _migrator()
        try:
            await mig.execute(
                "UPDATE vehicle_category_cargo_rules SET is_allowed = false"
                " WHERE vehicle_category_id = $1 AND cargo_category_id = ANY($2)",
                category,
                cargo,
            )
            r = await dispatcher.post_i(path, _assign(first_id, *reasons))
            assert (r.status_code, r.json()["code"]) == (422, "GOODS_NOT_ALLOWED")
        finally:
            await mig.execute(
                "UPDATE vehicle_category_cargo_rules SET is_allowed = true"
                " WHERE vehicle_category_id = $1 AND cargo_category_id = ANY($2)",
                category,
                cargo,
            )
            await mig.close()

        # A driver who cannot take trips is refused.
        await a.db.execute(
            "UPDATE drivers SET status = 'SUSPENDED' WHERE user_id = $1", uuid.UUID(first_id)
        )
        r = await dispatcher.post_i(path, _assign(first_id))
        assert (r.status_code, r.json()["code"]) == (422, "DRIVER_NOT_ELIGIBLE")
        assert "DRIVER_NOT_ACTIVE" in r.json()["reasons"]

    await process_outbox(factory, dt.datetime.now(dt.UTC), Delivery())
    told = await a.db.fetchval(
        "SELECT count(*) FROM notifications WHERE user_id = $1"
        " AND event_code = 'trip.reassigned_by_admin'",
        uuid.UUID(first_id),
    )
    assert told >= 1


async def test_pod_override(env: Env) -> None:
    a = env.auth
    async with a.client() as c:
        d, driver_id, customer, trip_id = await _assigned(a, c)
        dispatcher = await _staff(env, c, "DISPATCHER")
        path = f"/trips/{trip_id}/pod-override"
        body = {
            "receiver_name": "Mulu Alemu",
            "reason": "Receiver lost the SMS; customer confirmed delivery by phone at 14:05",
        }
        r = await dispatcher.post_i(path, body)
        assert (r.status_code, r.json()["code"]) == (409, "INVALID_STATE_TRANSITION")  # not there
        await _to_dropoff(d, trip_id)
        assert (await dispatcher.post_i(path, body | {"reason": "too short"})).status_code == 422
        key = str(uuid.uuid4())
        r = await dispatcher.post_i(path, body, key)
        assert r.status_code == 200, r.text
        assert r.json()["trip"]["status"] == "DELIVERED"
        proof = next(p for p in r.json()["proofs"] if p["proof_type"] == "DELIVERY")
        assert (proof["method"], proof["receiver_name"]) == ("ADMIN_OVERRIDE", "Mulu Alemu")
        assert (await dispatcher.post_i(path, body, key)).json() == r.json()
        assert (await dispatcher.post_i(path, body)).status_code == 409
        row = await a.db.fetchrow(
            "SELECT override_by, override_reason FROM trip_proofs WHERE trip_id = $1"
            " AND proof_type = 'DELIVERY'",
            uuid.UUID(trip_id),
        )
        assert row["override_by"] is not None
        assert row["override_reason"] == body["reason"]
        assert (
            await a.db.fetchval(
                "SELECT current_trip_id FROM drivers WHERE user_id = $1", uuid.UUID(driver_id)
            )
            is None
        )
        status = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()["status"]
        assert status == "DELIVERED"
