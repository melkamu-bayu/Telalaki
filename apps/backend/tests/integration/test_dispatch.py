"""Dispatch (M5.2-5.3): availability, location presence, matching rounds, sequential offers,
accept/decline, timeouts and no-driver-found (TC-MCH-001…004, TC-GPS-002/005, TC-FIT-009).

Drivers register through the real API. Their approval (covered end to end with real staff
in ``test_driver_review``) is set here directly in the database to keep these tests focused
on matching. The dispatcher tick is called directly with an explicit time instead of waiting
for the worker's schedule.
"""

import datetime as dt
import uuid
from collections.abc import AsyncIterator
from typing import Any

import httpx
import pytest

from telalaki.core.config import Settings
from telalaki.modules.dispatch.api import tick
from telalaki.modules.media.api import build_media_static
from tests.integration.auth_helpers import AuthEnv, make_auth_env
from tests.integration.test_driver_onboarding import Driver, _new_driver, _pickup
from tests.integration.test_quotes import MERKATO, _customer
from tests.integration.test_trips import _booking, _key, _quote

pytestmark = pytest.mark.integration
KM_LAT = 0.009  # about 1 km of latitude


@pytest.fixture
async def env() -> AsyncIterator[AuthEnv]:
    async for e in make_auth_env():
        e.app.state.media_static = build_media_static(Settings())  # type: ignore[call-arg]
        yield e


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


async def _driver(
    env: AuthEnv, c: httpx.AsyncClient, km_north: float | None, **vehicle: Any
) -> tuple[Driver, str]:
    """An approved driver with a PICKUP (or other) vehicle, online at ``km_north`` of Merkato
    (``None``: never sends a location)."""
    d = await _new_driver(env, c)
    r = await d.send("POST", "/vehicles", _pickup(**vehicle))
    assert r.status_code == 201, r.text
    vehicle_id = uuid.UUID(r.json()["id"])
    driver_id = await env.db.fetchval("SELECT driver_id FROM vehicles WHERE id = $1", vehicle_id)
    r = await d.send("POST", "/availability", {"online": True})
    assert r.status_code == 403
    assert {e["code"] for e in r.json()["errors"]} == {"DRIVER_NOT_ACTIVE", "NO_ACTIVE_VEHICLE"}
    await env.db.execute("UPDATE vehicles SET status = 'APPROVED' WHERE id = $1", vehicle_id)
    await env.db.execute(
        "UPDATE drivers SET status = 'ACTIVE', active_vehicle_id = $2 WHERE user_id = $1",
        driver_id,
        vehicle_id,
    )
    r = await d.send("POST", "/availability", {"online": True})
    assert r.status_code == 200, r.text
    if km_north is not None:
        await _locate(d, MERKATO["lat"] + km_north * KM_LAT, MERKATO["lng"])
    return d, str(driver_id)


async def _locate(d: Driver, lat: float, lng: float, accuracy: float = 10) -> int:
    r = await d.send(
        "POST",
        "/locations",
        {
            "points": [
                {"lat": lat, "lng": lng, "accuracy_m": accuracy, "recorded_at": _now().isoformat()}
            ]
        },
    )
    assert r.status_code == 202, r.text
    return int(r.json()["accepted"])


async def _book(env: AuthEnv, c: httpx.AsyncClient) -> tuple[dict[str, str], str]:
    customer = await _customer(env, c)
    quote_id = await _quote(c, customer)
    r = await c.post("/v1/trips", headers=customer | _key(), json=_booking(quote_id))
    assert r.status_code == 201, r.text
    return customer, r.json()["id"]


async def _tick(env: AuthEnv, at: dt.datetime | None = None) -> dict[uuid.UUID, str]:
    return (await tick(env.app.state.session_factory, at or _now())).outcomes


async def _offer(d: Driver) -> dict[str, Any] | None:
    r = await d.get("/offers/current")
    if r.status_code == 204:
        return None
    assert r.status_code == 200, r.text
    return dict(r.json())


async def test_best_driver_first_decline_then_accept(env: AuthEnv) -> None:
    async with env.client() as c:
        far, far_id = await _driver(env, c, 2.5)
        near, near_id = await _driver(env, c, 1.0)
        customer, trip_id = await _book(env, c)

        assert (await _tick(env))[uuid.UUID(trip_id)] == "OFFERED"
        offer = await _offer(near)
        assert offer is not None  # nearer, so the higher score (TC-MCH-004)
        assert await _offer(far) is None  # sequential, exclusive offers
        assert offer["trip_id"] == trip_id
        assert offer["pickup_area"] == "Merkato"
        assert "landmark" not in str(offer)  # exact details only after accepting
        assert 900 <= offer["pickup_distance_m"] <= 1100
        assert offer["items"]["pieces"] == 2
        assert offer["items"]["heaviest_piece_g"] == 70_000
        assert offer["items"]["handling"] == ["KEEP_UPRIGHT", "TWO_PERSON_LIFT"]
        assert offer["payment_method"] == "CASH"
        assert 0 < offer["driver_earning"]["amount"] < offer["fare"]["amount"]
        assert (await _tick(env))[uuid.UUID(trip_id)] == "WAITING_FOR_DRIVER"

        r = await near.send("POST", f"/offers/{offer['id']}/decline", {"reason": "TOO_FAR"})
        assert r.status_code == 204
        assert (await _tick(env))[uuid.UUID(trip_id)] == "OFFERED"
        second = await _offer(far)
        assert second is not None
        assert await _offer(near) is None  # never offered the same trip twice

        r = await near.send("POST", f"/offers/{offer['id']}/accept")
        assert r.status_code == 400  # Idempotency-Key required
        r = await c.post(f"/v1/driver/offers/{offer['id']}/accept", headers=near.auth | _key())
        assert r.status_code == 409
        assert r.json()["code"] == "OFFER_NO_LONGER_AVAILABLE"

        key = _key()
        r = await c.post(f"/v1/driver/offers/{second['id']}/accept", headers=far.auth | key)
        assert r.status_code == 200, r.text
        accepted = r.json()
        assert accepted["status"] == "DRIVER_ASSIGNED"
        assert accepted["customer"]["phone"].startswith("+251")
        assert accepted["pickup"]["landmark_note"] == "near Anwar mosque"
        assert accepted["driver_earning"] == second["driver_earning"]
        again = await c.post(f"/v1/driver/offers/{second['id']}/accept", headers=far.auth | key)
        assert again.status_code == 200
        assert again.json() == accepted

        r = await far.get("/trips/active")
        assert r.status_code == 200
        assert r.json()["id"] == trip_id
        assert (await near.get("/trips/active")).status_code == 204

        r = await c.get(f"/v1/trips/{trip_id}", headers=customer)
        trip = r.json()
        assert trip["status"] == "DRIVER_ASSIGNED"
        assert trip["driver"]["id"] == far_id
        assert trip["driver"]["first_name"] == "Selam"
        assert trip["vehicle"]["plate"].startswith("AA 3-B")
        assert len(trip["delivery_code"]) == 4
        assert trip["delivery_code"].isdigit()
        assert trip["allowed_actions"] == ["CANCEL", "CALL_DRIVER"]
        assert [t["status"] for t in trip["status_timeline"]] == ["SEARCHING", "DRIVER_ASSIGNED"]

        # Busy now: no further offers for another trip.
        _, other_trip = await _book(env, c)
        assert (await _tick(env))[uuid.UUID(other_trip)] == "OFFERED"
        assert await _offer(far) is None
        assert (await _offer(near)) is not None
    rows = await env.db.fetch(
        "SELECT driver_id, status, round, rank_in_round FROM trip_offers WHERE trip_id = $1"
        " ORDER BY sent_at",
        uuid.UUID(trip_id),
    )
    assert [(str(r["driver_id"]), r["status"], r["round"], r["rank_in_round"]) for r in rows] == [
        (near_id, "DECLINED", 1, 1),
        (far_id, "ACCEPTED", 1, 2),
    ]
    assert await env.db.fetchval(
        "SELECT current_trip_id FROM drivers WHERE user_id = $1", uuid.UUID(far_id)
    ) == uuid.UUID(trip_id)


async def test_only_eligible_drivers_whose_own_vehicle_fits(env: AuthEnv) -> None:
    async with env.client() as c:
        # 130 kg of goods: a pickup registered for 100 kg does not get the offer although
        # its category (1,000 kg) would carry it (TC-FIT-009).
        small, _ = await _driver(env, c, 0.5, capacity_kg=100)
        stale, stale_id = await _driver(env, c, 0.6)
        offline, _ = await _driver(env, c, 0.7)
        assert (await offline.send("POST", "/availability", {"online": False})).status_code == 200
        expired, expired_id = await _driver(env, c, 0.8)
        await env.db.execute(
            "UPDATE drivers SET licence_expiry = CURRENT_DATE - 1 WHERE user_id = $1",
            uuid.UUID(expired_id),
        )
        blurry, _ = await _driver(env, c, None)
        assert await _locate(blurry, MERKATO["lat"], MERKATO["lng"], accuracy=500) == 0
        wide, _ = await _driver(env, c, 5.0)  # beyond 3 km: round 2 (TC-MCH-002)
        _, trip_id = await _book(env, c)

        # A position older than 60 s is not presence (TC-GPS-005).
        assert (await _tick(env, _now() + dt.timedelta(seconds=61)))[
            uuid.UUID(trip_id)
        ] == "SEARCHING"
        await env.db.execute(
            "UPDATE trips SET matching_round = 0 WHERE id = $1", uuid.UUID(trip_id)
        )
        await env.db.execute(
            "UPDATE driver_locations SET recorded_at = now() - interval '2 minutes'"
            " WHERE driver_id = $1",
            uuid.UUID(stale_id),
        )

        assert (await _tick(env))[uuid.UUID(trip_id)] == "OFFERED"
        for d in (small, stale, offline, expired, blurry):
            assert await _offer(d) is None
        offer = await _offer(wide)
        assert offer is not None
        assert 4_500 <= offer["pickup_distance_m"] <= 5_500
    row = await env.db.fetchrow(
        "SELECT round FROM trip_offers WHERE trip_id = $1", uuid.UUID(trip_id)
    )
    assert row["round"] == 2


async def test_timeouts_and_no_driver_found(env: AuthEnv) -> None:
    async with env.client() as c:
        d, driver_id = await _driver(env, c, 1.0)
        customer, trip_id = await _book(env, c)
        start = _now()
        assert (await _tick(env, start))[uuid.UUID(trip_id)] == "OFFERED"
        offer = await _offer(d)
        assert offer is not None

        # 20 s later the offer has expired; the driver is not asked again.
        later = start + dt.timedelta(seconds=21)
        assert (await _tick(env, later))[uuid.UUID(trip_id)] == "SEARCHING"
        r = await c.post(f"/v1/driver/offers/{offer['id']}/accept", headers=d.auth | _key())
        assert r.status_code == 409

        # After 5 minutes of searching the trip ends as NO_DRIVER_FOUND (TC-MCH-003).
        end = start + dt.timedelta(seconds=301)
        await env.db.execute(
            "UPDATE driver_locations SET recorded_at = $2 WHERE driver_id = $1",
            uuid.UUID(driver_id),
            end,
        )
        assert (await _tick(env, end))[uuid.UUID(trip_id)] == "NO_DRIVER_FOUND"
        r = await c.get(f"/v1/trips/{trip_id}", headers=customer)
        assert r.json()["status"] == "NO_DRIVER_FOUND"
        assert r.json()["allowed_actions"] == []

        # The customer may book again.
        quote_id = await _quote(c, customer)
        r = await c.post("/v1/trips", headers=customer | _key(), json=_booking(quote_id))
        assert r.status_code == 201
    status = await env.db.fetchval(
        "SELECT status FROM trip_offers WHERE id = $1", uuid.UUID(offer["id"])
    )
    assert status == "EXPIRED"


async def test_cancelled_trip_withdraws_the_offer(env: AuthEnv) -> None:
    async with env.client() as c:
        d, _ = await _driver(env, c, 1.0)
        customer, trip_id = await _book(env, c)
        await _tick(env)
        offer = await _offer(d)
        assert offer is not None
        r = await c.post(
            f"/v1/trips/{trip_id}/cancel",
            headers=customer | _key(),
            json={"reason_code": "FOUND_ANOTHER"},
        )
        assert r.status_code == 200
        assert await _offer(d) is None  # the trip is no longer searching

        r = await c.post(f"/v1/driver/offers/{offer['id']}/accept", headers=d.auth | _key())
        assert r.status_code == 409
        assert r.json()["code"] == "OFFER_NO_LONGER_AVAILABLE"
        result = await tick(env.app.state.session_factory, _now())
        assert result.withdrawn >= 0
    status = await env.db.fetchval(
        "SELECT status FROM trip_offers WHERE id = $1", uuid.UUID(offer["id"])
    )
    assert status == "CANCELLED"
    assert (
        await env.db.fetchval(
            "SELECT current_trip_id FROM drivers WHERE user_id = (SELECT driver_id FROM"
            " trip_offers WHERE id = $1)",
            uuid.UUID(offer["id"]),
        )
        is None
    )
