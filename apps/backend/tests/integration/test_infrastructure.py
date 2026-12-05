"""Needs the local stack (``make up``) or CI service containers.

Environment: DATABASE_URL (app role), MIGRATOR_DATABASE_URL, REDIS_URL.
"""

import os
import pathlib
import subprocess
import sys

import httpx
import pytest
from alembic.config import Config
from alembic.script import ScriptDirectory

from telalaki.core.app_factory import build_app
from telalaki.core.config import Settings

pytestmark = pytest.mark.integration
BACKEND = pathlib.Path(__file__).resolve().parents[2]


def _alembic(*args: str) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "DATABASE_URL": os.environ["MIGRATOR_DATABASE_URL"]}
    return subprocess.run(  # noqa: S603 - fixed arguments
        [sys.executable, "-m", "alembic", "-c", str(BACKEND / "alembic.ini"), *args],
        cwd=BACKEND,
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )


def _current_revision() -> str | None:
    result = _alembic("current")
    assert result.returncode == 0, result.stderr
    line = result.stdout.strip().splitlines()
    return line[-1].split()[0] if line else None


def _head_revision() -> str:
    config = Config(str(BACKEND / "alembic.ini"))
    head = ScriptDirectory.from_config(config).get_current_head()
    assert head is not None
    return head


def test_migrations_upgrade_downgrade_upgrade() -> None:
    """Checks the committed database state, not only exit codes."""
    head = _head_revision()
    for step, expected in (("upgrade", head), ("downgrade", None), ("upgrade", head)):
        result = _alembic(step, "head" if step == "upgrade" else "base")
        assert result.returncode == 0, result.stderr
        assert _current_revision() == expected, f"after {step}"
    # The models and the migrated database must not differ (DOC-09 §10: drift check).
    drift = _alembic("check")
    assert drift.returncode == 0, drift.stdout + drift.stderr


async def test_readyz_with_real_database_and_redis() -> None:
    app = build_app("integration", settings=Settings())  # type: ignore[call-arg]
    transport = httpx.ASGITransport(app=app)
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(transport=transport, base_url="http://test") as c,
    ):
        r = await c.get("/readyz")
    assert r.status_code == 200, r.text
    assert r.json()["checks"] == {"database": "ok", "redis": "ok"}
