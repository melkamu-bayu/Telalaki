"""Hash-chained audit trail (DOC-09 §3, DOC-18 §9).

Every entry stores ``row_hash = SHA-256(prev_hash || canonical_json(entry))``, so changing,
removing or reordering a past entry breaks every later hash and :func:`verify_chain`
reports the first bad id. The application role cannot UPDATE or DELETE audit rows at all
(``telalaki.core.db_grants``); the chain also detects tampering by a privileged role.

Appends are serialized with a transaction-scoped advisory lock, so concurrent writers
cannot fork the chain. The lock is held until the caller's transaction ends: audit writes
belong in short transactions. Entries are committed (or rolled back) with the business
change they describe.
"""

import datetime as dt
import hashlib
import ipaddress
import json
import uuid
from dataclasses import dataclass, field
from typing import Any

from sqlalchemy import select, text
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.audit.models import ACTOR_TYPES, AuditLog

# Arbitrary fixed key for pg_advisory_xact_lock; unique to the audit chain.
AUDIT_CHAIN_LOCK_KEY = 7_301_001
GENESIS = ""


@dataclass(frozen=True)
class AuditEntry:
    actor_type: str  # ADMIN / CUSTOMER / DRIVER / SYSTEM
    actor_id: uuid.UUID | None
    action: str  # e.g. "admin.login", "driver.approve"
    entity_type: str
    entity_id: str
    before_state: dict[str, Any] | None = None
    after_state: dict[str, Any] | None = None
    reason: str | None = None
    ip_address: str | None = None
    user_agent: str | None = None
    request_id: str | None = None
    occurred_at: dt.datetime = field(default_factory=lambda: dt.datetime.now(dt.UTC))

    def __post_init__(self) -> None:
        if self.actor_type not in ACTOR_TYPES:
            raise ValueError(f"unknown actor_type {self.actor_type!r}")
        if self.occurred_at.tzinfo is None:
            raise ValueError("occurred_at must be timezone-aware")
        if self.ip_address is not None:
            ipaddress.ip_address(self.ip_address)  # raises ValueError if invalid


@dataclass(frozen=True)
class ChainVerification:
    ok: bool
    checked: int
    first_bad_id: int | None = None


def _normalize_ip(value: object) -> str | None:
    if value is None:
        return None
    return str(ipaddress.ip_interface(str(value)).ip)


def canonical_json(fields: dict[str, Any]) -> str:
    """Deterministic JSON. Raises TypeError for values that do not round-trip through JSONB
    exactly (e.g. Decimal, datetime inside states): callers convert them to strings."""
    return json.dumps(fields, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def _hash_fields(
    *,
    occurred_at: dt.datetime,
    actor_type: str,
    actor_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: str,
    before_state: dict[str, Any] | None,
    after_state: dict[str, Any] | None,
    reason: str | None,
    ip_address: object,
    user_agent: str | None,
    request_id: str | None,
) -> dict[str, Any]:
    return {
        "occurred_at": occurred_at.astimezone(dt.UTC).isoformat(timespec="microseconds"),
        "actor_type": actor_type,
        "actor_id": str(actor_id) if actor_id else None,
        "action": action,
        "entity_type": entity_type,
        "entity_id": entity_id,
        "before_state": before_state,
        "after_state": after_state,
        "reason": reason,
        "ip_address": _normalize_ip(ip_address),
        "user_agent": user_agent,
        "request_id": request_id,
    }


def compute_row_hash(prev_hash: str | None, fields: dict[str, Any]) -> str:
    material = (prev_hash or GENESIS) + canonical_json(fields)
    return hashlib.sha256(material.encode("utf-8")).hexdigest()


async def record(session: AsyncSession, entry: AuditEntry) -> AuditLog:
    """Append ``entry`` to the chain inside the caller's transaction and flush it."""
    await session.execute(text("SELECT pg_advisory_xact_lock(:k)"), {"k": AUDIT_CHAIN_LOCK_KEY})
    prev_hash = await session.scalar(
        select(AuditLog.row_hash).order_by(AuditLog.id.desc()).limit(1)
    )
    occurred_at = entry.occurred_at.astimezone(dt.UTC)
    fields = _hash_fields(
        occurred_at=occurred_at,
        actor_type=entry.actor_type,
        actor_id=entry.actor_id,
        action=entry.action,
        entity_type=entry.entity_type,
        entity_id=entry.entity_id,
        before_state=entry.before_state,
        after_state=entry.after_state,
        reason=entry.reason,
        ip_address=entry.ip_address,
        user_agent=entry.user_agent,
        request_id=entry.request_id,
    )
    row = AuditLog(
        occurred_at=occurred_at,
        actor_type=entry.actor_type,
        actor_id=entry.actor_id,
        action=entry.action,
        entity_type=entry.entity_type,
        entity_id=entry.entity_id,
        before_state=entry.before_state,
        after_state=entry.after_state,
        reason=entry.reason,
        ip_address=entry.ip_address,
        user_agent=entry.user_agent,
        request_id=entry.request_id,
        prev_hash=prev_hash,
        row_hash=compute_row_hash(prev_hash, fields),
    )
    session.add(row)
    await session.flush()
    return row


async def verify_chain(session: AsyncSession, batch_size: int = 1000) -> ChainVerification:
    """Recompute every hash in id order. Intended for a scheduled job and for tests.

    Reads plain rows (not ORM objects) so the caller's session state is untouched.
    """
    table = AuditLog.__table__
    expected_prev: str | None = None
    checked = 0
    last_id = 0
    while True:
        rows = (
            await session.execute(
                select(table).where(table.c.id > last_id).order_by(table.c.id).limit(batch_size)
            )
        ).all()
        if not rows:
            return ChainVerification(ok=True, checked=checked)
        for row in rows:
            fields = _hash_fields(
                occurred_at=row.occurred_at,
                actor_type=row.actor_type,
                actor_id=row.actor_id,
                action=row.action,
                entity_type=row.entity_type,
                entity_id=row.entity_id,
                before_state=row.before_state,
                after_state=row.after_state,
                reason=row.reason,
                ip_address=row.ip_address,
                user_agent=row.user_agent,
                request_id=row.request_id,
            )
            if row.prev_hash != expected_prev or row.row_hash != compute_row_hash(
                row.prev_hash, fields
            ):
                return ChainVerification(ok=False, checked=checked, first_bad_id=row.id)
            expected_prev = row.row_hash
            checked += 1
            last_id = row.id


@dataclass(frozen=True)
class AuditQuery:
    actor_type: str | None = None
    actor_id: uuid.UUID | None = None
    action: str | None = None  # exact, or a prefix ending in "." (e.g. "trip.")
    entity_type: str | None = None
    entity_id: str | None = None
    occurred_from: dt.datetime | None = None
    occurred_to: dt.datetime | None = None


@dataclass(frozen=True)
class AuditRow:
    id: int
    occurred_at: dt.datetime
    actor_type: str
    actor_id: uuid.UUID | None
    action: str
    entity_type: str
    entity_id: str
    before_state: dict[str, Any] | None
    after_state: dict[str, Any] | None
    reason: str | None
    ip_address: str | None
    request_id: str | None
    row_hash: str


async def search(
    session: AsyncSession, q: AuditQuery, *, before_id: int | None, limit: int
) -> list[AuditRow]:
    """Newest first; page with ``before_id`` (the last id of the previous page)."""
    query = select(AuditLog)
    if q.actor_type is not None:
        query = query.where(AuditLog.actor_type == q.actor_type)
    if q.actor_id is not None:
        query = query.where(AuditLog.actor_id == q.actor_id)
    if q.action is not None:
        query = query.where(
            AuditLog.action.startswith(q.action, autoescape=True)
            if q.action.endswith(".")
            else AuditLog.action == q.action
        )
    if q.entity_type is not None:
        query = query.where(AuditLog.entity_type == q.entity_type)
    if q.entity_id is not None:
        query = query.where(AuditLog.entity_id == q.entity_id)
    if q.occurred_from is not None:
        query = query.where(AuditLog.occurred_at >= q.occurred_from)
    if q.occurred_to is not None:
        query = query.where(AuditLog.occurred_at < q.occurred_to)
    if before_id is not None:
        query = query.where(AuditLog.id < before_id)
    rows = await session.scalars(query.order_by(AuditLog.id.desc()).limit(limit))
    return [
        AuditRow(
            r.id, r.occurred_at, r.actor_type, r.actor_id, r.action, r.entity_type, r.entity_id,
            r.before_state, r.after_state, r.reason,
            str(r.ip_address) if r.ip_address is not None else None, r.request_id, r.row_hash,
        )
        for r in rows
    ]  # fmt: skip
