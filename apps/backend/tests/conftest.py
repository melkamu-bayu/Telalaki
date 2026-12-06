from collections.abc import AsyncIterator, Callable

import httpx
import pytest
from fastapi import FastAPI

from telalaki.core.app_factory import build_app
from telalaki.core.config import Environment, Settings
from telalaki.core.health import Check


def make_settings(env: Environment = Environment.TEST, **overrides: object) -> Settings:
    values: dict[str, object] = {
        "telalaki_env": env,
        "database_url": "postgresql+asyncpg://user:not-a-real-password@localhost:5432/telalaki",
    }
    values.update(overrides)
    return Settings(**values)  # type: ignore[arg-type]


async def _ok() -> None:
    return None


@pytest.fixture
def app_factory() -> Callable[..., FastAPI]:
    def factory(checks: dict[str, Check] | None = None, **settings: object) -> FastAPI:
        return build_app(
            "test",
            settings=make_settings(**settings),  # type: ignore[arg-type]
            readiness_checks=checks if checks is not None else {"database": _ok},
        )

    return factory


@pytest.fixture
async def client(app_factory: Callable[..., FastAPI]) -> AsyncIterator[httpx.AsyncClient]:
    app = app_factory()
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
        yield c
