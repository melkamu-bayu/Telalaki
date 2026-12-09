"""Uploads end to end with SeaweedFS and ClamAV (M3.2; FR-SYS-10, DOC-18 §7).

Covers API-021…023, TC-API-003 (other users' files are 404), TC-SEC-004 (renamed
executables) and the EICAR test file for the malware check.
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
from telalaki.modules.media.api import build_media_static, purge_stale_uploads
from tests.integration.auth_helpers import AuthEnv, make_auth_env

pytestmark = pytest.mark.integration

# The standard antivirus test file (eicar.org): harmless, detected by every scanner.
EICAR = rb"X5O!P%@AP[4\PZX54(P^)7CC)7}$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!$H+H*"


@pytest.fixture
async def env() -> AsyncIterator[AuthEnv]:
    async for e in make_auth_env():
        static = build_media_static(Settings())  # type: ignore[call-arg]
        assert static.storage is not None, "STORAGE_PROVIDER=s3 expected in the test stack"
        assert static.scanner is not None, "MALWARE_SCANNER=clamav expected in the test stack"
        await static.storage.ensure_bucket()
        e.app.state.media_static = static
        yield e


async def _sign_in(env: AuthEnv, c: httpx.AsyncClient, app: str = "DRIVER") -> dict[str, str]:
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


def _jpeg_with_gps() -> bytes:
    exif = Image.Exif()
    exif.get_ifd(0x8825)[2] = (9.0, 1.0, 30.0)
    out = io.BytesIO()
    Image.new("RGB", (64, 48), (10, 120, 80)).save(out, format="JPEG", exif=exif)
    return out.getvalue()


async def _request(
    c: httpx.AsyncClient, auth: dict[str, str], data: bytes, content_type: str, purpose: str,
    **extra: object,
) -> httpx.Response:  # fmt: skip
    body = {
        "purpose": purpose,
        "content_type": content_type,
        "size_bytes": len(data),
        "sha256": hashlib.sha256(data).hexdigest(),
        **extra,
    }
    return await c.post("/v1/files/upload-url", json=body, headers=auth)


async def _upload(
    c: httpx.AsyncClient, auth: dict[str, str], data: bytes, content_type: str,
    purpose: str = "VEHICLE_PHOTO",
) -> str:  # fmt: skip
    r = await _request(c, auth, data, content_type, purpose)
    assert r.status_code == 201, r.text
    signed = r.json()
    async with httpx.AsyncClient() as storage:
        put = await storage.put(signed["upload_url"], content=data, headers=signed["headers"])
    assert put.status_code == 200, put.text
    return str(signed["file_id"])


async def test_photo_upload_is_scanned_and_reencoded(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _sign_in(env, c)
        original = _jpeg_with_gps()
        r = await _request(
            c, auth, original, "image/jpeg", "VEHICLE_PHOTO",
            captured_at="2026-12-05T08:00:00Z", captured_location={"lat": 9.01, "lng": 38.76},
        )  # fmt: skip
        assert r.status_code == 201, r.text
        assert r.headers["cache-control"] == "no-store"
        signed = r.json()
        assert signed["method"] == "PUT"
        assert "X-Amz-Signature" in signed["upload_url"]
        file_id = signed["file_id"]

        r = await c.get(f"/v1/files/{file_id}/download-url", headers=auth)
        assert r.status_code == 404  # not usable before completion

        async with httpx.AsyncClient() as storage:
            # The store itself refuses bytes other than the signed ones.
            bad = await storage.put(
                signed["upload_url"], content=original + b"x", headers=signed["headers"]
            )
            assert bad.status_code in (400, 403)
            ok = await storage.put(
                signed["upload_url"], content=original, headers=signed["headers"]
            )
            assert ok.status_code == 200

        r = await c.post(f"/v1/files/{file_id}/complete", headers=auth)
        assert r.status_code == 200, r.text
        done = r.json()
        assert (done["status"], done["scan_status"], done["content_type"]) == (
            "UPLOADED", "CLEAN", "image/jpeg",
        )  # fmt: skip
        again = await c.post(f"/v1/files/{file_id}/complete", headers=auth)
        assert again.json() == done  # idempotent

        r = await c.get(f"/v1/files/{file_id}/download-url", headers=auth)
        assert r.status_code == 200
        async with httpx.AsyncClient() as storage:
            stored = (await storage.get(r.json()["url"])).content
    image = Image.open(io.BytesIO(stored))
    assert image.size == (64, 48)
    assert dict(image.getexif()) == {}  # EXIF and GPS removed
    row = await env.db.fetchrow(
        "SELECT size_bytes, sha256, captured_at, ST_Y(captured_location::geometry) AS lat "
        "FROM files WHERE id = $1",
        uuid.UUID(file_id),
    )
    assert row["size_bytes"] == len(stored)
    assert row["sha256"] == hashlib.sha256(stored).hexdigest()
    assert row["captured_at"] == dt.datetime(2026, 12, 5, 8, tzinfo=dt.UTC)  # kept server side
    assert row["lat"] == pytest.approx(9.01)


async def test_eicar_is_rejected_and_discarded(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _sign_in(env, c)
        file_id = await _upload(c, auth, EICAR, "application/pdf", "DRIVER_DOCUMENT")
        r = await c.post(f"/v1/files/{file_id}/complete", headers=auth)
        assert r.status_code == 422
        assert r.json()["code"] == "FILE_INFECTED"
        r = await c.post(f"/v1/files/{file_id}/complete", headers=auth)
        assert r.status_code == 404  # discarded
    row = await env.db.fetchrow(
        "SELECT status, scan_status FROM files WHERE id = $1", uuid.UUID(file_id)
    )
    assert (row["status"], row["scan_status"]) == ("DELETED", "INFECTED")
    audit = await env.db.fetchrow(
        "SELECT action, after_state FROM audit_logs WHERE entity_id = $1", file_id
    )
    assert audit["action"] == "file.rejected"
    assert "FILE_INFECTED" in audit["after_state"]
    storage = env.app.state.media_static.storage
    key = await env.db.fetchval("SELECT storage_key FROM files WHERE id = $1", uuid.UUID(file_id))
    assert await storage.size(key) is None  # object deleted


async def test_renamed_executable_is_rejected(env: AuthEnv) -> None:
    """TC-SEC-004: an EXE sent as a JPEG fails the magic-byte check."""
    exe = b"MZ\x90\x00\x03\x00\x00\x00" + b"\x00" * 200
    async with env.client() as c:
        auth = await _sign_in(env, c)
        file_id = await _upload(c, auth, exe, "image/jpeg")
        r = await c.post(f"/v1/files/{file_id}/complete", headers=auth)
    assert r.status_code == 422
    assert r.json()["code"] == "FILE_TYPE_MISMATCH"


async def test_pdf_document_is_kept_and_downloaded_as_attachment(env: AuthEnv) -> None:
    pdf = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n"
    async with env.client() as c:
        auth = await _sign_in(env, c)
        file_id = await _upload(c, auth, pdf, "application/pdf", "DRIVER_DOCUMENT")
        r = await c.post(f"/v1/files/{file_id}/complete", headers=auth)
        assert r.json()["scan_status"] == "CLEAN"
        url = (await c.get(f"/v1/files/{file_id}/download-url", headers=auth)).json()["url"]
    assert "response-content-disposition=attachment" in url


async def test_other_users_files_are_not_found(env: AuthEnv) -> None:
    """TC-API-003: 404, not 403."""
    async with env.client() as c:
        owner = await _sign_in(env, c)
        other = await _sign_in(env, c, "CUSTOMER")
        file_id = await _upload(c, owner, _jpeg_with_gps(), "image/jpeg")
        for method, path in (
            ("POST", f"/v1/files/{file_id}/complete"),
            ("GET", f"/v1/files/{file_id}/download-url"),
        ):
            r = await c.request(method, path, headers=other)
            assert r.status_code == 404, path


async def test_upload_rules(env: AuthEnv) -> None:
    async with env.client() as c:
        customer = await _sign_in(env, c, "CUSTOMER")
        r = await _request(c, customer, b"x", "application/pdf", "DRIVER_DOCUMENT")
        assert r.status_code == 422
        assert r.json()["errors"][0]["field"] == "purpose"
        r = await _request(c, customer, b"x", "application/pdf", "CARGO_PHOTO")
        assert r.json()["errors"][0]["field"] == "content_type"
        r = await c.post(
            "/v1/files/upload-url",
            json={"purpose": "CARGO_PHOTO", "content_type": "image/jpeg",
                  "size_bytes": 10 * 1024 * 1024 + 1, "sha256": "0" * 64},
            headers=customer,
        )  # fmt: skip
        assert r.status_code == 422
        r = await _request(c, customer, b"x", "image/jpeg", "CARGO_PHOTO", owner_user_id="x")
        assert r.status_code == 422  # unknown fields are refused

        driver = await _sign_in(env, c)
        r = await _request(c, driver, b"\xff\xd8\xff", "image/jpeg", "VEHICLE_PHOTO")
        r = await c.post(f"/v1/files/{r.json()['file_id']}/complete", headers=driver)
        assert r.status_code == 409  # nothing uploaded yet
        assert r.json()["code"] == "FILE_NOT_UPLOADED"
        r = await c.post("/v1/files/upload-url", json={})
        assert r.status_code == 401


async def test_stale_uploads_are_purged(env: AuthEnv) -> None:
    async with env.client() as c:
        auth = await _sign_in(env, c)
        file_id = uuid.UUID(await _upload(c, auth, _jpeg_with_gps(), "image/jpeg"))
    await env.db.execute(
        "UPDATE files SET created_at = now() - interval '25 hours' WHERE id = $1", file_id
    )
    storage = env.app.state.media_static.storage
    async with env.app.state.session_factory() as session:
        purged = await purge_stale_uploads(session, storage)
    assert purged >= 1
    assert await env.db.fetchval("SELECT status FROM files WHERE id = $1", file_id) == "DELETED"
