"""Catalog settings (M3.4): FR-ADM-CFG-02/03/07/08, TC-ADM-045/047/048.

Created rows use unique codes and are removed afterwards; changes to seeded rows are put back.
"""

import os
import uuid
from collections.abc import AsyncIterator

import asyncpg
import httpx
import pytest

from tests.integration.test_driver_onboarding import ADDIS_ABABA, _sign_in
from tests.integration.test_driver_review import Env, Staff, _staff
from tests.integration.test_driver_review import env as env

pytestmark = pytest.mark.integration


@pytest.fixture
async def created() -> AsyncIterator[list[str]]:
    """Codes of rows a test creates; removed with the migrator role afterwards."""
    codes: list[str] = []
    yield codes
    db = await asyncpg.connect(
        os.environ["MIGRATOR_DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://", 1)
    )
    try:
        for sql in (
            "DELETE FROM city_vehicle_categories WHERE vehicle_category_id IN "
            "(SELECT id FROM vehicle_categories WHERE code = ANY($1))",
            "DELETE FROM vehicle_category_cargo_rules WHERE vehicle_category_id IN "
            "(SELECT id FROM vehicle_categories WHERE code = ANY($1)) OR cargo_category_id IN "
            "(SELECT id FROM cargo_categories WHERE code = ANY($1))",
            "DELETE FROM city_service_types WHERE service_type_id IN "
            "(SELECT id FROM service_types WHERE code = ANY($1))",
            "DELETE FROM vehicle_categories WHERE code = ANY($1)",
            "DELETE FROM service_types WHERE code = ANY($1)",
            "DELETE FROM cargo_categories WHERE code = ANY($1)",
        ):
            await db.execute(sql, codes)
    finally:
        await db.close()


def _code(prefix: str, created: list[str]) -> str:
    code = f"{prefix}_{uuid.uuid4().hex[:8].upper()}"
    created.append(code)
    return code


def _van(code: str, **overrides: object) -> dict[str, object]:
    return {
        "code": code,
        "vehicle_class": "TRUCK_SMALL",
        "cargo_space_type": "CLOSED_BOX",
        "name_en": "Test van",
        "name_am": "የሙከራ ቫን",
        "max_weight_kg": 1500,
        "max_volume_m3": "6.5",
        "max_length_cm": 300,
        "max_width_cm": 170,
        "max_height_cm": 140,
        "required_documents": ["LIBRE", "INSURANCE", "INSPECTION"],
        "required_photos": ["FRONT", "BACK", "CARGO_AREA"],
        "cities": {ADDIS_ABABA: True},
        "reason": "Integration test",
        **overrides,
    }


async def _customer_categories(c: httpx.AsyncClient, auth: dict[str, str]) -> dict[str, list[str]]:
    r = await c.get(f"/v1/catalog/vehicle-categories?city_id={ADDIS_ABABA}", headers=auth)
    assert r.status_code == 200, r.text
    return {i["code"]: i["allowed_cargo_categories"] for i in r.json()["items"]}


async def test_vehicle_categories(env: Env, created: list[str]) -> None:
    """TC-ADM-045."""
    async with env.auth.client() as c:
        manager = await _staff(env, c, "OPERATIONS_MANAGER")
        customer = await _sign_in(env.auth, c, "CUSTOMER")
        code = _code("IT_VAN", created)
        r = await manager.post("/vehicle-categories", _van(code, max_load_height_cm=100))
        assert r.json()["errors"][0]["field"] == "max_load_height_cm"
        r = await manager.post("/vehicle-categories", _van(code))
        assert r.status_code == 201, r.text
        van = r.json()
        assert van["cities"] == {ADDIS_ABABA: True}
        r = await manager.post("/vehicle-categories", _van(code))
        assert r.json()["errors"][0]["code"] == "taken"

        # Visible to customers, carrying nothing until the fit matrix allows it (rule F1).
        assert (await _customer_categories(c, customer))[code] == []

        r = await c.patch(
            f"/v1/admin/vehicle-categories/{van['id']}",
            json={"name_am": "ቫን", "cities": {ADDIS_ABABA: False}, "reason": "Pause"},
            headers=manager.h,
        )
        assert r.status_code == 200, r.text
        assert (r.json()["name_am"], r.json()["cities"]) == ("ቫን", {ADDIS_ABABA: False})
        assert code not in await _customer_categories(c, customer)
        r = await c.patch(
            f"/v1/admin/vehicle-categories/{van['id']}", json={"max_weight_kg": None},
            headers=manager.h,
        )  # fmt: skip
        assert r.status_code == 422

    audit = await env.auth.db.fetch(
        "SELECT action FROM audit_logs WHERE entity_id = $1 ORDER BY occurred_at", van["id"]
    )
    assert [a["action"] for a in audit] == [
        "catalog.vehicle_category_created", "catalog.vehicle_category_updated",
    ]  # fmt: skip


async def test_fit_matrix(env: Env, created: list[str]) -> None:
    """TC-ADM-048."""
    async with env.auth.client() as c:
        manager = await _staff(env, c, "OPERATIONS_MANAGER")
        customer = await _sign_in(env.auth, c, "CUSTOMER")
        original = (await manager.get("/fit-matrix")).json()
        assert "PROHIBITED" not in original["cargo_categories"]
        assert "GROCERIES" in original["allowed"]["PICKUP"]

        changed = {k: list(v) for k, v in original["allowed"].items()}
        changed["PICKUP"].remove("GROCERIES")
        r = await c.put("/v1/admin/fit-matrix", json={"allowed": changed}, headers=manager.h)
        assert r.status_code == 422  # a reason is required
        try:
            r = await c.put(
                "/v1/admin/fit-matrix",
                json={"allowed": changed, "reason": "Pickups not for groceries (test)"},
                headers=manager.h,
            )
            assert r.status_code == 200, r.text
            assert "GROCERIES" not in r.json()["allowed"]["PICKUP"]
            assert "GROCERIES" not in (await _customer_categories(c, customer))["PICKUP"]

            prohibited = _code("IT_BANNED", created)
            r = await manager.post(
                "/cargo-categories",
                {"code": prohibited, "name_en": "Banned", "name_am": "የተከለከለ",
                 "is_prohibited": True},
            )  # fmt: skip
            assert r.status_code == 201, r.text
            r = await c.put(
                "/v1/admin/fit-matrix",
                json={"allowed": changed | {"PICKUP": [prohibited]}, "reason": "Test"},
                headers=manager.h,
            )
            assert r.json()["errors"][0]["code"] == "not_bookable"
            r = await c.put(
                "/v1/admin/fit-matrix",
                json={"allowed": {"NO_SUCH": []}, "reason": "Test"},
                headers=manager.h,
            )
            assert r.json()["errors"][0]["code"] == "unknown_vehicle_category"
        finally:
            r = await c.put(
                "/v1/admin/fit-matrix",
                json={"allowed": original["allowed"], "reason": "Restore after test"},
                headers=manager.h,
            )
            assert r.status_code == 200, r.text
        assert r.json()["allowed"] == original["allowed"]

    audit = await env.auth.db.fetch(
        "SELECT reason, after_state FROM audit_logs WHERE action = 'catalog.fit_matrix_updated' "
        "ORDER BY occurred_at DESC LIMIT 2"
    )
    assert [a["reason"] for a in audit] == [
        "Restore after test", "Pickups not for groceries (test)",
    ]  # fmt: skip


async def test_service_types_and_scope(env: Env, created: list[str]) -> None:
    """TC-ADM-047 and city-scoped grants."""
    async with env.auth.client() as c:
        manager = await _staff(env, c, "OPERATIONS_MANAGER")
        code = _code("IT_SERVICE", created)
        body = {"code": code, "name_en": "Test", "name_am": "ሙከራ",
                "default_cargo_category_codes": ["NO_SUCH"]}  # fmt: skip
        r = await manager.post("/service-types", body)
        assert r.json()["errors"][0]["field"] == "default_cargo_category_codes"
        r = await manager.post("/service-types", body | {"default_cargo_category_codes": [],
                                                           "size_presets": ["HUGE"]})  # fmt: skip
        assert r.status_code == 422
        r = await manager.post(
            "/service-types",
            body | {
                "default_cargo_category_codes": ["DOCUMENTS"],
                "size_presets": ["ENVELOPE"],
                "stuck_alert_minutes": {"LOADING": 45},
                "cities": {ADDIS_ABABA: True},
            },
        )  # fmt: skip
        assert r.status_code == 201, r.text
        service_id = r.json()["id"]

        scoped = await _staff(env, c, "OPERATIONS_MANAGER", uuid.UUID(ADDIS_ABABA))
        r = await c.patch(
            f"/v1/admin/service-types/{service_id}",
            json={"cities": {ADDIS_ABABA: False}, "reason": "Pause in Addis"},
            headers=scoped.h,
        )
        assert r.status_code == 200, r.text
        assert r.json()["cities"] == {ADDIS_ABABA: False}
        r = await c.patch(
            f"/v1/admin/service-types/{service_id}", json={"name_en": "Renamed"}, headers=scoped.h
        )
        assert r.status_code == 403
        cargo = {"code": _code("IT_SCOPED", created), "name_en": "X", "name_am": "ሙከራ"}
        assert (await scoped.post("/cargo-categories", cargo)).status_code == 403

        officer = await _staff(env, c, "VERIFICATION_OFFICER")  # no config.catalog
        assert (await officer.get("/fit-matrix")).status_code == 403
        assert (await officer.get("/service-types")).status_code == 403


async def test_cargo_categories(env: Env, created: list[str]) -> None:
    async with env.auth.client() as c:
        manager: Staff = await _staff(env, c, "OPERATIONS_MANAGER")
        code = _code("IT_CARGO", created)
        r = await manager.post(
            "/cargo-categories",
            {"code": code, "name_en": "Test cargo", "name_am": "ሙከራ", "surcharge_bps": 20_000},
        )
        assert r.status_code == 422
        r = await manager.post(
            "/cargo-categories", {"code": code, "name_en": "Test cargo", "name_am": "ሙከራ"}
        )
        assert r.status_code == 201, r.text
        r = await c.patch(
            f"/v1/admin/cargo-categories/{r.json()['id']}",
            json={"requires_photo": True, "description_en": None},
            headers=manager.h,
        )
        assert r.status_code == 200, r.text
        assert r.json()["requires_photo"] is True
        listed = (await manager.get("/cargo-categories")).json()["items"]
        assert any(i["code"] == code for i in listed)
