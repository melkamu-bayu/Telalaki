"""Catalog reads against PostgreSQL/PostGIS with the seed of migration 0007 (M3.1).

API-015, API-016, API-017, API-029. The test environment is not production, so the
legally gated categories and the approximate development service area are present.
"""

import uuid
from collections.abc import AsyncIterator

import httpx
import pytest

from tests.integration.auth_helpers import AuthEnv, make_auth_env

pytestmark = pytest.mark.integration
ADDIS_ABABA = "01a24767-e9ef-72dd-8284-95d23f8c37f2"


@pytest.fixture
async def env() -> AsyncIterator[AuthEnv]:
    async for e in make_auth_env():
        yield e


async def _signed_in(env: AuthEnv, c: httpx.AsyncClient, app: str = "CUSTOMER") -> dict[str, str]:
    phone = env.phone()
    r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": app})
    assert r.status_code == 202, r.text
    device = {"install_id": f"inst-{uuid.uuid4()}", "platform": "ANDROID", "app_version": "1.0.0"}
    r = await c.post(
        "/v1/auth/otp/verify",
        json={
            "challenge_id": r.json()["challenge_id"],
            "code": env.sms.last_code(phone),
            "device": device,
        },
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.parametrize(
    "path",
    [
        "/v1/catalog/cargo-categories",
        f"/v1/catalog/service-types?city_id={ADDIS_ABABA}",
        f"/v1/catalog/vehicle-categories?city_id={ADDIS_ABABA}",
        "/v1/catalog/service-areas/check?lat=9.01&lng=38.76",
    ],
)
async def test_catalog_requires_sign_in(env: AuthEnv, path: str) -> None:
    async with env.client() as c:
        r = await c.get(path)
    assert r.status_code == 401


async def test_vehicle_categories_for_drivers(env: AuthEnv) -> None:
    """API-015: capacity guide, onboarding requirements and fit matrix (DS-08, CS-09)."""
    async with env.client() as c:
        auth = await _signed_in(env, c, "DRIVER")
        r = await c.get(f"/v1/catalog/vehicle-categories?city_id={ADDIS_ABABA}", headers=auth)
    assert r.status_code == 200, r.text
    assert r.headers["cache-control"] == "private, max-age=300"
    items = {v["code"]: v for v in r.json()["items"]}
    # Trucks are seeded inactive; the gated categories are active outside production.
    assert list(items) == ["MOTORCYCLE", "SEDAN", "SUV_WAGON", "CARGO_THREE_WHEELER", "PICKUP"]
    pickup = items["PICKUP"]
    assert pickup["max_weight_kg"] == 1000
    assert pickup["max_volume_m3"] == 3.5
    assert pickup["max_load_height_cm"] == 180
    assert pickup["required_documents"] == ["LIBRE", "INSURANCE", "INSPECTION"]
    assert "CARGO_AREA" in pickup["required_photos"]
    assert "CONSTRUCTION_MATERIALS" in pickup["allowed_cargo_categories"]
    moto = items["MOTORCYCLE"]
    assert moto["required_photos"] == ["FRONT", "BACK", "CARRIER_BOX"]
    assert set(moto["allowed_cargo_categories"]) == {
        "DOCUMENTS", "SMALL_PARCEL", "GROCERIES", "RETAIL_GOODS", "SMALL_ELECTRONICS",
    }  # fmt: skip
    assert "HAZARDOUS" not in pickup["allowed_cargo_categories"]


async def test_city_activation_is_respected(env: AuthEnv) -> None:
    await env.db.execute(
        "UPDATE city_vehicle_categories SET is_active = false WHERE city_id = $1 AND "
        "vehicle_category_id = (SELECT id FROM vehicle_categories WHERE code = 'SEDAN')",
        uuid.UUID(ADDIS_ABABA),
    )
    try:
        async with env.client() as c:
            auth = await _signed_in(env, c)
            r = await c.get(f"/v1/catalog/vehicle-categories?city_id={ADDIS_ABABA}", headers=auth)
        assert "SEDAN" not in [v["code"] for v in r.json()["items"]]
    finally:
        await env.db.execute(
            "UPDATE city_vehicle_categories SET is_active = true WHERE city_id = $1 AND "
            "vehicle_category_id = (SELECT id FROM vehicle_categories WHERE code = 'SEDAN')",
            uuid.UUID(ADDIS_ABABA),
        )


async def test_unknown_city(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _signed_in(env, c)
        r = await c.get(f"/v1/catalog/service-types?city_id={uuid.uuid4()}", headers=auth)
        bad = await c.get("/v1/catalog/vehicle-categories?city_id=nope", headers=auth)
    assert r.status_code == 422
    assert r.json()["errors"][0] == {
        "field": "city_id", "code": "unknown_city", "message": "Unknown city.",
    }  # fmt: skip
    assert bad.status_code == 422


async def test_cargo_categories(env: AuthEnv) -> None:
    """API-016: flags for dimensions and photos; prohibited goods listed for education."""
    async with env.client() as c:
        auth = await _signed_in(env, c)
        r = await c.get("/v1/catalog/cargo-categories", headers=auth)
    items = {x["code"]: x for x in r.json()["items"]}
    assert items["FURNITURE"]["requires_photo"]
    assert items["FURNITURE"]["requires_dimensions"]
    assert items["HOUSEHOLD_ITEMS"]["requires_dimensions"]
    assert not items["DOCUMENTS"]["requires_photo"]
    assert items["WEAPONS"]["is_prohibited"]
    assert items["FURNITURE"]["name_am"] == "ፈርኒቸር"
    assert "surcharge_bps" not in items["FURNITURE"]  # pricing detail stays server side


async def test_service_types(env: AuthEnv) -> None:
    """API-029: service tiles with defaults and size presets (CS-30, CS-08)."""
    async with env.client() as c:
        auth = await _signed_in(env, c)
        r = await c.get(f"/v1/catalog/service-types?city_id={ADDIS_ABABA}", headers=auth)
    body = r.json()
    assert body["city_id"] == ADDIS_ABABA
    items = {s["code"]: s for s in body["items"]}
    assert list(items)[:2] == ["EXPRESS", "SHOPPING"]
    express = items["EXPRESS"]
    assert express["has_loading_step"] is False
    assert express["offers_helpers"] is False
    assert express["default_cargo_categories"] == ["DOCUMENTS", "SMALL_PARCEL"]
    assert express["size_presets"][0] == {
        "code": "ENVELOPE", "length_cm": 35, "width_cm": 25, "height_cm": 2, "max_weight_g": 500,
    }  # fmt: skip
    assert items["FURNITURE"]["offers_helpers"] is True
    assert items["FURNITURE"]["size_presets"] == []


@pytest.mark.parametrize(
    ("lat", "lng", "inside"),
    [
        (9.0108, 38.7613, True),  # Meskel Square
        (8.98, 38.80, True),  # Bole
        (8.54, 39.27, False),  # Adama
        (51.5, -0.12, False),
    ],
)
async def test_service_area_check(env: AuthEnv, lat: float, lng: float, inside: bool) -> None:
    """API-017 (FR-CUS-04) with the approximate development boundary."""
    async with env.client() as c:
        auth = await _signed_in(env, c)
        r = await c.get(f"/v1/catalog/service-areas/check?lat={lat}&lng={lng}", headers=auth)
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["inside"] is inside
    assert body["city_id"] == (ADDIS_ABABA if inside else None)
    assert r.headers["cache-control"] == "no-store"


async def test_service_area_check_validates_coordinates(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _signed_in(env, c)
        r = await c.get("/v1/catalog/service-areas/check?lat=91&lng=38", headers=auth)
    assert r.status_code == 422
