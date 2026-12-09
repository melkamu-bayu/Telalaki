"""Live tracking (M6.6): trip GPS tracks and the customer's live location (API-045,
FR-CUS-18), the receiver's SMS (FR-CUS-29) and public tracking page (API-055, FR-CUS-30),
the admin replay (API-252), and the WebSocket with one-time tickets (API-013, DOC-10 §11)."""

import datetime as dt
import re
import uuid
from collections.abc import AsyncIterator, Callable
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession
from starlette.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from telalaki.core import db
from telalaki.core.config import get_settings
from telalaki.core.redis import create_redis
from telalaki.entrypoints.realtime import create_app as create_realtime_app
from telalaki.modules.bookings.api import trip_secrets_from_settings
from telalaki.modules.notifications.api import (
    Delivery,
    ReceiverLinks,
    process_outbox,
    send_queued_sms,
)
from telalaki.modules.realtime import socket
from tests.integration.test_driver_review import Env, _staff
from tests.integration.test_driver_review import env as env
from tests.integration.test_notifications import CapturingSms
from tests.integration.test_quotes import MERKATO, _customer
from tests.integration.test_support import other_city as other_city
from tests.integration.test_trip_progress import AT_DROPOFF, AT_PICKUP, _assigned, _event

pytestmark = pytest.mark.integration
BASE = "https://track.test/t"


@pytest.fixture
async def factory() -> AsyncIterator[Callable[[], AsyncSession]]:
    engine = db.create_engine(get_settings().database_url.get_secret_value())
    try:
        yield db.create_session_factory(engine)
    finally:
        await engine.dispose()


def _delivery(redis: Any = None) -> Delivery:
    settings = get_settings()
    return Delivery(receiver=ReceiverLinks(trip_secrets_from_settings(settings), BASE), redis=redis)


async def _age_fix(env: Env, driver_id: str) -> None:
    """The setup's fix is newer than the test's points; newer fixes are never replaced."""
    await env.auth.db.execute(
        "UPDATE driver_locations SET recorded_at = recorded_at - interval '10 minutes'"
        " WHERE driver_id = $1",
        uuid.UUID(driver_id),
    )


def _point(lat: float, lng: float, seconds_ago: int = 0) -> dict[str, Any]:
    at = dt.datetime.now(dt.UTC) - dt.timedelta(seconds=seconds_ago)
    return {
        "lat": lat,
        "lng": lng,
        "recorded_at": at.isoformat(),
        "accuracy_m": 8,
        "heading_deg": 90,
    }


async def test_track_live_location_and_admin_replay(env: Env, other_city: uuid.UUID) -> None:
    async with env.auth.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env.auth, c)
        await _age_fix(env, driver_id)
        points = [
            _point(MERKATO["lat"] + 0.009 - i * 0.001, MERKATO["lng"], 30 - i * 5) for i in range(5)
        ]
        r = await d.send("POST", "/locations", {"points": points})
        assert r.status_code == 202, r.text
        assert r.json()["accepted"] == 5

        r = await c.get(f"/v1/trips/{trip_id}/location", headers=customer)
        assert r.status_code == 200, r.text
        live = r.json()
        assert live["status"] == "DRIVER_ASSIGNED"
        assert live["location"]["lat"] == pytest.approx(MERKATO["lat"] + 0.005)
        assert live["location"]["stale"] is False
        assert 0 < live["eta_s"] < 3600  # heading to the pickup
        stranger = await _customer(env.auth, c)
        assert (await c.get(f"/v1/trips/{trip_id}/location", headers=stranger)).status_code == 404

        # Arrived: ETA 0; picked up: heading to the drop-off.
        assert (await _event(d, trip_id, "ARRIVED_AT_PICKUP", AT_PICKUP)).status_code == 200
        r = await c.get(f"/v1/trips/{trip_id}/location", headers=customer)
        assert r.json()["eta_s"] == 0

        dispatcher = await _staff(env, c, "DISPATCHER")
        track = (await dispatcher.get(f"/trips/{trip_id}/track")).json()
        assert len(track["points"]) == 5
        assert track["sampled"] is False
        times = [p["recorded_at"] for p in track["points"]]
        assert times == sorted(times)
        away = await _staff(env, c, "DISPATCHER", other_city)
        assert (await away.get(f"/trips/{trip_id}/track")).status_code == 404
        analyst_free = await _staff(env, c, "VERIFICATION_OFFICER")  # no trips.view
        assert (await analyst_free.get(f"/trips/{trip_id}/track")).status_code == 403

        # Points sent again (offline replay) are stored once.
        r = await d.send("POST", "/locations", {"points": points})
        assert r.status_code == 202
    stored = await env.auth.db.fetchval(
        "SELECT count(*) FROM trip_location_points WHERE trip_id = $1", uuid.UUID(trip_id)
    )
    assert stored == 5


async def test_receiver_sms_and_public_tracking_page(
    env: Env, factory: Callable[[], AsyncSession]
) -> None:
    async with env.auth.client() as c:
        d, _, customer, trip_id = await _assigned(env.auth, c)
        trip = (await c.get(f"/v1/trips/{trip_id}", headers=customer)).json()
        await process_outbox(factory, dt.datetime.now(dt.UTC), _delivery())
        sms = await env.auth.db.fetchrow(
            "SELECT user_id, recipient_phone, body, data FROM notifications"
            " WHERE event_code = 'receiver.trip_assigned' AND data->>'trip_id' = $1",
            trip_id,
        )
        assert sms is not None
        assert sms["user_id"] is None
        assert sms["recipient_phone"] == trip["receiver"]["phone"]
        assert trip["delivery_code"] in sms["body"]
        match = re.search(re.escape(BASE) + r"/([A-Za-z0-9_-]{40,})", sms["body"])
        assert match is not None
        token = match.group(1)
        provider = CapturingSms()
        await send_queued_sms(factory, provider, dt.datetime.now(dt.UTC))
        assert trip["receiver"]["phone"] in [p for p, _ in provider.sent]

        page = await c.get(f"/v1/public/track/{token}")
        assert page.status_code == 200, page.text
        assert page.headers["cache-control"] == "no-store"
        assert page.headers["referrer-policy"] == "no-referrer"
        body = page.json()
        assert set(body) == {"reference", "status", "vehicle", "location", "eta_s"}
        assert body["reference"] == trip["reference"]
        assert body["vehicle"]["plate"] == trip["vehicle"]["plate"]
        assert "phone" not in page.text  # no personal data
        assert "Mulu" not in page.text
        assert (await c.get("/v1/public/track/" + "x" * 43)).status_code == 404

        code = trip["delivery_code"]
        for kind, where, extra in (
            ("ARRIVED_AT_PICKUP", AT_PICKUP, {}),
            ("START_LOADING", AT_PICKUP, {}),
            ("PICKED_UP", AT_PICKUP, {"photo_file_ids": [await d.upload("PICKUP_PHOTO")]}),
            ("ARRIVED_AT_DROPOFF", AT_DROPOFF, {}),
        ):
            assert (await _event(d, trip_id, kind, where, **extra)).status_code == 200
        await process_outbox(factory, dt.datetime.now(dt.UTC), _delivery())
        arrived = await env.auth.db.fetchval(
            "SELECT count(*) FROM notifications"
            " WHERE event_code = 'receiver.driver_arrived' AND data->>'trip_id' = $1",
            trip_id,
        )
        assert arrived == 1
        r = await _event(
            d, trip_id, "DELIVERED", AT_DROPOFF, delivery_code=code, receiver_name="Mulu",
            photo_file_ids=[await d.upload("DELIVERY_PHOTO")],
        )  # fmt: skip
        total = r.json()["cash_to_collect"]["amount"]
        from tests.integration.test_trips import _key

        r = await c.post(
            f"/v1/driver/trips/{trip_id}/cash-confirmation",
            headers=d.auth | _key(),
            json={"amount": {"amount": total}},
        )
        assert r.status_code == 200
        assert (await c.get(f"/v1/public/track/{token}")).json()["status"] == "COMPLETED"
        # The link works for 1 h after the trip ends.
        await env.auth.db.execute(
            "UPDATE trip_status_history SET created_at = created_at - interval '61 minutes'"
            " WHERE trip_id = $1 AND to_status = 'COMPLETED'",
            uuid.UUID(trip_id),
        )
        assert (await c.get(f"/v1/public/track/{token}")).status_code == 404


async def _ticket(c: httpx.AsyncClient, auth: dict[str, str]) -> str:
    r = await c.post("/v1/ws/ticket", headers=auth)
    assert r.status_code == 201, r.text
    assert r.json()["expires_in"] == 60
    return str(r.json()["ticket"])


def _next(ws: Any, kind: str, limit: int = 10) -> dict[str, Any]:
    for _ in range(limit):
        message = ws.receive_json()
        if message["type"] == kind:
            return dict(message)
    raise AssertionError(f"no {kind} message")


async def test_websocket_streams_status_and_location(
    env: Env, factory: Callable[[], AsyncSession], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(socket, "LOCATION_EVERY_S", 0.0)
    settings = get_settings()
    assert settings.redis_url is not None
    redis = create_redis(settings.redis_url.get_secret_value())
    async with env.auth.client() as c:
        d, driver_id, customer, trip_id = await _assigned(env.auth, c)
        stranger = await _customer(env.auth, c)
        assert (await c.post("/v1/ws/ticket")).status_code == 401
        ticket = await _ticket(c, customer)
        driver_ticket = await _ticket(c, d.auth)
        stranger_ticket = await _ticket(c, stranger)
        with TestClient(create_realtime_app()) as rt:
            with (
                pytest.raises(WebSocketDisconnect),
                rt.websocket_connect("/v1/ws?ticket=not-a-real-ticket-at-all-0000") as ws,
            ):
                ws.receive_json()
            with rt.websocket_connect(f"/v1/ws?ticket={ticket}") as ws:
                ws.send_json({"type": "subscribe", "data": {"topic": f"trip:{trip_id}"}})
                assert _next(ws, "subscribed")["data"]["topic"] == f"trip:{trip_id}"
                status = _next(ws, "trip.status")["data"]
                assert status == {"trip_id": trip_id, "status": "DRIVER_ASSIGNED"}
                assert _next(ws, "trip.location")["data"]["eta_s"] > 0  # current position

                # A REST upload reaches the subscriber.
                await _age_fix(env, driver_id)
                r = await d.send("POST", "/locations", {"points": [_point(9.02, 38.75)]})
                assert r.status_code == 202
                moved = _next(ws, "trip.location")["data"]
                assert moved["trip_id"] == trip_id
                assert moved["lat"] == pytest.approx(9.02)

                # Status changes are published by the notification worker.
                assert (await _event(d, trip_id, "ARRIVED_AT_PICKUP", AT_PICKUP)).status_code == 200
                await process_outbox(factory, dt.datetime.now(dt.UTC), _delivery(redis))
                seen = [_next(ws, "trip.status")["data"]["status"]]
                while seen[-1] != "ARRIVED_AT_PICKUP" and len(seen) < 5:
                    seen.append(_next(ws, "trip.status")["data"]["status"])
                assert seen[-1] == "ARRIVED_AT_PICKUP"  # earlier events come first, in order

                # Customers cannot send locations; unknown types are refused.
                ws.send_json({"type": "location.update", "data": _point(9.0, 38.7)})
                assert _next(ws, "error")["data"]["code"] == "FORBIDDEN"
                ws.send_json({"type": "dance"})
                assert _next(ws, "error")["data"]["code"] == "UNKNOWN_TYPE"

            # The ticket was single use.
            with (
                pytest.raises(WebSocketDisconnect),
                rt.websocket_connect(f"/v1/ws?ticket={ticket}") as ws,
            ):
                ws.receive_json()

            with rt.websocket_connect(f"/v1/ws?ticket={stranger_ticket}") as ws:
                ws.send_json({"type": "subscribe", "data": {"topic": f"trip:{trip_id}"}})
                assert _next(ws, "error")["data"]["code"] == "FORBIDDEN"

            # The driver streams locations over the socket.
            with rt.websocket_connect(f"/v1/ws?ticket={driver_ticket}") as ws:
                ws.send_json({"type": "subscribe", "data": {"topic": f"trip:{trip_id}"}})
                _next(ws, "subscribed")
                assert _next(ws, "trip.location")["data"]["lat"] == pytest.approx(9.02)
                ws.send_json({"type": "location.update", "data": [_point(9.0312, 38.7401)]})
                assert _next(ws, "trip.location")["data"]["lat"] == pytest.approx(9.0312)
    await redis.aclose()
    lat = await env.auth.db.fetchval(
        "SELECT ST_Y(location::geometry) FROM driver_locations WHERE driver_id = $1",
        uuid.UUID(driver_id),
    )
    assert lat == pytest.approx(9.0312)
