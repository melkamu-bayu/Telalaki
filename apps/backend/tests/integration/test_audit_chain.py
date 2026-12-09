"""Hash-chained audit log against real PostgreSQL (DOC-18 §9).

Audit rows are append-only (the app role cannot delete them), so every test works inside
a transaction that is rolled back and leaves the database unchanged.
"""

import asyncio
import os
import uuid
from collections.abc import AsyncIterator

import pytest
from sqlalchemy import text
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, create_async_engine

from telalaki.modules.audit.api import AuditEntry, record, verify_chain

pytestmark = pytest.mark.integration


def _entry(action: str = "admin.login", **kw: object) -> AuditEntry:
    values: dict[str, object] = {
        "actor_type": "ADMIN",
        "actor_id": uuid.uuid4(),
        "action": action,
        "entity_type": "admin_user",
        "entity_id": str(uuid.uuid4()),
        "after_state": {"status": "ACTIVE", "note": "ተላላኪ", "count": 3},
        "ip_address": "196.188.1.10",
        "request_id": str(uuid.uuid4()),
    }
    values.update(kw)
    return AuditEntry(**values)  # type: ignore[arg-type]


@pytest.fixture
async def engine() -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(os.environ["DATABASE_URL"])
    try:
        yield eng
    finally:
        await eng.dispose()


@pytest.fixture
async def migrator_engine() -> AsyncIterator[AsyncEngine]:
    eng = create_async_engine(os.environ["MIGRATOR_DATABASE_URL"])
    try:
        yield eng
    finally:
        await eng.dispose()


async def test_entries_chain_and_verify(engine: AsyncEngine) -> None:
    async with AsyncSession(engine) as session:
        first = await record(session, _entry("admin.login"))
        second = await record(session, _entry("admin.mfa_reset", reason="lost device"))
        assert second.prev_hash == first.row_hash
        assert len(second.row_hash) == 64
        result = await verify_chain(session)
        assert result.ok, result
        assert result.checked >= 2
        await session.rollback()


async def test_tampering_is_detected(migrator_engine: AsyncEngine) -> None:
    # A privileged role (the table owner) can change rows; the chain must expose it.
    async with AsyncSession(migrator_engine) as session:
        await record(session, _entry())
        target = await record(session, _entry("role.change", after_state={"role": "ANALYST"}))
        await record(session, _entry())
        await session.execute(
            text('UPDATE audit_logs SET after_state = \'{"role": "SUPER_ADMIN"}\' WHERE id = :id'),
            {"id": target.id},
        )
        result = await verify_chain(session)
        assert not result.ok
        assert result.first_bad_id == target.id
        await session.rollback()


async def test_deleted_entry_is_detected(migrator_engine: AsyncEngine) -> None:
    async with AsyncSession(migrator_engine) as session:
        await record(session, _entry())
        removed = await record(session, _entry())
        after = await record(session, _entry())
        await session.execute(text("DELETE FROM audit_logs WHERE id = :id"), {"id": removed.id})
        result = await verify_chain(session)
        assert not result.ok
        assert result.first_bad_id == after.id
        await session.rollback()


async def test_app_role_cannot_rewrite_history(engine: AsyncEngine) -> None:
    async with AsyncSession(engine) as session:
        row = await record(session, _entry())
        with pytest.raises(DBAPIError, match="permission denied"):
            await session.execute(
                text("UPDATE audit_logs SET reason = 'x' WHERE id = :id"), {"id": row.id}
            )
        await session.rollback()


async def test_rolled_back_entry_leaves_no_trace(engine: AsyncEngine) -> None:
    async with AsyncSession(engine) as session:
        row = await record(session, _entry())
        row_id = row.id
        await session.rollback()
        found = await session.scalar(
            text("SELECT count(*) FROM audit_logs WHERE id = :id"), {"id": row_id}
        )
        assert found == 0


async def test_concurrent_writers_are_serialized(engine: AsyncEngine) -> None:
    """While one transaction holds the chain, a second writer waits instead of forking it."""
    async with AsyncSession(engine) as first, AsyncSession(engine) as second:
        await record(first, _entry())
        await second.execute(text("SET LOCAL lock_timeout = '300ms'"))
        with pytest.raises(DBAPIError, match="lock timeout"):
            await record(second, _entry())
        await second.rollback()

        # Once the first transaction ends, the second writer proceeds.
        waiter = asyncio.create_task(record(second, _entry()))
        await asyncio.sleep(0.2)
        assert not waiter.done()
        await first.rollback()
        row = await asyncio.wait_for(waiter, timeout=5)
        assert row.id is not None
        assert (await verify_chain(second)).ok
        await second.rollback()


def test_entry_validation() -> None:
    with pytest.raises(ValueError, match="actor_type"):
        _entry(actor_type="ROBOT")
    with pytest.raises(ValueError, match="does not appear to be an IPv4 or IPv6 address"):
        _entry(ip_address="not-an-ip")
