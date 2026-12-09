"""Quotes (API-037, M4.3) against PostgreSQL/PostGIS with the seeds of migrations 0007 and 0009.

The test environment is not production: the placeholder rule set is ACTIVE and quotes say
``pricing_status = PLACEHOLDER``. The production guard is exercised by calling the service
with ``production=True`` (TC-PRC-006); there is no switch that turns it off.
"""

import uuid
from collections.abc import AsyncIterator
from decimal import Decimal
from typing import Any

import httpx
import pytest

from telalaki.core.errors import AppError
from telalaki.integrations.routes import Point, estimated_route
from telalaki.modules.pricing.quoting import create_quotes
from telalaki.modules.pricing.schemas import QuoteIn
from tests.integration.auth_helpers import AuthEnv, make_auth_env

pytestmark = pytest.mark.integration
MERKATO = {
    "lat": 9.0108,
    "lng": 38.7613,
    "address_text": "Merkato",
    "landmark_note": "near Anwar mosque",
}
SARIS = {"lat": 8.9806, "lng": 38.7578, "address_text": "Saris"}
NAIROBI = {"lat": -1.2864, "lng": 36.8172, "address_text": "Nairobi"}


@pytest.fixture
async def env() -> AsyncIterator[AuthEnv]:
    async for e in make_auth_env():
        yield e


async def _login(env: AuthEnv, c: httpx.AsyncClient, app: str = "CUSTOMER") -> dict[str, str]:
    phone = env.phone()
    r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": app})
    assert r.status_code == 202, r.text
    r = await c.post(
        "/v1/auth/otp/verify",
        json={
            "challenge_id": r.json()["challenge_id"],
            "code": env.sms.last_code(phone),
            "device": {
                "install_id": f"i-{uuid.uuid4()}",
                "platform": "ANDROID",
                "app_version": "1.0.0",
            },
        },
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


async def _customer(env: AuthEnv, c: httpx.AsyncClient) -> dict[str, str]:
    auth = await _login(env, c)
    r = await c.post(
        "/v1/customer/profile",
        headers=auth,
        json={
            "full_name": "Abebe Kebede",
            "accepted_terms_version": "draft-2026-12",
            "accepted_privacy_version": "draft-2026-12",
        },
    )
    assert r.status_code == 201, r.text
    return auth


async def _cargo(c: httpx.AsyncClient, auth: dict[str, str]) -> dict[str, str]:
    r = await c.get("/v1/catalog/cargo-categories", headers=auth)
    assert r.status_code == 200
    return {i["code"]: i["id"] for i in r.json()["items"]}


def _furniture_body(cargo: dict[str, str], **extra: Any) -> dict[str, Any]:
    """DOC-10 §10.2 / DOC-16 §14 Example B goods."""
    return {
        "pickup": MERKATO,
        "dropoff": SARIS,
        "service_type": "FURNITURE",
        "items": [
            {"cargo_category_id": cargo["FURNITURE"], "description": "3-seat sofa", "quantity": 1,
             "weight_per_piece_g": 60_000, "length_cm": 180, "width_cm": 85, "height_cm": 80,
             "two_person_lift": True},
            {"cargo_category_id": cargo["LARGE_APPLIANCE"], "description": "Refrigerator",
             "quantity": 1, "weight_per_piece_g": 70_000, "length_cm": 70, "width_cm": 70,
             "height_cm": 170, "keep_upright": True, "two_person_lift": True},
        ],
        "helpers_count": 2,
        "floors": {"pickup": 0, "dropoff": 3},
        **extra,
    }  # fmt: skip


async def test_furniture_quote_prices_only_the_pickup(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _customer(env, c)
        cargo = await _cargo(c, auth)
        r = await c.post("/v1/quotes", headers=auth, json=_furniture_body(cargo))
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "no-store"
    body = r.json()
    assert body["pricing_status"] == "PLACEHOLDER"
    route = estimated_route(
        Point(MERKATO["lat"], MERKATO["lng"]), Point(SARIS["lat"], SARIS["lng"])
    )
    assert body["route"] == {
        "distance_m": route.distance_m,
        "duration_s": route.duration_s,
        "polyline": None,
        "distance_source": "ESTIMATED",
    }
    options = {o["vehicle_category"]["code"]: o for o in body["options"]}
    assert "CATEGORY_NOT_ALLOWED" in options["MOTORCYCLE"]["unsuitable_reasons"]
    assert "CATEGORY_NOT_ALLOWED" in options["SEDAN"]["unsuitable_reasons"]
    assert "ITEM_TOO_LARGE" in options["SUV_WAGON"]["unsuitable_reasons"]
    pickup = options["PICKUP"]
    assert pickup["suitable"]
    assert pickup["recommended"]
    lines = {line["code"]: line["amount"]["amount"] for line in pickup["breakdown"]}
    km = Decimal(route.distance_m) / 1000
    assert lines["BASE_FARE"] == 30_000
    assert lines["DISTANCE"] == int((km * 3_500).quantize(Decimal(1), rounding="ROUND_HALF_UP"))
    assert lines["SIZE_SURCHARGE"] == 15_000  # sofa 180 and fridge 170 > 150 cm
    assert lines["HANDLING"] == 5_000  # KEEP_UPRIGHT
    assert lines["HELPERS"] == 30_000
    assert lines["FLOOR_CARRY"] == 15_000
    assert "CARGO_SURCHARGE" in lines  # furniture +5 %
    assert sum(lines.values()) == pickup["total"]["amount"]
    assert pickup["total"]["amount"] % 100 == 0

    row = await env.db.fetchrow(
        "SELECT total_santim, distance_source, helpers_count, floors_dropoff, fill_factor, "
        "breakdown->>'is_placeholder' AS placeholder, pickup_address->>'landmark_note' AS note, "
        "expires_at - created_at AS ttl FROM quotes WHERE id = $1",
        uuid.UUID(pickup["quote_id"]),
    )
    assert row["total_santim"] == pickup["total"]["amount"]
    assert row["distance_source"] == "ESTIMATED"
    assert (row["helpers_count"], row["floors_dropoff"]) == (2, 3)
    assert row["fill_factor"] == Decimal("0.60")
    assert row["placeholder"] == "true"
    assert row["note"] == "near Anwar mosque"
    assert 599 <= row["ttl"].total_seconds() <= 601  # FR-CUS-10: 10 minutes


async def test_express_document_by_motorcycle_with_size_preset(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _customer(env, c)
        cargo = await _cargo(c, auth)
        r = await c.post(
            "/v1/quotes",
            headers=auth,
            json={
                "pickup": MERKATO,
                "dropoff": SARIS,
                "service_type": "EXPRESS",
                "items": [
                    {
                        "cargo_category_id": cargo["DOCUMENTS"],
                        "description": "Contract",
                        "quantity": 1,
                        "weight_per_piece_g": 300,
                        "size_preset": "ENVELOPE",
                    },
                ],
            },
        )
    assert r.status_code == 200, r.text
    suitable = {o["vehicle_category"]["code"] for o in r.json()["options"] if o["suitable"]}
    assert "MOTORCYCLE" in suitable
    recommended = [o for o in r.json()["options"] if o["recommended"]]
    assert len(recommended) == 1
    assert recommended[0]["vehicle_category"]["code"] == "MOTORCYCLE"  # cheapest


async def test_refusals(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _customer(env, c)
        cargo = await _cargo(c, auth)

        async def post(body: dict[str, Any], headers: dict[str, str] = auth) -> httpx.Response:
            return await c.post("/v1/quotes", headers=headers, json=body)

        r = await post(_furniture_body(cargo, dropoff=NAIROBI))
        assert (r.status_code, r.json()["code"]) == (422, "OUTSIDE_SERVICE_AREA")
        assert r.json()["errors"][0]["field"] == "dropoff"
        r = await post(_furniture_body(cargo, promo_code="FIRST50"))
        assert (r.status_code, r.json()["code"]) == (422, "PROMO_INVALID")
        r = await post(_furniture_body(cargo, service_type="SPACE_FREIGHT"))
        assert (r.status_code, r.json()["code"]) == (422, "SERVICE_TYPE_NOT_AVAILABLE")
        body = _furniture_body(cargo)
        body["items"][0]["cargo_category_id"] = str(uuid.uuid4())
        r = await post(body)
        assert r.json()["errors"][0] == {
            "field": "items[0].cargo_category_id",
            "code": "not_bookable",
            "message": "This kind of goods cannot be sent.",
        }
        body = _furniture_body(cargo)
        del body["items"][0]["length_cm"]
        assert (await post(body)).status_code == 422
        body = _furniture_body(cargo)
        body["items"][0] |= {"length_cm": None, "width_cm": None, "height_cm": None,
                             "size_preset": "LARGE_BOX"}  # fmt: skip
        r = await post(body)
        assert r.json()["errors"][0]["code"] == "dimensions_required"  # furniture is measured
        body = _furniture_body(cargo, helpers_count=0, service_type="EXPRESS")
        body["items"] = [body["items"][0] | {"weight_per_piece_g": 3_000_000}]
        r = await post(body)
        assert (r.status_code, r.json()["code"]) == (422, "NO_SUITABLE_VEHICLE")
        assert {o["vehicle_category"] for o in r.json()["options"]} >= {"MOTORCYCLE", "PICKUP"}
        r = await post(_furniture_body(cargo, helpers_count=2, service_type="EXPRESS"))
        assert r.json()["errors"][0]["field"] == "helpers_count"

        no_profile = await _login(env, c)
        r = await post(_furniture_body(cargo), no_profile)
        assert (r.status_code, r.json()["code"]) == (409, "PROFILE_REQUIRED")
        driver = await _login(env, c, "DRIVER")
        assert (await post(_furniture_body(cargo), driver)).status_code == 403
        assert (await c.post("/v1/quotes", json=_furniture_body(cargo))).status_code == 401


async def test_rate_limit_is_twenty_per_minute(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _customer(env, c)
        cargo = await _cargo(c, auth)
        cheap = _furniture_body(cargo, promo_code="X")  # refused after the limit check
        codes = [
            (await c.post("/v1/quotes", headers=auth, json=cheap)).status_code for _ in range(21)
        ]
    assert codes[:20] == [422] * 20
    assert codes[20] == 429


async def test_production_refuses_placeholder_prices(env: AuthEnv) -> None:
    """TC-PRC-006 / ADR-017: the seeded rule set is a placeholder, so production says no."""
    async with env.client() as c:
        auth = await _customer(env, c)
        cargo = await _cargo(c, auth)
        r = await c.get("/v1/customer/profile", headers=auth)
        customer_id = uuid.UUID(r.json()["user_id"])
    body = QuoteIn.model_validate(_furniture_body(cargo))
    async with env.app.state.session_factory() as session:
        with pytest.raises(AppError) as exc:
            await create_quotes(session, customer_id, body, production=True)
    assert (exc.value.status, exc.value.code) == (503, "PRICING_NOT_APPROVED")
    count = await env.db.fetchval("SELECT count(*) FROM quotes WHERE customer_id = $1", customer_id)
    assert count == 0
