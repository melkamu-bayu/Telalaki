"""S3 adapter. boto3 is synchronous, so network calls run in a worker thread.

Two clients: one for the server's own calls (``s3_endpoint``, e.g. the in-cluster
address) and one that only signs URLs for phones and browsers (``s3_public_endpoint``),
because the signature covers the host name. Presigning does no network I/O.
"""

import asyncio
import base64
import datetime as dt
from collections.abc import Callable
from dataclasses import dataclass
from typing import TYPE_CHECKING

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from telalaki.core.config import Environment, Settings

if TYPE_CHECKING:
    from types_boto3_s3 import S3Client


class StorageConfigError(RuntimeError):
    """Storage is not configured for this environment."""


class StorageError(RuntimeError):
    """The store could not be reached or refused an operation."""


@dataclass(frozen=True)
class PresignedUpload:
    url: str
    headers: dict[str, str]
    expires_at: dt.datetime


def _client(endpoint: str, settings: Settings) -> "S3Client":
    assert settings.s3_access_key is not None
    assert settings.s3_secret_key is not None
    return boto3.client(
        "s3",
        endpoint_url=endpoint,
        region_name=settings.s3_region,
        aws_access_key_id=settings.s3_access_key.get_secret_value(),
        aws_secret_access_key=settings.s3_secret_key.get_secret_value(),
        config=Config(
            signature_version="s3v4",
            s3={"addressing_style": "path"},
            connect_timeout=5,
            read_timeout=30,
            retries={"max_attempts": 2, "mode": "standard"},
        ),
    )


class ObjectStorage:
    def __init__(
        self, internal: "S3Client", public: "S3Client", bucket: str, *, encrypt: bool
    ) -> None:
        self._s3 = internal
        self._public = public
        self.bucket = bucket
        self._encrypt = encrypt

    # -------------------------------------------------------------- signed URLs (no I/O)
    def presign_put(
        self, key: str, *, content_type: str, size_bytes: int, sha256_hex: str, expires_s: int
    ) -> PresignedUpload:
        """PUT URL bound to the exact key, content type, length and SHA-256 (DOC-18 §7)."""
        checksum = base64.b64encode(bytes.fromhex(sha256_hex)).decode()
        params: dict[str, object] = {
            "Bucket": self.bucket,
            "Key": key,
            "ContentType": content_type,
            "ContentLength": size_bytes,
            "ChecksumSHA256": checksum,
        }
        headers = {"Content-Type": content_type, "x-amz-checksum-sha256": checksum}
        if self._encrypt:
            params["ServerSideEncryption"] = "AES256"
            headers["x-amz-server-side-encryption"] = "AES256"
        url = self._public.generate_presigned_url("put_object", Params=params, ExpiresIn=expires_s)
        return PresignedUpload(
            url=url,
            headers=headers,
            expires_at=dt.datetime.now(dt.UTC) + dt.timedelta(seconds=expires_s),
        )

    def presign_get(self, key: str, *, content_type: str, attachment: bool, expires_s: int) -> str:
        params: dict[str, object] = {
            "Bucket": self.bucket,
            "Key": key,
            "ResponseContentType": content_type,
            "ResponseContentDisposition": "attachment" if attachment else "inline",
        }
        return self._public.generate_presigned_url("get_object", Params=params, ExpiresIn=expires_s)

    # ------------------------------------------------------------------- server calls
    async def size(self, key: str) -> int | None:
        """Object size, or None when it does not exist."""

        def call() -> int | None:
            try:
                return self._s3.head_object(Bucket=self.bucket, Key=key)["ContentLength"]
            except ClientError as exc:
                if exc.response.get("Error", {}).get("Code") in {"404", "NoSuchKey", "NotFound"}:
                    return None
                raise

        return await self._run(call)

    async def read(self, key: str, max_bytes: int) -> bytes:
        def call() -> bytes:
            body = self._s3.get_object(Bucket=self.bucket, Key=key)["Body"]
            try:
                data = body.read(max_bytes + 1)
            finally:
                body.close()
            if len(data) > max_bytes:
                raise StorageError("object larger than allowed")
            return data

        return await self._run(call)

    async def write(self, key: str, data: bytes, content_type: str) -> None:
        def call() -> None:
            extra = {"ServerSideEncryption": "AES256"} if self._encrypt else {}
            self._s3.put_object(
                Bucket=self.bucket,
                Key=key,
                Body=data,
                ContentType=content_type,
                **extra,  # type: ignore[arg-type]
            )

        await self._run(call)

    async def delete(self, key: str) -> None:
        await self._run(lambda: self._s3.delete_object(Bucket=self.bucket, Key=key))

    async def ensure_bucket(self) -> None:
        """Local and test only: create the private bucket if missing."""

        def call() -> None:
            try:
                self._s3.head_bucket(Bucket=self.bucket)
            except ClientError:
                self._s3.create_bucket(Bucket=self.bucket)

        await self._run(call)

    async def _run[T](self, call: Callable[[], T]) -> T:
        try:
            return await asyncio.to_thread(call)
        except (BotoCoreError, ClientError) as exc:
            raise StorageError(type(exc).__name__) from exc


def storage_from_settings(settings: Settings) -> ObjectStorage | None:
    """None when storage is not configured (``STORAGE_PROVIDER=none``), which staging and
    production refuse."""
    if settings.storage_provider == "none":
        if settings.telalaki_env in (Environment.STAGING, Environment.PRODUCTION):
            raise StorageConfigError("Object storage is required in staging and production")
        return None
    if settings.storage_provider != "s3":
        raise StorageConfigError(f"Unknown STORAGE_PROVIDER {settings.storage_provider!r}")
    missing = [
        name
        for name, value in (
            ("S3_ENDPOINT", settings.s3_endpoint),
            ("S3_ACCESS_KEY", settings.s3_access_key),
            ("S3_SECRET_KEY", settings.s3_secret_key),
            ("S3_BUCKET_PRIVATE", settings.s3_bucket_private),
        )
        if not value
    ]
    if missing:
        raise StorageConfigError(f"Missing storage settings: {', '.join(missing)}")
    production_like = settings.telalaki_env in (Environment.STAGING, Environment.PRODUCTION)
    if production_like and not settings.s3_server_side_encryption:
        raise StorageConfigError("S3_SERVER_SIDE_ENCRYPTION must be on (DOC-17 §8)")
    assert settings.s3_endpoint is not None
    assert settings.s3_bucket_private is not None
    public = settings.s3_public_endpoint or settings.s3_endpoint
    if production_like and not public.startswith("https://"):
        raise StorageConfigError("S3_PUBLIC_ENDPOINT must use https (DOC-18 §6)")
    return ObjectStorage(
        _client(settings.s3_endpoint, settings),
        _client(public, settings),
        settings.s3_bucket_private,
        encrypt=settings.s3_server_side_encryption,
    )
