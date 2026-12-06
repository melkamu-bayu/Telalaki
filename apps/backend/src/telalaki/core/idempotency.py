"""Idempotent requests (DOC-10 §8).

Endpoints marked (I) require an ``Idempotency-Key`` (UUID). The key, a hash of the request
and the response are stored for 24 h in the same transaction as the change itself:

- same key and same body: the stored response is replayed;
- same key and another body: ``409 IDEMPOTENCY_KEY_REUSED``;
- two requests with one key at once: the second waits on the key's primary key, then
  replays the first one's response.

Failed requests (4xx/5xx) roll back with their transaction and are not stored, so the client
may retry them with the same key.
"""

import datetime as dt
import hashlib
import json
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import delete, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.idempotency_model import IdempotencyKey

TTL = dt.timedelta(hours=24)


def key_required() -> AppError:
    return AppError(
        400,
        "BAD_REQUEST",
        "Idempotency-Key header required",
        errors=[{"field": "Idempotency-Key", "code": "required", "message": "Send a UUID."}],
    )


def key_reused() -> AppError:
    return AppError(
        409,
        "IDEMPOTENCY_KEY_REUSED",
        "This Idempotency-Key was used for a different request",
    )


def parse_key(raw: str | None) -> str:
    if raw is None:
        raise key_required()
    try:
        return str(uuid.UUID(raw))
    except ValueError as exc:
        raise key_required() from exc


def request_hash(body: Any) -> str:
    canonical = json.dumps(body, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


@dataclass(frozen=True)
class Replay:
    status: int
    body: dict[str, Any]


async def claim(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    endpoint: str,
    key: str,
    body_hash: str,
    now: dt.datetime | None = None,
) -> Replay | None:
    """Claim the key for this request, or return the response to replay.

    The claim is a row lock inside the caller's transaction; the caller must call
    :func:`store` before committing.
    """
    now = now or dt.datetime.now(dt.UTC)
    # An expired key may be used again.
    await session.execute(
        delete(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.endpoint == endpoint,
            IdempotencyKey.key == key,
            IdempotencyKey.expires_at <= now,
        )
    )
    inserted = await session.scalar(
        insert(IdempotencyKey)
        .values(
            key=key,
            user_id=user_id,
            endpoint=endpoint,
            request_hash=body_hash,
            expires_at=now + TTL,
        )
        .on_conflict_do_nothing()
        .returning(IdempotencyKey.key)
    )
    if inserted is not None:
        return None
    row = await session.scalar(
        select(IdempotencyKey).where(
            IdempotencyKey.user_id == user_id,
            IdempotencyKey.endpoint == endpoint,
            IdempotencyKey.key == key,
        )
    )
    if row is None or row.request_hash != body_hash:
        raise key_reused()
    if row.response_status is None or row.response_body is None:
        raise key_reused()  # never committed without a response
    return Replay(row.response_status, row.response_body)


async def store(
    session: AsyncSession,
    *,
    user_id: uuid.UUID,
    endpoint: str,
    key: str,
    status: int,
    body: dict[str, Any],
) -> None:
    row = await session.get(IdempotencyKey, (user_id, endpoint, key))
    if row is None:  # pragma: no cover - claim() inserted it in this transaction
        raise RuntimeError("idempotency key was not claimed")
    row.response_status = status
    row.response_body = body
