"""Driver onboarding end to end (M3.3): selfie, documents, vehicle, photos, checklist, submit.

FR-DRV-01…04, DOC-15 §2, TC-DRV-001/004/005/006, API-062…071. Uses real uploads through
SeaweedFS and ClamAV like a phone would.
"""

import datetime as dt
import hashlib
import io
import uuid
from collections.abc import AsyncIterator

import httpx
import pytest
from PIL import Image

from telalaki.core.config import Settings
from telalaki.modules.media.api import build_media_static
from tests.integration.auth_helpers import AuthEnv, make_auth_env

pytestmark = pytest.mark.integration
ADDIS_ABABA = "01a24767-e9ef-72dd-8284-95d23f8c37f2"
NEXT_YEAR = (dt.date.today() + dt.timedelta(days=365)).isoformat()
PICKUP_PHOTOS = ["FRONT", "BACK", "LEFT", "RIGHT", "CARGO_AREA"]


@pytest.fixture
async def env() -> AsyncIterator[AuthEnv]:
    async for e in make_auth_env():
        static = build_media_static(Settings())  # type: ignore[call-arg]
        assert static.storage is not None
        await static.storage.ensure_bucket()
        e.app.state.media_static = static
        yield e


class Driver:
    def __init__(self, env: AuthEnv, client: httpx.AsyncClient, auth: dict[str, str]) -> None:
        self.env, self.c, self.auth = env, client, auth
        self._colour = 0

    async def get(self, path: str) -> httpx.Response:
        return await self.c.get(f"/v1/driver{path}", headers=self.auth)

    async def send(self, method: str, path: str, body: object | None = None) -> httpx.Response:
        return await self.c.request(method, f"/v1/driver{path}", json=body, headers=self.auth)

    async def upload(self, purpose: str) -> str:
        self._colour += 1
        out = io.BytesIO()
        Image.new("RGB", (32, 24), (self._colour * 7 % 255, 80, 120)).save(out, format="JPEG")
        data = out.getvalue()
        r = await self.c.post(
            "/v1/files/upload-url",
            json={
                "purpose": purpose,
                "content_type": "image/jpeg",
                "size_bytes": len(data),
                "sha256": hashlib.sha256(data).hexdigest(),
            },
            headers=self.auth,
        )
        assert r.status_code == 201, r.text
        signed = r.json()
        async with httpx.AsyncClient() as storage:
            put = await storage.put(signed["upload_url"], content=data, headers=signed["headers"])
        assert put.status_code == 200
        r = await self.c.post(f"/v1/files/{signed['file_id']}/complete", headers=self.auth)
        assert r.json()["scan_status"] == "CLEAN", r.text
        return str(signed["file_id"])


async def _sign_in(env: AuthEnv, c: httpx.AsyncClient, app: str = "DRIVER") -> dict[str, str]:
    phone = env.phone()
    r = await c.post("/v1/auth/otp/request", json={"phone": phone, "app": app})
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


async def _new_driver(env: AuthEnv, c: httpx.AsyncClient) -> Driver:
    auth = await _sign_in(env, c)
    r = await c.post(
        "/v1/driver/profile",
        json={
            "full_name": "Selam Tesfaye",
            "date_of_birth": "1990-01-01",
            "city_id": ADDIS_ABABA,
            "emergency_contact_name": "Tigist Alemu",
            "emergency_contact_phone": "0922000000",
            "accepted_terms_version": "draft-2026-12",
            "accepted_privacy_version": "draft-2026-12",
        },
        headers=auth,
    )
    assert r.status_code == 201, r.text
    return Driver(env, c, auth)


def _plate() -> dict[str, str]:
    return {
        "plate_region": "aa",
        "plate_code": "3",
        "plate_number": f"B{uuid.uuid4().int % 10**5:05d}",
    }


def _pickup(**overrides: object) -> dict[str, object]:
    return {
        "category_code": "PICKUP",
        "make": "Toyota",
        "model": "Hilux",
        "year": 2015,
        "colour": "White",
        **_plate(),
        "capacity_kg": 900,
        "cargo_length_cm": 180,
        "cargo_width_cm": 140,
        "cargo_height_cm": 150,
        **overrides,
    }


def _items(body: dict) -> dict[str, str]:  # type: ignore[type-arg]
    return {i["key"]: i["status"] for i in body["items"]}


async def _complete_application(d: Driver) -> str:
    r = await d.send("PATCH", "/profile", {"selfie_file_id": await d.upload("DRIVER_SELFIE")})
    assert r.status_code == 200, r.text
    r = await d.send(
        "POST",
        "/documents",
        {
            "doc_type": "NATIONAL_ID",
            "front_file_id": await d.upload("DRIVER_DOCUMENT"),
            "back_file_id": await d.upload("DRIVER_DOCUMENT"),
        },
    )
    assert r.status_code == 201, r.text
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
    r = await d.send("POST", "/vehicles", _pickup())
    assert r.status_code == 201, r.text
    vehicle = r.json()
    assert vehicle["required_documents"] == ["LIBRE", "INSURANCE", "INSPECTION"]
    assert vehicle["required_photos"] == PICKUP_PHOTOS
    vid = vehicle["id"]
    for doc_type in ("LIBRE", "INSURANCE", "INSPECTION"):
        body = {"doc_type": doc_type, "file_id": await d.upload("VEHICLE_DOCUMENT")}
        if doc_type != "LIBRE":
            body["expires_on"] = NEXT_YEAR
        r = await d.send("POST", f"/vehicles/{vid}/documents", body)
        assert r.status_code == 201, r.text
    for angle in PICKUP_PHOTOS:
        r = await d.send(
            "PUT", f"/vehicles/{vid}/photos/{angle}", {"file_id": await d.upload("VEHICLE_PHOTO")}
        )
        assert r.status_code == 200, r.text
    return str(vid)


async def test_full_application_and_submit(env: AuthEnv) -> None:
    """TC-DRV-001, TC-DRV-004, TC-DRV-006."""
    async with env.client() as c:
        d = await _new_driver(env, c)
        r = await d.get("/onboarding")
        first = r.json()
        assert first["status"] == "REGISTERED"
        assert first["can_submit"] is False
        assert _items(first) == {
            "SELFIE": "MISSING", "IDENTITY": "MISSING", "DRIVING_LICENCE": "MISSING",
            "VEHICLE": "MISSING", "TIN_CERTIFICATE": "MISSING", "POLICE_CLEARANCE": "MISSING",
        }  # fmt: skip
        r = await d.send("POST", "/application/submit")
        assert r.status_code == 422
        assert r.json()["code"] == "APPLICATION_INCOMPLETE"

        vid = await _complete_application(d)
        r = await d.get("/onboarding")
        ready = r.json()
        assert ready["can_submit"] is True, ready
        assert ready["vehicle_id"] == vid
        items = _items(ready)
        assert items["VEHICLE_DOCUMENT:INSURANCE"] == "PENDING"
        assert items["VEHICLE_PHOTO:CARGO_AREA"] == "PROVIDED"
        assert "VEHICLE_PHOTO:TRUNK" not in items  # class-specific (TC-DRV-046)

        r = await d.send("POST", "/application/submit")
        assert r.status_code == 200, r.text
        assert r.json()["status"] == "PENDING_REVIEW"
        assert r.json()["can_submit"] is False
        r = await d.get("/profile")
        assert r.json()["status"] == "PENDING_REVIEW"

        # Read-only while under review.
        r = await d.send("POST", "/vehicles", _pickup())
        assert r.status_code == 409
        assert r.json()["code"] == "APPLICATION_LOCKED"
        r = await d.send(
            "PUT", f"/vehicles/{vid}/photos/FRONT", {"file_id": await d.upload("VEHICLE_PHOTO")}
        )
        assert r.json()["code"] == "APPLICATION_LOCKED"
        r = await d.send("POST", "/application/submit")
        assert r.status_code == 409

    driver_id = await env.db.fetchval(
        "SELECT driver_id FROM vehicles WHERE id = $1", uuid.UUID(vid)
    )
    history = await env.db.fetch(
        "SELECT from_status, to_status, actor_type FROM driver_status_history WHERE driver_id = $1",
        driver_id,
    )
    assert [tuple(h) for h in history] == [("REGISTERED", "PENDING_REVIEW", "DRIVER")]
    assert (
        await env.db.fetchval(
            "SELECT count(*) FROM outbox_events WHERE aggregate_id = $1 "
            "AND event_type = 'driver.application_submitted'",
            driver_id,
        )
        == 1
    )
    assert (
        await env.db.fetchval(
            "SELECT count(*) FROM audit_logs WHERE entity_id = $1 "
            "AND action = 'driver.application_submitted'",
            str(driver_id),
        )
        == 1
    )
    attached = await env.db.fetchval(
        "SELECT count(*) FROM files WHERE owner_user_id = $1 AND status = 'ATTACHED'", driver_id
    )
    assert attached == 1 + 4 + 3 + 5  # selfie, ID and licence (both sides), vehicle docs, photos


async def test_document_rules(env: AuthEnv) -> None:
    async with env.client() as c:
        d = await _new_driver(env, c)
        front = await d.upload("DRIVER_DOCUMENT")
        r = await d.send("POST", "/documents", {"doc_type": "NATIONAL_ID", "front_file_id": front})
        assert r.json()["errors"][0]["field"] == "back_file_id"
        back = await d.upload("DRIVER_DOCUMENT")
        r = await d.send(
            "POST",
            "/documents",
            {"doc_type": "NATIONAL_ID", "front_file_id": front, "back_file_id": back,
             "document_number": "123"},
        )  # fmt: skip
        assert r.json()["errors"][0]["field"] == "document_number"  # ID numbers not stored
        r = await d.send(
            "POST",
            "/documents",
            {"doc_type": "DRIVING_LICENCE", "front_file_id": front, "back_file_id": back,
             "document_number": "X1", "licence_class": "4", "expires_on": "2020-01-01"},
        )  # fmt: skip
        assert r.json()["errors"][0]["code"] == "expired"
        selfie = await d.upload("DRIVER_SELFIE")
        r = await d.send("POST", "/documents", {"doc_type": "PASSPORT", "front_file_id": selfie})
        assert r.json()["errors"][0]["code"] == "file_not_usable"  # wrong purpose

        r = await d.send("POST", "/documents", {"doc_type": "PASSPORT", "front_file_id": front})
        assert r.status_code == 201
        r = await d.send("POST", "/documents", {"doc_type": "PASSPORT", "front_file_id": front})
        assert r.json()["errors"][0]["code"] == "file_not_usable"  # already attached
        r = await d.send(
            "POST",
            "/documents",
            {"doc_type": "PASSPORT", "front_file_id": await d.upload("DRIVER_DOCUMENT")},
        )
        assert r.status_code == 201
        docs = (await d.get("/documents")).json()["items"]
        assert [x["doc_type"] for x in docs] == ["PASSPORT"]  # the first one is superseded


async def test_other_users_files_cannot_be_attached(env: AuthEnv) -> None:
    async with env.client() as c:
        a = await _new_driver(env, c)
        b = await _new_driver(env, c)
        file_of_a = await a.upload("DRIVER_SELFIE")
        r = await b.send("PATCH", "/profile", {"selfie_file_id": file_of_a})
        assert r.status_code == 422
        assert r.json()["errors"][0]["code"] == "file_not_usable"


async def test_vehicle_rules(env: AuthEnv) -> None:
    """FR-DRV-03 limits, TC-DRV-005 duplicate plate, one vehicle per driver."""
    async with env.client() as c:
        d = await _new_driver(env, c)
        r = await d.send("POST", "/vehicles", _pickup(capacity_kg=1200))
        assert r.status_code == 422
        assert r.json()["errors"][0] == {
            "field": "capacity_kg", "code": "above_category_maximum",
            "message": "At most 1000 for this type.",
        }  # fmt: skip
        r = await d.send("POST", "/vehicles", _pickup(cargo_height_cm=190))  # load height 180
        assert r.json()["errors"][0]["field"] == "cargo_height_cm"
        r = await d.send("POST", "/vehicles", _pickup(category_code="TRUCK_SMALL"))  # inactive
        assert r.json()["errors"][0]["code"] == "not_available"
        r = await d.send("POST", "/vehicles", _pickup(plate_code="ABC"))
        assert r.json()["errors"][0]["field"] == "plate_code"
        r = await d.send("POST", "/vehicles", _pickup(owner_is_driver=False))
        assert r.json()["errors"][0]["field"] == "owner_name"

        plate = _plate()
        r = await d.send("POST", "/vehicles", _pickup(**plate, owner_is_driver=False,
                                                          owner_name="Abebe Kebede"))  # fmt: skip
        assert r.status_code == 201, r.text
        vehicle = r.json()
        assert vehicle["plate_region"] == "AA"
        assert vehicle["owner_name"] == "Abebe Kebede"
        assert "OWNER_AUTHORISATION" in vehicle["required_documents"]
        r = await d.send("POST", "/vehicles", _pickup())
        assert r.json()["code"] == "VEHICLE_ALREADY_REGISTERED"

        other = await _new_driver(env, c)
        r = await other.send("POST", "/vehicles", _pickup(**plate))
        assert r.status_code == 409
        assert r.json()["code"] == "PLATE_ALREADY_REGISTERED"

        vid = vehicle["id"]
        r = await d.send("PATCH", f"/vehicles/{vid}", {"owner_is_driver": True, "colour": "Blue"})
        assert r.json()["owner_name"] == "Selam Tesfaye"
        assert "OWNER_AUTHORISATION" not in r.json()["required_documents"]
        r = await d.send("PATCH", f"/vehicles/{vid}", {"make": None})
        assert r.status_code == 422
        r = await d.send(
            "PUT", f"/vehicles/{vid}/photos/TRUNK", {"file_id": await d.upload("VEHICLE_PHOTO")}
        )
        assert r.json()["errors"][0]["code"] == "not_required"
        insurance = {"doc_type": "INSURANCE", "file_id": await d.upload("VEHICLE_DOCUMENT")}
        r = await d.send("POST", f"/vehicles/{vid}/documents", insurance)
        assert r.json()["errors"][0]["field"] == "expires_on"

        # Another driver's vehicle is not found.
        r = await other.send("PATCH", f"/vehicles/{vid}", {"colour": "Red"})
        assert r.status_code == 404


async def test_replacing_a_photo_releases_the_old_file(env: AuthEnv) -> None:
    async with env.client() as c:
        d = await _new_driver(env, c)
        vid = (await d.send("POST", "/vehicles", _pickup())).json()["id"]
        first = await d.upload("VEHICLE_PHOTO")
        await d.send("PUT", f"/vehicles/{vid}/photos/FRONT", {"file_id": first})
        second = await d.upload("VEHICLE_PHOTO")
        r = await d.send("PUT", f"/vehicles/{vid}/photos/FRONT", {"file_id": second})
        assert r.json()["photos"] == [{"angle": "FRONT", "file_id": second}]
    statuses = dict(
        await env.db.fetch(
            "SELECT id::text, status FROM files WHERE id = ANY($1::uuid[])", [first, second]
        )
    )
    assert statuses == {first: "UPLOADED", second: "ATTACHED"}  # the purge removes the first


async def test_customers_cannot_use_driver_onboarding(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _sign_in(env, c, "CUSTOMER")
        r = await c.get("/v1/driver/onboarding", headers=auth)
    assert r.status_code == 403


async def test_onboarding_needs_a_profile(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _sign_in(env, c)
        r = await c.get("/v1/driver/onboarding", headers=auth)
    assert r.status_code == 409
    assert r.json()["code"] == "PROFILE_REQUIRED"
