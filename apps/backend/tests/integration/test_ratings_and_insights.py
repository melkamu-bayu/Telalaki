"""Ratings (API-049/082, FR-CUS-23, FR-DRV-20, FR-SYS-11) and the driver's own views:
job history, earnings and performance (API-078/083/092)."""

import datetime as dt
import uuid

import httpx
import pytest

from tests.integration.auth_helpers import AuthEnv
from tests.integration.test_quotes import _customer
from tests.integration.test_trip_progress import AT_DROPOFF, FAR, _assigned, _event, _to_dropoff
from tests.integration.test_trip_progress import env as env
from tests.integration.test_trips import _key

pytestmark = pytest.mark.integration


async def _completed(
    env: AuthEnv, c: httpx.AsyncClient
) -> tuple[object, str, dict[str, str], str, dict]:
    """A cash trip taken from booking to completion; returns the driver's final view."""
    d, driver_id, customer, trip_id = await _assigned(env, c)
    code = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()["delivery_code"]
    await _to_dropoff(d, trip_id)
    r = await _event(
        d, trip_id, "DELIVERED", AT_DROPOFF, delivery_code=code, receiver_name="Mulu",
        photo_file_ids=[await d.upload("DELIVERY_PHOTO")],
    )  # fmt: skip
    assert r.status_code == 200, r.text
    total = r.json()["cash_to_collect"]["amount"]
    r = await c.post(
        f"/v1/driver/trips/{trip_id}/cash-confirmation",
        headers=d.auth | _key(),
        json={"amount": {"amount": total}},
    )
    assert r.status_code == 200, r.text
    return d, driver_id, customer, trip_id, r.json()


async def test_both_sides_rate_once_within_seven_days(env: AuthEnv) -> None:
    async with env.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env, c)
        r = await c.post(f"/v1/trips/{trip_id}/rating", headers=customer, json={"stars": 5})
        assert r.status_code == 409  # not completed yet
        assert r.json()["code"] == "RATING_CLOSED"

        d, driver_id, customer, trip_id, driver_view = await _completed(env, c)
        assert driver_view["can_rate"] is True
        assert driver_view["my_rating"] is None
        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert "RATE" in trip["allowed_actions"]

        r = await c.post(
            f"/v1/trips/{trip_id}/rating", headers=customer, json={"stars": 5, "tags": ["FAST"]}
        )
        assert r.status_code == 422  # unknown tag
        r = await c.post(f"/v1/trips/{trip_id}/rating", headers=customer, json={"stars": 6})
        assert r.status_code == 422
        stranger = await _customer(env, c)
        r = await c.post(f"/v1/trips/{trip_id}/rating", headers=stranger, json={"stars": 1})
        assert r.status_code == 404  # another customer's trip

        body = {"stars": 5, "tags": ["ON_TIME", "CAREFUL_WITH_GOODS"], "comment": "Great"}
        r = await c.post(f"/v1/trips/{trip_id}/rating", headers=customer, json=body)
        assert r.status_code == 201, r.text
        r = await c.post(f"/v1/trips/{trip_id}/rating", headers=customer, json={"stars": 1})
        assert r.status_code == 409
        assert r.json()["code"] == "ALREADY_RATED"
        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        assert trip["my_rating"] == body
        assert "RATE" not in trip["allowed_actions"]

        # The driver's window closes 7 days after completion.
        tid = uuid.UUID(trip_id)
        real = await env.db.fetchval("SELECT completed_at FROM trips WHERE id = $1", tid)
        await env.db.execute(
            "UPDATE trips SET completed_at = $2 WHERE id = $1", tid, real - dt.timedelta(days=8)
        )
        r = await d.send("POST", f"/trips/{trip_id}/rating", {"stars": 4})
        assert r.status_code == 409
        await env.db.execute("UPDATE trips SET completed_at = $2 WHERE id = $1", tid, real)
        r = await d.send("POST", f"/trips/{trip_id}/rating", {"stars": 4, "tags": ["POLITE"]})
        assert r.status_code == 201, r.text
        view = (await d.get(f"/trips/{trip_id}")).json()
        assert view["can_rate"] is False
        assert view["my_rating"]["stars"] == 4

    driver = await env.db.fetchrow(
        "SELECT rating_avg, rating_count FROM drivers WHERE user_id = $1", uuid.UUID(driver_id)
    )
    assert (float(driver["rating_avg"]), driver["rating_count"]) == (5.0, 1)
    customer_row = await env.db.fetchrow(
        "SELECT c.rating_avg, c.rating_count FROM customers c JOIN trips t"
        " ON t.customer_id = c.user_id WHERE t.id = $1",
        tid,
    )
    assert (float(customer_row["rating_avg"]), customer_row["rating_count"]) == (4.0, 1)


async def test_driver_history_earnings_and_performance(env: AuthEnv) -> None:
    async with env.client() as c:
        d, _, customer, trip_id, view = await _completed(env, c)
        await c.post(f"/v1/trips/{trip_id}/rating", headers=customer, json={"stars": 4})

        jobs = (await d.get("/trips")).json()
        assert [(j["trip_id"], j["outcome"]) for j in jobs["items"]] == [(trip_id, "COMPLETED")]
        job = jobs["items"][0]
        assert job["earning"] == view["driver_earning"]
        assert job["pickup_area"] == "Merkato"
        assert (await d.get("/trips?outcome=cancelled")).json()["items"] == []

        e = (await d.get("/earnings?period=today")).json()
        assert e["trips"] == 1
        assert e["net"] == view["driver_earning"]
        assert e["gross_fares"]["amount"] == e["net"]["amount"] + e["commission"]["amount"]
        assert e["cash_collected"] == view["quoted_total"]
        assert e["items"][0]["reference"] == view["reference"]
        assert (await d.get("/earnings?period=week")).json()["trips"] == 1
        assert (await d.get("/earnings?period=custom")).status_code == 422
        long = "/earnings?period=custom&from=2026-01-01&to=2026-12-31"
        assert (await d.get(long)).status_code == 422

        p = (await d.get("/performance")).json()
        assert p["acceptance_rate"] == 1.0
        assert (p["trips_assigned"], p["trips_completed"], p["completion_rate"]) == (1, 1, 1.0)
        assert p["cancellation_rate"] == 0.0
        assert (p["rating"], p["rating_count"]) == (4.0, 1)
        assert p["flags"] == []  # thresholds need 50 rated trips


async def test_cancelled_job_shows_in_history_and_rates(env: AuthEnv) -> None:
    async with env.client() as c:
        d, _, _, trip_id = await _assigned(env, c)
        r = await _event(d, trip_id, "DRIVER_CANCEL", FAR, reason_code="VEHICLE_BREAKDOWN")
        assert r.status_code == 204
        jobs = (await d.get("/trips?outcome=cancelled")).json()["items"]
        assert [(j["trip_id"], j["outcome"], j["earning"]) for j in jobs] == [
            (trip_id, "DRIVER_CANCELLED", None)
        ]
        p = (await d.get("/performance")).json()
        assert (p["driver_cancellations"], p["cancellation_rate"]) == (1, 1.0)
        assert p["flags"] == ["CANCELLATION_FLAG"]
        r = await d.send("POST", f"/trips/{trip_id}/rating", {"stars": 3})
        assert r.status_code == 404  # no longer the driver's trip
