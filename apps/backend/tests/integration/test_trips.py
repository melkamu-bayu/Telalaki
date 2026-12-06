"""Bookings (API-039…043, M5.1) against PostgreSQL/PostGIS: a trip is created from the
customer's own quote, idempotently, one active trip per customer, and can be cancelled free of
charge while searching."""

import datetime as dt
import hashlib
import io
import uuid
from collections.abc import AsyncIterator
from typing import Any

import asyncpg
import httpx
import pytest
from PIL import Image

from telalaki.core.config import Settings, get_settings
from telalaki.modules.media.api import build_media_static
from tests.integration.auth_helpers import AuthEnv, make_auth_env
from tests.integration.test_quotes import _cargo, _customer, _furniture_body

pytestmark = pytest.mark.integration


@pytest.fixture
async def env() -> AsyncIterator[AuthEnv]:
    async for e in make_auth_env():
        e.app.state.media_static = build_media_static(Settings())  # type: ignore[call-arg]
        yield e


# Furniture needs a booking photo (FR-CUS-06): each quote's customer uploads one.
_PHOTOS: dict[str, str] = {}


async def _cargo_photo(c: httpx.AsyncClient, auth: dict[str, str]) -> str:
    out = io.BytesIO()
    Image.new("RGB", (32, 24), (len(_PHOTOS) * 7 % 255, 90, 60)).save(out, format="JPEG")
    data = out.getvalue()
    r = await c.post(
        "/v1/files/upload-url",
        json={
            "purpose": "CARGO_PHOTO",
            "content_type": "image/jpeg",
            "size_bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest(),
        },
        headers=auth,
    )
    assert r.status_code == 201, r.text
    signed = r.json()
    async with httpx.AsyncClient() as storage:
        put = await storage.put(signed["upload_url"], content=data, headers=signed["headers"])
    assert put.status_code == 200
    r = await c.post(f"/v1/files/{signed['file_id']}/complete", headers=auth)
    assert r.json()["scan_status"] == "CLEAN", r.text
    return str(signed["file_id"])


async def _quote(c: httpx.AsyncClient, auth: dict[str, str], code: str = "PICKUP") -> str:
    cargo = await _cargo(c, auth)
    r = await c.post("/v1/quotes", headers=auth, json=_furniture_body(cargo))
    assert r.status_code == 200, r.text
    option = next(o for o in r.json()["options"] if o["vehicle_category"]["code"] == code)
    quote_id = str(option["quote_id"])
    _PHOTOS[quote_id] = await _cargo_photo(c, auth)
    return quote_id


def _booking(quote_id: str, **extra: Any) -> dict[str, Any]:
    return {
        "quote_id": quote_id,
        "payment_method": "CASH",
        "receiver": {"name": "Mulu Alemu", "phone": "0922000111"},
        "customer_order_reference": "SO-10482",
        "cargo": {
            "description": "Living-room furniture",
            "prohibited_goods_declared": True,
            "photo_file_ids": [_PHOTOS[quote_id]] if quote_id in _PHOTOS else [],
        },
        **extra,
    }


def _key() -> dict[str, str]:
    return {"Idempotency-Key": str(uuid.uuid4())}


async def _db() -> asyncpg.Connection:
    url = get_settings().database_url.get_secret_value().replace("+asyncpg", "")
    return await asyncpg.connect(url)


async def test_trip_is_created_from_the_quote(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _customer(env, c)
        quote_id = await _quote(c, auth)
        r = await c.post("/v1/trips", headers=auth | _key(), json=_booking(quote_id))
        assert r.status_code == 201, r.text
        assert r.headers["cache-control"] == "no-store"
        trip = r.json()
        assert trip["status"] == "SEARCHING"
        assert trip["reference"].startswith("TL-")
        assert [t["status"] for t in trip["status_timeline"]] == ["SEARCHING"]
        assert trip["vehicle_category"]["code"] == "PICKUP"
        assert trip["service_type"]["code"] == "FURNITURE"
        assert trip["pickup"]["address_text"] == "Merkato"
        assert trip["pickup"]["landmark_note"] == "near Anwar mosque"
        assert abs(trip["pickup"]["lat"] - 9.0108) < 1e-9
        assert trip["dropoff"]["address_text"] == "Saris"
        assert trip["receiver"] == {"name": "Mulu Alemu", "phone": "+251922000111"}
        assert trip["cargo"]["total_pieces"] == 2
        assert trip["cargo"]["total_weight_g"] == 130_000
        sofa = trip["cargo"]["items"][0]
        assert sofa["dimensions_cm"] == [180, 85, 80]
        assert sofa["handling"] == ["TWO_PERSON_LIFT"]
        assert trip["cargo"]["items"][1]["handling"] == ["KEEP_UPRIGHT", "TWO_PERSON_LIFT"]
        assert trip["helpers_count"] == 2
        assert trip["floors"] == {"pickup": 0, "dropoff": 3}
        assert trip["driver"] is None
        assert trip["delivery_code"] is None  # shown once a driver is assigned
        assert trip["allowed_actions"] == ["CANCEL"]
        assert trip["cancellation"] == {"allowed": True, "fee": {"amount": 0, "currency": "ETB"}}

        r = await c.get(f"/v1/trips/{trip['id']}", headers=auth)
        assert r.status_code == 200
        read = r.json()
        # Signed photo links expire, so only reads carry them, never the stored
        # (replayable) create response.
        assert trip["photos"] == []
        assert [p["stage"] for p in read.pop("photos")] == ["BOOKING"]
        assert read == {k: v for k, v in trip.items() if k != "photos"}

    db = await _db()
    try:
        row = await db.fetchrow(
            "SELECT t.quoted_total_santim, q.total_santim, q.used_by_trip_id, t.delivery_code_hash,"
            " t.delivery_code_encrypted FROM trips t JOIN quotes q ON q.id = t.quote_id"
            " WHERE t.id = $1",
            uuid.UUID(trip["id"]),
        )
        assert row["quoted_total_santim"] == row["total_santim"] > 0
        assert row["used_by_trip_id"] == uuid.UUID(trip["id"])
        assert len(row["delivery_code_hash"]) == 64  # an HMAC, never the code
        assert not row["delivery_code_encrypted"].isdigit()
        events = await db.fetch(
            "SELECT event_type FROM outbox_events WHERE aggregate_id = $1", uuid.UUID(trip["id"])
        )
        assert [e["event_type"] for e in events] == ["trip.searching"]
    finally:
        await db.close()


async def test_create_is_idempotent(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _customer(env, c)
        quote_id = await _quote(c, auth)
        key = _key()
        first = await c.post("/v1/trips", headers=auth | key, json=_booking(quote_id))
        again = await c.post("/v1/trips", headers=auth | key, json=_booking(quote_id))
        assert first.status_code == again.status_code == 201
        assert again.json() == first.json()

        other = _booking(quote_id, payment_method="DIGITAL")
        r = await c.post("/v1/trips", headers=auth | key, json=other)
        assert r.status_code == 409
        assert r.json()["code"] == "IDEMPOTENCY_KEY_REUSED"

        r = await c.post("/v1/trips", headers=auth, json=_booking(quote_id))
        assert r.status_code == 400  # the key is required

        r = await c.get("/v1/trips", headers=auth)
        assert [t["id"] for t in r.json()["items"]] == [first.json()["id"]]


async def test_one_active_trip_and_one_use_per_quote(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _customer(env, c)
        first_quote = await _quote(c, auth)
        second_quote = await _quote(c, auth)
        r = await c.post("/v1/trips", headers=auth | _key(), json=_booking(first_quote))
        assert r.status_code == 201
        trip_id = r.json()["id"]

        r = await c.post("/v1/trips", headers=auth | _key(), json=_booking(second_quote))
        assert r.status_code == 409
        assert r.json()["code"] == "ACTIVE_TRIP_EXISTS"

        r = await c.post(
            f"/v1/trips/{trip_id}/cancel",
            headers=auth | _key(),
            json={"reason_code": "CHANGED_MIND"},
        )
        assert r.status_code == 200, r.text
        cancelled = r.json()
        assert cancelled["status"] == "CANCELLED"
        assert cancelled["allowed_actions"] == []
        assert [t["status"] for t in cancelled["status_timeline"]] == ["SEARCHING", "CANCELLED"]

        r = await c.post(
            f"/v1/trips/{trip_id}/cancel", headers=auth | _key(), json={"reason_code": "OTHER"}
        )
        assert r.status_code == 409
        assert r.json()["code"] == "INVALID_STATE_TRANSITION"

        r = await c.post("/v1/trips", headers=auth | _key(), json=_booking(first_quote))
        assert r.status_code == 409  # a quote books one trip only
        assert r.json()["errors"][0]["code"] == "used"

        r = await c.post("/v1/trips", headers=auth | _key(), json=_booking(second_quote))
        assert r.status_code == 201, r.text

        r = await c.get("/v1/trips?status=cancelled", headers=auth)
        assert [t["id"] for t in r.json()["items"]] == [trip_id]
        r = await c.get("/v1/trips?status=active&limit=1", headers=auth)
        assert len(r.json()["items"]) == 1
        assert r.json()["next_cursor"] is None


async def test_quote_must_be_valid_and_own(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _customer(env, c)
        stranger = await _customer(env, c)
        quote_id = await _quote(c, auth)

        r = await c.post("/v1/trips", headers=stranger | _key(), json=_booking(quote_id))
        assert r.status_code == 422  # another customer's quote looks like no quote
        assert r.json()["errors"][0]["field"] == "quote_id"

        r = await c.get("/v1/trips/" + str(uuid.uuid4()), headers=auth)
        assert r.status_code == 404

        bad = _booking(quote_id, receiver={"name": "Mulu", "phone": "+254700000000"})
        r = await c.post("/v1/trips", headers=auth | _key(), json=bad)
        assert r.status_code == 422

        no_declaration = _booking(quote_id)
        no_declaration["cargo"]["prohibited_goods_declared"] = False
        r = await c.post("/v1/trips", headers=auth | _key(), json=no_declaration)
        assert r.status_code == 422

        no_photo = _booking(quote_id)
        no_photo["cargo"]["photo_file_ids"] = []
        r = await c.post("/v1/trips", headers=auth | _key(), json=no_photo)
        assert r.status_code == 422
        assert r.json()["code"] == "PHOTO_REQUIRED"  # FR-CUS-06: furniture
        assert r.json()["errors"][0]["field"] == "cargo.photo_file_ids"

        photo = _booking(quote_id)
        photo["cargo"]["photo_file_ids"] = [str(uuid.uuid4())]
        r = await c.post("/v1/trips", headers=auth | _key(), json=photo)
        assert r.status_code == 422
        assert r.json()["errors"][0]["field"] == "cargo.photo_file_ids[0]"

    db = await _db()
    try:
        await db.execute(
            "UPDATE quotes SET expires_at = $1 WHERE id = $2",
            dt.datetime.now(dt.UTC) - dt.timedelta(seconds=1),
            uuid.UUID(quote_id),
        )
    finally:
        await db.close()
    async with env.client() as c:
        r = await c.post("/v1/trips", headers=auth | _key(), json=_booking(quote_id))
        assert r.status_code == 409
        assert r.json()["code"] == "QUOTE_EXPIRED"
        r = await c.get("/v1/trips", headers=auth)
        assert r.json()["items"] == []
