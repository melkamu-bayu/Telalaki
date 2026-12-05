"""Needs the local stack (``make up``) or CI service containers.

Environment: DATABASE_URL (app role), MIGRATOR_DATABASE_URL, REDIS_URL.
"""

import os
import pathlib
import subprocess
import sys

import httpx
import pytest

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


def test_migrations_upgrade_downgrade_upgrade() -> None:
    for step in (("upgrade", "head"), ("downgrade", "base"), ("upgrade", "head")):
        result = _alembic(*step)
        assert result.returncode == 0, result.stderr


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
