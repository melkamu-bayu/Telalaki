"""Database role hardening (DOC-09 §9) verified with real SQL against PostgreSQL.

Environment: DATABASE_URL (app role) and MIGRATOR_DATABASE_URL (migrator role),
both migrated to head. Every "denied" case must fail with SQLSTATE 42501.
"""

import os
import pathlib
import subprocess
import sys
from collections.abc import AsyncIterator

import asyncpg
import pytest

from telalaki.core.db_grants import (
    ALL_TABLE_PRIVILEGES,
    expected_app_privileges,
    grants_sql,
)

pytestmark = pytest.mark.integration
BACKEND = pathlib.Path(__file__).resolve().parents[2]
APP_ROLE = "telalaki_app"
MIGRATOR_ROLE = "telalaki_migrator"
INSUFFICIENT_PRIVILEGE = "42501"


def _dsn(env: str) -> str:
    return os.environ[env].replace("postgresql+asyncpg://", "postgresql://", 1)


@pytest.fixture
async def app() -> AsyncIterator[asyncpg.Connection]:
    conn = await asyncpg.connect(_dsn("DATABASE_URL"))
    try:
        yield conn
    finally:
        await conn.close()


@pytest.fixture
async def migrator() -> AsyncIterator[asyncpg.Connection]:
    conn = await asyncpg.connect(_dsn("MIGRATOR_DATABASE_URL"))
    try:
        yield conn
    finally:
        await conn.close()


async def _denied(conn: asyncpg.Connection, sql: str) -> None:
    with pytest.raises(asyncpg.PostgresError) as exc:
        await conn.execute(sql)
    assert exc.value.sqlstate == INSUFFICIENT_PRIVILEGE, f"{sql}: {exc.value}"


async def test_roles_have_no_elevated_attributes(app: asyncpg.Connection) -> None:
    rows = await app.fetch(
        "SELECT rolname, rolsuper, rolcreatedb, rolcreaterole, rolreplication, rolbypassrls "
        "FROM pg_roles WHERE rolname = ANY($1::text[])",
        [APP_ROLE, MIGRATOR_ROLE],
    )
    assert {r["rolname"] for r in rows} == {APP_ROLE, MIGRATOR_ROLE}
    for r in rows:
        assert not any(
            r[k]
            for k in ("rolsuper", "rolcreatedb", "rolcreaterole", "rolreplication", "rolbypassrls")
        ), r["rolname"]


async def test_app_is_member_of_no_role(app: asyncpg.Connection) -> None:
    count = await app.fetchval(
        "SELECT count(*) FROM pg_auth_members m JOIN pg_roles r ON r.oid = m.member "
        "WHERE r.rolname = $1",
        APP_ROLE,
    )
    assert count == 0
    await _denied(app, f"SET ROLE {MIGRATOR_ROLE}")


@pytest.mark.parametrize(
    "sql",
    [
        "CREATE TABLE app_probe (id int)",
        "CREATE TEMP TABLE app_probe (id int)",
        "CREATE SCHEMA app_probe",
        "CREATE EXTENSION IF NOT EXISTS hstore",
        "CREATE FUNCTION app_probe() RETURNS int LANGUAGE sql AS 'SELECT 1'",
        "ALTER TABLE alembic_version ADD COLUMN x int",
        "CREATE INDEX ON alembic_version (version_num)",
        "DROP TABLE alembic_version",
        "TRUNCATE alembic_version",
        "INSERT INTO alembic_version VALUES ('evil')",
        "UPDATE alembic_version SET version_num = 'evil'",
        "DELETE FROM alembic_version",
    ],
)
async def test_app_cannot_manage_schema_or_alembic_version(
    app: asyncpg.Connection, sql: str
) -> None:
    await _denied(app, sql)


async def test_app_cannot_grant_itself_privileges(app: asyncpg.Connection) -> None:
    # A non-owner GRANT only raises a warning ("no privileges were granted"); what matters
    # is that the privilege really is not obtained.
    await app.execute(f"GRANT INSERT ON alembic_version TO {APP_ROLE}")
    await _denied(app, "INSERT INTO alembic_version VALUES ('evil')")


async def test_app_can_read_schema_version(app: asyncpg.Connection) -> None:
    assert await app.fetchval("SELECT version_num FROM alembic_version") is not None


async def test_migrator_ddl_and_app_runtime_dml(
    app: asyncpg.Connection, migrator: asyncpg.Connection
) -> None:
    await migrator.execute("CREATE TABLE perm_probe_regular (id int PRIMARY KEY, v int)")
    try:
        await migrator.execute("ALTER TABLE perm_probe_regular ADD COLUMN w int")
        await app.execute("INSERT INTO perm_probe_regular (id, v) VALUES (1, 1)")
        await app.execute("UPDATE perm_probe_regular SET v = 2 WHERE id = 1")
        assert await app.fetchval("SELECT v FROM perm_probe_regular WHERE id = 1") == 2
        await app.execute("DELETE FROM perm_probe_regular WHERE id = 1")
        await _denied(app, "TRUNCATE perm_probe_regular")
        await _denied(app, "ALTER TABLE perm_probe_regular ADD COLUMN z int")
        await _denied(app, "DROP TABLE perm_probe_regular")
        await _denied(
            app,
            "CREATE TRIGGER t BEFORE INSERT ON perm_probe_regular "
            "FOR EACH ROW EXECUTE FUNCTION suppress_redundant_updates_trigger()",
        )
    finally:
        await migrator.execute("DROP TABLE perm_probe_regular")


async def test_append_only_grants_block_update_and_delete(
    app: asyncpg.Connection, migrator: asyncpg.Connection
) -> None:
    """Same SQL the migrations use for audit_logs / ledger_* (DOC-09 §9)."""
    table = "perm_probe_append_only"
    await migrator.execute("CREATE TABLE perm_probe_append_only (id int PRIMARY KEY, v int)")
    try:
        for statement in grants_sql(table, APP_ROLE, expected_app_privileges("audit_logs")):
            await migrator.execute(statement)
        await app.execute("INSERT INTO perm_probe_append_only VALUES (1, 1)")
        assert await app.fetchval("SELECT count(*) FROM perm_probe_append_only") == 1
        await _denied(app, "UPDATE perm_probe_append_only SET v = 2")
        await _denied(app, "DELETE FROM perm_probe_append_only")
        await _denied(app, "TRUNCATE perm_probe_append_only")
    finally:
        await migrator.execute("DROP TABLE perm_probe_append_only")


async def test_every_table_matches_policy(app: asyncpg.Connection) -> None:
    """Catches a migration that forgets the grants for an append-only table."""
    tables = await app.fetch(
        "SELECT tablename, tableowner FROM pg_tables WHERE schemaname = 'public' "
        "AND tableowner <> 'postgres'"
    )
    assert tables, "expected migrated tables"
    for row in tables:
        name = row["tablename"]
        assert row["tableowner"] == MIGRATOR_ROLE, f"{name} owned by {row['tableowner']}"
        actual = {
            p
            for p in ALL_TABLE_PRIVILEGES
            if await app.fetchval(
                "SELECT has_table_privilege($1, $2, $3)", APP_ROLE, f"public.{name}", p
            )
        }
        assert actual == set(expected_app_privileges(name)), name


def test_alembic_refuses_to_run_as_app_role() -> None:
    env = {**os.environ}  # DATABASE_URL is the app role here
    result = subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-m", "alembic", "-c", str(BACKEND / "alembic.ini"), "upgrade", "head"],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode != 0
    assert "Refusing to migrate as 'telalaki_app'" in result.stderr


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE audit_logs SET action = 'tampered'",
        "DELETE FROM audit_logs",
        "TRUNCATE audit_logs",
        "ALTER TABLE audit_logs DISABLE TRIGGER ALL",
        "DROP TABLE audit_logs",
    ],
)
async def test_real_audit_log_is_append_only_for_the_app(app: asyncpg.Connection, sql: str) -> None:
    """The live audit table, not only a probe: the app can never rewrite history."""
    await _denied(app, sql)
