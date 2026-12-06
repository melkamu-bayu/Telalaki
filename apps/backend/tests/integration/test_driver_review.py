"""Staff review of drivers and vehicles (M3.4): FR-ADM-DRV-01…03, FR-ADM-VEH-01,
TC-ADM-011…016, TC-DRV-008. Real uploads, real admin sign-in with MFA."""

import datetime as dt
import os
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass

import asyncpg
import httpx
import pytest

from telalaki.core.config import Settings
from telalaki.core.security.breached_passwords import Sha1SetChecker
from telalaki.core.security.field_encryption import LocalAesGcmEncryptor
from telalaki.entrypoints.api import mount_admin
from telalaki.modules.admin.deps import AdminStatic
from telalaki.modules.drivers.api import end_due_suspensions
from telalaki.modules.media.api import build_media_static
from tests.integration.admin_helpers import AdminEnv, CapturingEmail
from tests.integration.admin_helpers import cleanup as admin_cleanup
from tests.integration.auth_helpers import AuthEnv, make_auth_env, remove_ledger_rows
from tests.integration.test_admin_auth import _enrol, _login
from tests.integration.test_driver_onboarding import (
    NEXT_YEAR,
    Driver,
    _complete_application,
    _new_driver,
    _pickup,
)

pytestmark = pytest.mark.integration


@dataclass
class Env:
    auth: AuthEnv
    admin: AdminEnv


@pytest.fixture
async def env() -> AsyncIterator[Env]:
    async for auth in make_auth_env():
        app = auth.app
        static = build_media_static(Settings())  # type: ignore[call-arg]
        assert static.storage is not None
        await static.storage.ensure_bucket()
        app.state.media_static = static
        app.state.admin_static = AdminStatic(
            encryptor=LocalAesGcmEncryptor(os.urandom(32)),
            email=CapturingEmail(),
            breached=Sha1SetChecker.local_stand_in(),
            recovery_pepper=os.urandom(32),
            admin_web_base_url="https://admin.test",
        )
        mount_admin(app)
        admin = AdminEnv(app, app.state.admin_static.email, auth.db, [])
        try:
            yield Env(auth, admin)
        finally:
            # Ledger rows name the admins who made them: remove the test's money first.
            users = [
                r["id"]
                for r in await auth.db.fetch(
                    "SELECT id FROM users WHERE phone_e164 = ANY($1)", auth.phones
                )
            ]
            await remove_ledger_rows([], users)
            ids = [
                r["id"]
                for r in await auth.db.fetch(
                    "SELECT id FROM admin_users WHERE email = ANY($1)", admin.emails
                )
            ]
            for sql in (
                "UPDATE drivers SET approved_by = NULL WHERE approved_by = ANY($1)",
                "UPDATE vehicles SET approved_by = NULL WHERE approved_by = ANY($1)",
                "UPDATE driver_documents SET reviewed_by = NULL WHERE reviewed_by = ANY($1)",
                "UPDATE vehicle_documents SET reviewed_by = NULL WHERE reviewed_by = ANY($1)",
                "UPDATE support_tickets SET assignee_id = NULL WHERE assignee_id = ANY($1)",
                "DELETE FROM ledger_adjustments"
                " WHERE requested_by = ANY($1) OR decided_by = ANY($1)",
                "UPDATE payout_batches SET created_by = NULL WHERE created_by = ANY($1)",
                "UPDATE payout_batches SET approved_by = NULL WHERE approved_by = ANY($1)",
                "UPDATE payout_batches SET executed_by = NULL WHERE executed_by = ANY($1)",
                "UPDATE payouts SET recorded_by = NULL WHERE recorded_by = ANY($1)",
                "UPDATE trip_proofs SET override_by = NULL WHERE override_by = ANY($1)",
                "UPDATE trips SET fit_override_by = NULL WHERE fit_override_by = ANY($1)",
            ):
                await auth.db.execute(sql, ids)
            await admin_cleanup(auth.db, admin.emails)


class Staff:
    def __init__(self, c: httpx.AsyncClient, token: str) -> None:
        self.c, self.h = c, {"Authorization": f"Bearer {token}"}

    async def get(self, path: str, **params: str | int) -> httpx.Response:
        return await self.c.get(f"/v1/admin{path}", params=params, headers=self.h)

    async def post(self, path: str, body: object | None = None) -> httpx.Response:
        return await self.c.post(f"/v1/admin{path}", json=body, headers=self.h)

    async def post_i(
        self, path: str, body: object | None = None, key: str | None = None
    ) -> httpx.Response:
        """POST with an Idempotency-Key (a new one unless given)."""
        headers = self.h | {"Idempotency-Key": key or str(uuid.uuid4())}
        return await self.c.post(f"/v1/admin{path}", json=body, headers=headers)


async def _staff(env: Env, c: httpx.AsyncClient, role: str, city: uuid.UUID | None = None) -> Staff:
    admin = await _enrol(env.admin, c, role, city)
    return Staff(c, await _login(env.admin, c, admin))


async def _submitted(env: Env, c: httpx.AsyncClient) -> tuple[Driver, str, str]:
    d = await _new_driver(env.auth, c)
    vehicle_id = await _complete_application(d)
    assert (await d.send("POST", "/application/submit")).status_code == 200
    driver_id = await env.auth.db.fetchval(
        "SELECT driver_id FROM vehicles WHERE id = $1", uuid.UUID(vehicle_id)
    )
    return d, str(driver_id), vehicle_id


async def _approve_everything(officer: Staff, driver_id: str, vehicle_id: str) -> None:
    detail = (await officer.get(f"/drivers/{driver_id}")).json()
    for doc in detail["documents"]:
        if doc["status"] == "PENDING":
            r = await officer.post(
                f"/drivers/{driver_id}/documents/{doc['id']}/review", {"decision": "APPROVE"}
            )
            assert r.status_code == 200, r.text
    for doc in detail["vehicles"][0]["review_documents"]:
        if doc["status"] == "PENDING":
            r = await officer.post(
                f"/vehicles/{vehicle_id}/documents/{doc['id']}/review", {"decision": "APPROVE"}
            )
            assert r.status_code == 200, r.text
    r = await officer.post(f"/vehicles/{vehicle_id}/review", {"decision": "APPROVE"})
    assert r.status_code == 200, r.text


async def test_application_review_end_to_end(env: Env) -> None:
    """TC-ADM-011, TC-ADM-012, TC-ADM-013, TC-DRV-008."""
    async with env.auth.client() as c:
        d, driver_id, vehicle_id = await _submitted(env, c)
        officer = await _staff(env, c, "VERIFICATION_OFFICER")

        queue = (await officer.get("/drivers", status="PENDING_REVIEW", limit=100)).json()
        row = next(i for i in queue["items"] if i["id"] == driver_id)
        assert "*" in row["phone_masked"]
        submitted = dt.datetime.fromisoformat(row["submitted_at"])
        assert dt.datetime.fromisoformat(row["sla_due_at"]) - submitted == dt.timedelta(hours=48)

        detail = (await officer.get(f"/drivers/{driver_id}")).json()
        assert detail["can_approve"] is False
        assert detail["restricted_hidden"] is False
        assert detail["selfie"]["url"].startswith("http")
        by_type = {doc["doc_type"]: doc for doc in detail["documents"]}
        assert set(by_type["NATIONAL_ID"]["files"]) == {"FRONT", "BACK"}
        assert by_type["NATIONAL_ID"]["files"]["FRONT"]["url"].startswith("http")
        assert len(detail["vehicles"][0]["review_photos"]) == 5
        assert (
            await env.auth.db.fetchval(
                "SELECT count(*) FROM audit_logs WHERE entity_id = $1 "
                "AND action = 'driver.restricted_data_viewed'",
                driver_id,
            )
            == 1
        )

        r = await officer.post(f"/drivers/{driver_id}/approve")
        assert r.status_code == 409  # TC-ADM-012
        assert {e["field"] for e in r.json()["errors"]} == {
            "IDENTITY", "DRIVING_LICENCE", "VEHICLE",
        }  # fmt: skip

        # TC-ADM-011: approve the ID, reject the licence as blurry, send it back.
        r = await officer.post(
            f"/drivers/{driver_id}/documents/{by_type['NATIONAL_ID']['id']}/review",
            {"decision": "APPROVE"},
        )
        assert r.json()["status"] == "APPROVED"
        r = await officer.post(f"/drivers/{driver_id}/request-changes", {})
        assert r.json()["code"] == "NOTHING_REJECTED"
        r = await officer.post(
            f"/drivers/{driver_id}/documents/{by_type['DRIVING_LICENCE']['id']}/review",
            {"decision": "REJECT"},
        )
        assert r.status_code == 422  # a reason code is required
        r = await officer.post(
            f"/drivers/{driver_id}/documents/{by_type['DRIVING_LICENCE']['id']}/review",
            {"decision": "REJECT", "reason_code": "BLURRY_IMAGE", "note": "Retake in daylight."},
        )
        assert r.json()["status"] == "REJECTED"
        r = await officer.post(
            f"/drivers/{driver_id}/request-changes", {"note": "Please retake the licence."}
        )
        assert r.status_code == 204, r.text

        mine = (await d.get("/onboarding")).json()
        assert mine["status"] == "CHANGES_REQUESTED"
        licence = next(i for i in mine["items"] if i["key"] == "DRIVING_LICENCE")
        assert (licence["status"], licence["rejection_code"]) == ("REJECTED", "BLURRY_IMAGE")
        assert licence["rejection_note"] == "Retake in daylight."
        r = await d.send(
            "POST",
            "/documents",
            {
                "doc_type": "DRIVING_LICENCE",
                "front_file_id": await d.upload("DRIVER_DOCUMENT"),
                "back_file_id": await d.upload("DRIVER_DOCUMENT"),
                "document_number": "AA-123456",
                "licence_class": "4",
                "expires_on": NEXT_YEAR,
            },
        )
        assert r.status_code == 201, r.text
        assert (await d.send("POST", "/application/submit")).status_code == 200

        await _approve_everything(officer, driver_id, vehicle_id)
        r = await officer.post(f"/drivers/{driver_id}/approve")
        assert r.status_code == 204, r.text

        assert (await d.get("/profile")).json()["status"] == "ACTIVE"  # TC-DRV-008
        detail = (await officer.get(f"/drivers/{driver_id}")).json()
    assert detail["active_vehicle_id"] == vehicle_id
    assert [h["to_status"] for h in reversed(detail["history"])] == [
        "PENDING_REVIEW", "CHANGES_REQUESTED", "PENDING_REVIEW", "ACTIVE",
    ]  # fmt: skip
    events = await env.auth.db.fetch(
        "SELECT event_type FROM outbox_events WHERE aggregate_id = $1 ORDER BY created_at",
        uuid.UUID(driver_id),
    )
    assert [e["event_type"] for e in events][-1] == "driver.approved"


async def test_permissions_and_restricted_data(env: Env) -> None:
    async with env.auth.client() as c:
        _, driver_id, vehicle_id = await _submitted(env, c)
        support = await _staff(env, c, "SUPPORT_AGENT")
        assert (await support.get(f"/drivers/{driver_id}")).status_code == 200
        r = await support.post(f"/drivers/{driver_id}/approve")
        assert r.status_code == 403
        r = await support.post(f"/vehicles/{vehicle_id}/review", {"decision": "APPROVE"})
        assert r.status_code == 403

        manager = await _staff(env, c, "OPERATIONS_MANAGER")  # no pii.view_restricted
        detail = (await manager.get(f"/drivers/{driver_id}")).json()
        assert detail["restricted_hidden"] is True
        by_type = {doc["doc_type"]: doc for doc in detail["documents"]}
        assert by_type["NATIONAL_ID"]["files"] == {"FRONT": None, "BACK": None}
        assert by_type["DRIVING_LICENCE"]["files"]["FRONT"] is not None

        r = await manager.get(f"/drivers/{uuid.uuid4()}")
        assert r.status_code == 404


async def test_city_scope(env: Env) -> None:
    migrator = await asyncpg.connect(
        os.environ["MIGRATOR_DATABASE_URL"].replace("postgresql+asyncpg://", "postgresql://", 1)
    )
    other_city = uuid.uuid4()
    await migrator.execute(
        "INSERT INTO cities (id, country_code, name_en, name_am, center) "
        "VALUES ($1, 'ET', $2, 'ሙከራ', ST_GeogFromText('POINT(39.47 13.49)'))",
        other_city,
        f"Test city {other_city.hex[:8]}",
    )
    try:
        async with env.auth.client() as c:
            _, driver_id, vehicle_id = await _submitted(env, c)
            elsewhere = await _staff(env, c, "VERIFICATION_OFFICER", other_city)
            assert (await elsewhere.get(f"/drivers/{driver_id}")).status_code == 404
            assert (await elsewhere.get(f"/vehicles/{vehicle_id}")).status_code == 404
            r = await elsewhere.post(f"/drivers/{driver_id}/approve")
            assert r.status_code == 404
            listed = (await elsewhere.get("/drivers", status="PENDING_REVIEW")).json()
            assert all(i["id"] != driver_id for i in listed["items"])
            vehicles = (await elsewhere.get("/vehicles", driver_id=driver_id)).json()
            assert vehicles == {"items": [], "total": 0}
    finally:
        await migrator.execute("DELETE FROM admin_user_roles WHERE city_id = $1", other_city)
        await migrator.execute("DELETE FROM cities WHERE id = $1", other_city)
        await migrator.close()


async def test_vehicle_review_rules(env: Env) -> None:
    """DOC-15 §4, TC-ADM-016."""
    async with env.auth.client() as c:
        d, driver_id, vehicle_id = await _submitted(env, c)
        officer = await _staff(env, c, "VERIFICATION_OFFICER")
        r = await officer.post(f"/vehicles/{vehicle_id}/review", {"decision": "APPROVE"})
        assert r.status_code == 409
        assert r.json()["code"] == "VEHICLE_NOT_READY"
        assert {e["field"] for e in r.json()["errors"]} == {
            "VEHICLE_DOCUMENT:LIBRE", "VEHICLE_DOCUMENT:INSURANCE", "VEHICLE_DOCUMENT:INSPECTION",
        }  # fmt: skip

        detail = (await officer.get(f"/vehicles/{vehicle_id}")).json()
        docs = {doc["doc_type"]: doc["id"] for doc in detail["review_documents"]}
        soon = (dt.date.today() + dt.timedelta(days=10)).isoformat()
        for doc_type, doc_id in docs.items():
            body = {"decision": "APPROVE"}
            if doc_type == "INSURANCE":
                body["expires_on"] = soon  # officer corrects the date read from the image
            r = await officer.post(f"/vehicles/{vehicle_id}/documents/{doc_id}/review", body)
            assert r.status_code == 200, r.text
        r = await officer.post(f"/vehicles/{vehicle_id}/documents/{docs['LIBRE']}/review",
                               {"decision": "APPROVE"})  # fmt: skip
        assert r.json()["code"] == "ALREADY_REVIEWED"

        r = await officer.post(f"/vehicles/{vehicle_id}/review", {"decision": "APPROVE"})
        assert [e["field"] for e in r.json()["errors"]] == [
            "VEHICLE_DOCUMENT:INSURANCE:EXPIRES_WITHIN_30_DAYS"
        ]
        r = await officer.post(
            f"/vehicles/{vehicle_id}/review", {"decision": "APPROVE", "capacity_kg": 5000}
        )
        assert r.json()["errors"][0]["code"] == "above_category_maximum"

        r = await officer.post(
            f"/vehicles/{vehicle_id}/review",
            {"decision": "REJECT", "reason_code": "MISMATCH", "note": "Plate differs from libre."},
        )
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "REJECTED"
        assert (r.json()["reason_code"], r.json()["reason_note"]) == (
            "MISMATCH", "Plate differs from libre.",
        )  # fmt: skip
        mine = (await d.get("/onboarding")).json()
        vehicle = next(i for i in mine["items"] if i["key"] == "VEHICLE")
        assert (vehicle["status"], vehicle["rejection_code"]) == ("REJECTED", "MISMATCH")

        listed = (await officer.get("/vehicles", driver_id=driver_id)).json()
        assert listed["total"] == 1
        assert listed["items"][0]["status"] == "REJECTED"


async def test_suspend_reactivate_deactivate(env: Env) -> None:
    """FR-ADM-DRV-03, TC-ADM-015."""
    async with env.auth.client() as c:
        d, driver_id, vehicle_id = await _submitted(env, c)
        officer = await _staff(env, c, "VERIFICATION_OFFICER")
        await _approve_everything(officer, driver_id, vehicle_id)
        assert (await officer.post(f"/drivers/{driver_id}/approve")).status_code == 204

        manager = await _staff(env, c, "OPERATIONS_MANAGER")
        past = (dt.datetime.now(dt.UTC) - dt.timedelta(hours=1)).isoformat()
        r = await manager.post(f"/drivers/{driver_id}/suspend", {"reason": "Test", "until": past})
        assert r.status_code == 422
        until = dt.datetime.now(dt.UTC) + dt.timedelta(hours=2)
        r = await manager.post(
            f"/drivers/{driver_id}/suspend",
            {"reason": "Customer complaint under investigation", "until": until.isoformat()},
        )
        assert r.status_code == 204, r.text
        assert (await d.get("/profile")).json()["status"] == "SUSPENDED"
        r = await manager.post(f"/drivers/{driver_id}/suspend", {"reason": "Again"})
        assert r.json()["code"] == "INVALID_DRIVER_STATUS"

        async with env.auth.app.state.session_factory() as session:
            ended = await end_due_suspensions(session, until + dt.timedelta(minutes=1))
        assert ended >= 1
        assert (await d.get("/profile")).json()["status"] == "ACTIVE"

        r = await manager.post(f"/drivers/{driver_id}/suspend", {"reason": "Indefinite"})
        assert r.status_code == 204
        r = await manager.post(f"/drivers/{driver_id}/reactivate", {"reason": "Resolved"})
        assert r.status_code == 204
        r = await manager.post(f"/drivers/{driver_id}/deactivate", {"reason": "Fraud confirmed"})
        assert r.status_code == 204
        assert (await d.get("/profile")).json()["status"] == "DEACTIVATED"
        vehicle = (await manager.get(f"/vehicles/{vehicle_id}")).json()
        assert vehicle["status"] == "RETIRED"

        # The retired vehicle no longer holds its plate.
        other = await _new_driver(env.auth, c)
        plate = {k: vehicle[k] for k in ("plate_region", "plate_code", "plate_number")}
        r = await other.send("POST", "/vehicles", _pickup(**plate))
        assert r.status_code == 201, r.text

    history = await env.auth.db.fetch(
        "SELECT to_status, actor_type FROM driver_status_history WHERE driver_id = $1 "
        "ORDER BY created_at",
        uuid.UUID(driver_id),
    )
    assert [(h["to_status"], h["actor_type"]) for h in history][-5:] == [
        ("SUSPENDED", "ADMIN"), ("ACTIVE", "SYSTEM"), ("SUSPENDED", "ADMIN"),
        ("ACTIVE", "ADMIN"), ("DEACTIVATED", "ADMIN"),
    ]  # fmt: skip


async def test_reject_application_frees_the_plate(env: Env) -> None:
    async with env.auth.client() as c:
        d, driver_id, vehicle_id = await _submitted(env, c)
        officer = await _staff(env, c, "VERIFICATION_OFFICER")
        r = await officer.post(f"/drivers/{driver_id}/reject", {"reason_code": "SUSPECTED_FRAUD"})
        assert r.status_code == 204, r.text
        mine = (await d.get("/onboarding")).json()
        assert (mine["status"], mine["status_reason"]) == ("REJECTED", "SUSPECTED_FRAUD")
        vehicle = (await officer.get(f"/vehicles/{vehicle_id}")).json()
        assert vehicle["status"] == "REJECTED"
        r = await officer.post(f"/drivers/{driver_id}/approve")
        assert r.json()["code"] == "INVALID_DRIVER_STATUS"
