"""Trip progress and proof of delivery (M5.4): API-079/080, FR-DRV-10…14, FR-CUS-20,
DOC-15 §8/§10/§15. Real photo uploads (scanned) and the real delivery code."""

import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from telalaki.core.config import Settings
from telalaki.modules.media.api import build_media_static
from tests.integration.auth_helpers import AuthEnv, make_auth_env
from tests.integration.test_dispatch import _book, _driver, _offer, _tick
from tests.integration.test_driver_onboarding import Driver
from tests.integration.test_quotes import MERKATO, SARIS
from tests.integration.test_trips import _booking, _key, _quote

pytestmark = pytest.mark.integration
AT_PICKUP = {"lat": MERKATO["lat"] + 0.001, "lng": MERKATO["lng"], "accuracy_m": 8}
AT_DROPOFF = {"lat": SARIS["lat"], "lng": SARIS["lng"] + 0.001, "accuracy_m": 8}
FAR = {"lat": MERKATO["lat"] + 0.02, "lng": MERKATO["lng"], "accuracy_m": 8}  # ~2.2 km


@pytest.fixture
async def env() -> AsyncIterator[AuthEnv]:
    async for e in make_auth_env():
        static = build_media_static(Settings())  # type: ignore[call-arg]
        assert static.storage is not None
        await static.storage.ensure_bucket()
        e.app.state.media_static = static
        yield e


async def _assigned(env: AuthEnv, c: httpx.AsyncClient) -> tuple[Driver, str, dict[str, str], str]:
    d, driver_id = await _driver(env, c, 1.0)
    customer, trip_id = await _book(env, c)
    await _tick(env)
    offer = await _offer(d)
    assert offer is not None
    r = await c.post(f"/v1/driver/offers/{offer['id']}/accept", headers=d.auth | _key())
    assert r.status_code == 200, r.text
    return d, driver_id, customer, trip_id


async def _event(
    d: Driver,
    trip_id: str,
    kind: str,
    location: dict[str, Any],
    event_id: str | None = None,
    **payload: Any,
) -> httpx.Response:
    return await d.send(
        "POST",
        f"/trips/{trip_id}/events",
        {
            "event_id": event_id or str(uuid.uuid4()),
            "type": kind,
            "location": location,
            "payload": payload,
        },
    )


async def _to_dropoff(d: Driver, trip_id: str) -> None:
    for kind, where, extra in (
        ("ARRIVED_AT_PICKUP", AT_PICKUP, {}),
        ("START_LOADING", AT_PICKUP, {}),
        ("PICKED_UP", AT_PICKUP, {"photo_file_ids": [await d.upload("PICKUP_PHOTO")]}),
        ("ARRIVED_AT_DROPOFF", AT_DROPOFF, {}),
    ):
        r = await _event(d, trip_id, kind, where, **extra)
        assert r.status_code == 200, r.text


async def test_pickup_to_delivery_with_proof(env: AuthEnv) -> None:
    async with env.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env, c)
        code = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()["delivery_code"]

        r = await _event(d, trip_id, "ARRIVED_AT_PICKUP", FAR)
        assert r.status_code == 422
        assert r.json()["code"] == "GEOFENCE_VIOLATION"
        assert r.json()["limit_m"] == 300
        event_id = str(uuid.uuid4())
        r = await _event(d, trip_id, "ARRIVED_AT_PICKUP", AT_PICKUP, event_id)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "ARRIVED_AT_PICKUP"
        assert r.json()["allowed_events"] == [
            "START_LOADING", "DRIVER_CANCEL", "CUSTOMER_NO_SHOW",
        ]  # fmt: skip
        again = await _event(d, trip_id, "ARRIVED_AT_PICKUP", AT_PICKUP, event_id)
        assert again.status_code == 200  # offline replay: applied once
        assert again.json()["status"] == "ARRIVED_AT_PICKUP"

        r = await _event(d, trip_id, "DELIVERED", AT_PICKUP, delivery_code=code)
        assert r.status_code == 409
        assert r.json()["code"] == "INVALID_STATE_TRANSITION"
        assert (await _event(d, trip_id, "START_LOADING", AT_PICKUP)).status_code == 200
        r = await _event(d, trip_id, "PICKED_UP", AT_PICKUP)
        assert r.status_code == 422
        assert r.json()["code"] == "PHOTO_REQUIRED"
        photos = [await d.upload("PICKUP_PHOTO"), await d.upload("PICKUP_PHOTO")]
        r = await _event(d, trip_id, "PICKED_UP", AT_PICKUP, photo_file_ids=photos)
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "IN_TRANSIT"
        r = await _event(d, trip_id, "DRIVER_CANCEL", AT_PICKUP, reason_code="OTHER")
        assert r.status_code == 409  # after pickup only "cannot deliver" (FR-DRV-12)

        assert (await _event(d, trip_id, "ARRIVED_AT_DROPOFF", AT_DROPOFF)).status_code == 200
        wrong = f"{(int(code) + 1) % 10_000:04d}"
        r = await _event(d, trip_id, "DELIVERED", AT_DROPOFF, delivery_code=wrong)
        assert r.status_code == 422
        assert r.json()["code"] == "DELIVERY_CODE_INVALID"
        assert r.json()["attempts_left"] == 4
        r = await _event(
            d, trip_id, "DELIVERED", AT_DROPOFF, delivery_code=code, receiver_name="Mulu"
        )
        assert r.status_code == 422
        assert r.json()["code"] == "PHOTO_REQUIRED"
        r = await _event(
            d,
            trip_id,
            "DELIVERED",
            AT_DROPOFF,
            delivery_code=code,
            receiver_name="Mulu Alemu",
            photo_file_ids=[await d.upload("DELIVERY_PHOTO")],
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "DELIVERED"
        assert r.json()["allowed_events"] == []

        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert trip["status"] == "DELIVERED"
        assert trip["payment"]["status"] == "PENDING"
        assert trip["delivery_code"] is None
        proof = trip["proof_of_delivery"]
        assert proof["method"] == "DELIVERY_CODE"
        assert proof["receiver_name"] == "Mulu Alemu"
        assert proof["has_signature"] is False
        assert proof["distance_to_dropoff_m"] < 300
        assert [p["stage"] for p in trip["photos"]] == ["BOOKING", "PICKUP", "PICKUP", "DELIVERY"]
        async with httpx.AsyncClient() as storage:
            assert (await storage.get(trip["photos"][2]["url"])).status_code == 200
        assert [t["status"] for t in trip["status_timeline"]] == [
            "SEARCHING", "DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT",
            "ARRIVED_AT_DROPOFF", "DELIVERED",
        ]  # fmt: skip

        # The driver is free again; the customer must pay before booking again.
        assert (await d.get("/trips/active")).status_code == 204
        r = await d.get(f"/trips/{trip_id}")
        assert r.status_code == 200
        quote_id = await _quote(c, customer)
        r = await c.post("/v1/trips", headers=customer | _key(), json=_booking(quote_id))
        assert r.status_code == 409
        assert r.json()["code"] == "UNPAID_TRIP_EXISTS"

    end = await env.db.fetchrow(
        "SELECT end_reason, ended_at FROM driver_assignments WHERE trip_id = $1", uuid.UUID(trip_id)
    )
    assert end["end_reason"] == "COMPLETED"
    history = await env.db.fetchval(
        "SELECT count(*) FROM trip_status_history"
        " WHERE trip_id = $1 AND to_status = 'ARRIVED_AT_PICKUP'",
        uuid.UUID(trip_id),
    )
    assert history == 1
    assert (
        await env.db.fetchval(
            "SELECT current_trip_id FROM drivers WHERE user_id = $1", uuid.UUID(driver_id)
        )
        is None
    )


async def test_delivery_code_attempts_run_out(env: AuthEnv) -> None:
    async with env.client() as c:
        d, _, customer, trip_id = await _assigned(env, c)
        code = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()["delivery_code"]
        await _to_dropoff(d, trip_id)
        wrong = f"{(int(code) + 1) % 10_000:04d}"
        left = []
        for _ in range(5):
            r = await _event(d, trip_id, "DELIVERED", AT_DROPOFF, delivery_code=wrong)
            left.append(r.json()["attempts_left"])
        assert left == [4, 3, 2, 1, 0]
        photo = await d.upload("DELIVERY_PHOTO")
        r = await _event(
            d, trip_id, "DELIVERED", AT_DROPOFF, delivery_code=code, receiver_name="Mulu",
            photo_file_ids=[photo],
        )  # fmt: skip
        assert r.status_code == 422  # support confirms the delivery now (POD override)
        assert r.json()["attempts_left"] == 0


async def test_driver_cancels_before_pickup_and_trip_is_offered_again(env: AuthEnv) -> None:
    async with env.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env, c)
        other, other_id = await _driver(env, c, 1.5)
        r = await _event(d, trip_id, "DRIVER_CANCEL", FAR, reason_code="NOT_A_REASON")
        assert r.status_code == 422
        r = await _event(d, trip_id, "DRIVER_CANCEL", FAR, reason_code="VEHICLE_BREAKDOWN")
        assert r.status_code == 204, r.text
        assert (await d.get(f"/trips/{trip_id}")).status_code == 404

        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert trip["status"] == "SEARCHING"
        assert trip["driver"] is None
        assert trip["allowed_actions"] == ["CANCEL"]

        await _tick(env)
        assert await _offer(d) is None  # the cancelling driver is not asked again
        offer = await _offer(other)
        assert offer is not None
        assert offer["trip_id"] == trip_id
    row = await env.db.fetchrow(
        "SELECT end_reason FROM driver_assignments WHERE trip_id = $1 AND driver_id = $2",
        uuid.UUID(trip_id),
        uuid.UUID(driver_id),
    )
    assert row["end_reason"] == "DRIVER_CANCELLED"
    assert other_id != driver_id


async def test_cannot_deliver_then_retry_with_flagged_arrival(env: AuthEnv) -> None:
    async with env.client() as c:
        d, _, customer, trip_id = await _assigned(env, c)
        await _to_dropoff(d, trip_id)
        r = await _event(d, trip_id, "CANNOT_DELIVER", AT_DROPOFF, reason_code="RECEIVER_ABSENT")
        assert r.status_code == 422  # a photo is required
        r = await _event(
            d, trip_id, "CANNOT_DELIVER", AT_DROPOFF, reason_code="RECEIVER_ABSENT",
            photo_file_ids=[await d.upload("DELIVERY_PHOTO")], note="Gate closed, no answer",
        )  # fmt: skip
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "DELIVERY_FAILED"
        assert r.json()["allowed_events"] == ["ARRIVED_AT_DROPOFF"]

        # Retry agreed: arriving 2 km away is refused with a good fix, allowed with a poor
        # fix and a reason (flagged).
        away = {"lat": SARIS["lat"] + 0.02, "lng": SARIS["lng"], "accuracy_m": 15}
        r = await _event(
            d, trip_id, "ARRIVED_AT_DROPOFF", away, geofence_override_reason="GPS jumps"
        )
        assert r.status_code == 422
        poor = away | {"accuracy_m": 400}
        r = await _event(
            d,
            trip_id,
            "ARRIVED_AT_DROPOFF",
            poor,
            geofence_override_reason="GPS is wrong in this compound",
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "ARRIVED_AT_DROPOFF"
        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert "INCIDENT" not in {p["stage"] for p in trip["photos"]}
    flagged = await env.db.fetchrow(
        "SELECT reason_code, note FROM trip_status_history WHERE trip_id = $1"
        " ORDER BY created_at DESC LIMIT 1",
        uuid.UUID(trip_id),
    )
    assert flagged["reason_code"] == "GEOFENCE_OVERRIDE"
    assert flagged["note"] == "GPS is wrong in this compound"
