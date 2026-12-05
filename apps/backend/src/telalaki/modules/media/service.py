"""Uploads and signed URLs (FR-SYS-10, DOC-10 §10.7, DOC-18 §7).

1. ``create_upload``: a ``files`` row in ``PENDING_UPLOAD`` and a PUT URL bound to the exact
   key, content type, size and SHA-256 (10 min).
2. The app uploads straight to storage.
3. ``complete``: the server reads the object back and checks size and hash, scans it with
   ClamAV, checks the magic bytes against the declared type and re-encodes images. Only then
   is the file ``UPLOADED`` and ``CLEAN``. Anything wrong discards the object.
4. ``download_url``: a 5-minute GET URL, for the owner only (admins get theirs from the admin
   API with the review screens).

Completion runs in the request (files are at most 10 MB), so the app learns the result at
once; clients retry on 503 and nothing is marked clean without a definite scan result.
"""

import asyncio
import datetime as dt
import hashlib
import uuid
from dataclasses import dataclass

import structlog
from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.ids import uuid7
from telalaki.core.rate_limit import Limit, RateLimiter, RateLimitUnavailableError
from telalaki.integrations.malware import ClamdScanner, ScannerUnavailableError
from telalaki.integrations.storage import ObjectStorage, StorageError
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.identity.api import Principal
from telalaki.modules.media import errors
from telalaki.modules.media.models import File
from telalaki.modules.media.rules import (
    APP_PURPOSES,
    DOWNLOAD_URL_TTL_S,
    IMAGES,
    MAX_BYTES,
    PDF,
    UPLOAD_URL_TTL_S,
    ImageRejectedError,
    detect_type,
    reencode_image,
)
from telalaki.modules.media.schemas import (
    DownloadUrlOut,
    FileOut,
    UploadUrlIn,
    UploadUrlOut,
)

log = structlog.get_logger(__name__)

# [BASELINE] per user: enough for onboarding (about 15 files) with retries.
UPLOADS_PER_HOUR = Limit("files.upload_url.user.1h", 60, 3600)
STALE_AFTER = dt.timedelta(hours=24)  # DOC-17 §8: unattached uploads are deleted


@dataclass(frozen=True)
class MediaStatic:
    storage: ObjectStorage | None
    scanner: ClamdScanner | None


def file_out(f: File) -> FileOut:
    return FileOut(
        id=f.id,
        purpose=f.purpose,
        status=f.status,
        scan_status=f.scan_status,
        content_type=f.content_type,
        size_bytes=f.size_bytes,
    )


class MediaService:
    def __init__(self, static: MediaStatic, limiter: RateLimiter) -> None:
        self._static = static
        self._limiter = limiter

    @property
    def _storage(self) -> ObjectStorage:
        if self._static.storage is None:
            raise errors.storage_unavailable()
        return self._static.storage

    async def create_upload(
        self, session: AsyncSession, principal: Principal, body: UploadUrlIn
    ) -> UploadUrlOut:
        allowed = APP_PURPOSES[principal.app].get(body.purpose)
        if allowed is None:
            raise errors.validation("purpose", "not_allowed", "This app cannot upload that.")
        if body.content_type not in allowed:
            raise errors.validation(
                "content_type", "not_allowed", f"Allowed: {', '.join(sorted(allowed))}."
            )
        storage = self._storage
        try:
            decision = await self._limiter.hit([(UPLOADS_PER_HOUR, str(principal.user_id))])
        except RateLimitUnavailableError as exc:
            raise errors.storage_unavailable() from exc
        if not decision.allowed:
            raise errors.rate_limited(decision.retry_after_s)

        file_id = uuid7()
        # No personal data in keys: purpose, month and the random file id only.
        now = dt.datetime.now(dt.UTC)
        key = f"{body.purpose.lower()}/{now:%Y/%m}/{file_id}"
        location = None
        if body.captured_location is not None:
            point = func.ST_SetSRID(
                func.ST_MakePoint(body.captured_location.lng, body.captured_location.lat), 4326
            )
            location = cast(point, Geography)
        session.add(
            File(
                id=file_id,
                owner_user_id=principal.user_id,
                purpose=body.purpose,
                storage_key=key,
                content_type=body.content_type,
                size_bytes=body.size_bytes,
                sha256=body.sha256,
                captured_at=body.captured_at,
                captured_location=location,
            )
        )
        await session.commit()
        signed = storage.presign_put(
            key,
            content_type=body.content_type,
            size_bytes=body.size_bytes,
            sha256_hex=body.sha256,
            expires_s=UPLOAD_URL_TTL_S,
        )
        return UploadUrlOut(
            file_id=file_id,
            upload_url=signed.url,
            headers=signed.headers,
            expires_at=signed.expires_at,
        )

    async def _owned(
        self, session: AsyncSession, principal: Principal, file_id: uuid.UUID, *, lock: bool
    ) -> File:
        query = select(File).where(File.id == file_id, File.owner_user_id == principal.user_id)
        f = await session.scalar(query.with_for_update() if lock else query)
        if f is None or f.status == "DELETED":
            raise errors.not_found()
        return f

    async def complete(
        self, session: AsyncSession, principal: Principal, file_id: uuid.UUID
    ) -> FileOut:
        storage = self._storage
        f = await self._owned(session, principal, file_id, lock=True)
        if f.status != "PENDING_UPLOAD":
            return file_out(f)  # repeated call: same answer
        if self._static.scanner is None:
            raise errors.scan_unavailable()
        try:
            size = await storage.size(f.storage_key)
            if size is None:
                raise errors.not_uploaded()
            data = await storage.read(f.storage_key, MAX_BYTES) if size == f.size_bytes else b""
        except StorageError as exc:
            raise errors.storage_unavailable() from exc

        # Storage enforces size and hash on the signed PUT; check again in case a store
        # does not (defence in depth).
        if size != f.size_bytes or hashlib.sha256(data).hexdigest() != f.sha256:
            await self._discard(session, f, principal, "FILE_MISMATCH")
            raise errors.rejected("FILE_MISMATCH", "The uploaded file differs from the request.")
        try:
            result = await self._static.scanner.scan(data)
        except ScannerUnavailableError as exc:
            log.warning("media.scan_unavailable", file_id=str(f.id), error=str(exc))
            raise errors.scan_unavailable() from exc
        if not result.clean:
            f.scan_status = "INFECTED"
            await self._discard(session, f, principal, "FILE_INFECTED", signature=result.signature)
            raise errors.rejected("FILE_INFECTED", "The file was rejected by the malware check.")
        if detect_type(data) != f.content_type:
            await self._discard(session, f, principal, "FILE_TYPE_MISMATCH")
            raise errors.rejected("FILE_TYPE_MISMATCH", "The file content is not the stated type.")

        if f.content_type in IMAGES:
            try:
                clean = await asyncio.to_thread(reencode_image, data)
            except ImageRejectedError:
                await self._discard(session, f, principal, "IMAGE_INVALID")
                raise errors.rejected("IMAGE_INVALID", "The image could not be read.") from None
            if len(clean.data) > MAX_BYTES:
                await self._discard(session, f, principal, "FILE_TOO_LARGE")
                raise errors.rejected("FILE_TOO_LARGE", "The image is too large.")
            try:
                await storage.write(f.storage_key, clean.data, clean.content_type)
            except StorageError as exc:
                raise errors.storage_unavailable() from exc
            f.content_type = clean.content_type
            f.size_bytes = len(clean.data)
            f.sha256 = hashlib.sha256(clean.data).hexdigest()
        # PDFs are kept as uploaded after the scan and served only as downloads; the
        # sanitised/rasterised view (DOC-18 §7) comes with the admin review screens (M3.6).
        f.scan_status = "CLEAN"
        f.status = "UPLOADED"
        await session.commit()
        return file_out(f)

    async def _discard(
        self,
        session: AsyncSession,
        f: File,
        principal: Principal,
        reason: str,
        *,
        signature: str | None = None,
    ) -> None:
        try:
            await self._storage.delete(f.storage_key)
        except StorageError:
            log.warning("media.discard_delete_failed", file_id=str(f.id))  # purge retries
        f.status = "DELETED"
        await record(
            session,
            AuditEntry(
                actor_type=principal.app.value,
                actor_id=principal.user_id,
                action="file.rejected",
                entity_type="file",
                entity_id=str(f.id),
                after_state={"reason": reason, "purpose": f.purpose, "signature": signature},
            ),
        )
        await session.commit()

    async def download_url(
        self, session: AsyncSession, principal: Principal, file_id: uuid.UUID
    ) -> DownloadUrlOut:
        storage = self._storage
        f = await self._owned(session, principal, file_id, lock=False)
        if f.scan_status != "CLEAN":
            raise errors.not_found()
        url = storage.presign_get(
            f.storage_key,
            content_type=f.content_type,
            attachment=f.content_type == PDF,
            expires_s=DOWNLOAD_URL_TTL_S,
        )
        return DownloadUrlOut(
            url=url, expires_at=dt.datetime.now(dt.UTC) + dt.timedelta(seconds=DOWNLOAD_URL_TTL_S)
        )


async def purge_stale_uploads(
    session: AsyncSession,
    storage: ObjectStorage,
    *,
    now: dt.datetime | None = None,
    batch: int = 500,
) -> int:
    """Delete uploads never attached within 24 h (DOC-17 §8). Run hourly by the scheduler."""
    cutoff = (now or dt.datetime.now(dt.UTC)) - STALE_AFTER
    rows = (
        await session.scalars(
            select(File)
            .where(File.status.in_(("PENDING_UPLOAD", "UPLOADED")), File.created_at < cutoff)
            .order_by(File.created_at)
            .limit(batch)
            .with_for_update(skip_locked=True)
        )
    ).all()
    for f in rows:
        try:
            await storage.delete(f.storage_key)
        except StorageError:
            continue  # next run retries
        f.status = "DELETED"
    await session.commit()
    return sum(1 for f in rows if f.status == "DELETED")


async def attach_file(
    session: AsyncSession,
    *,
    file_id: uuid.UUID,
    owner_id: uuid.UUID,
    purposes: frozenset[str],
    field: str,
) -> None:
    """Mark the owner's clean upload as used by a record (status ``ATTACHED``).

    A file can be attached once: reusing one photo for two records is refused, as are other
    users' files, unscanned files and files of another purpose (all as the same 422, so the
    answer reveals nothing about other users' files).
    """
    f = await session.scalar(
        select(File).where(File.id == file_id, File.owner_user_id == owner_id).with_for_update()
    )
    if f is None or f.status != "UPLOADED" or f.scan_status != "CLEAN" or f.purpose not in purposes:
        raise errors.validation(field, "file_not_usable", "Upload the file again and retry.")
    f.status = "ATTACHED"


async def release_file(session: AsyncSession, file_id: uuid.UUID) -> None:
    """Detach a replaced file; the stale-upload purge deletes it."""
    f = await session.get(File, file_id, with_for_update=True)
    if f is not None and f.status == "ATTACHED":
        f.status = "UPLOADED"


async def review_urls(
    session: AsyncSession, static: MediaStatic, file_ids: list[uuid.UUID]
) -> dict[uuid.UUID, DownloadUrlOut]:
    """Signed view links for staff review (API-023 for admins).

    The caller has already checked the staff member's permission for the record the files
    belong to. Only clean files that are attached to a record are served.
    """
    storage = static.storage
    if storage is None or not file_ids:
        return {}
    rows = await session.scalars(
        select(File).where(
            File.id.in_(file_ids), File.status == "ATTACHED", File.scan_status == "CLEAN"
        )
    )
    expires = dt.datetime.now(dt.UTC) + dt.timedelta(seconds=DOWNLOAD_URL_TTL_S)
    return {
        f.id: DownloadUrlOut(
            url=storage.presign_get(
                f.storage_key,
                content_type=f.content_type,
                attachment=f.content_type == PDF,
                expires_s=DOWNLOAD_URL_TTL_S,
            ),
            expires_at=expires,
        )
        for f in rows
    }
