from collections.abc import Callable

import httpx
import pytest
from fastapi import FastAPI
from pydantic import ValidationError

from telalaki.core.config import Environment
from tests.conftest import make_settings


def test_cors_origins_split_from_comma_list() -> None:
    s = make_settings(cors_allowed_origins="http://a.test, http://b.test")
    assert s.cors_allowed_origins == ["http://a.test", "http://b.test"]


def test_cors_wildcard_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(cors_allowed_origins="*")


def test_unknown_environment_rejected() -> None:
    with pytest.raises(ValidationError):
        make_settings(env="prod")  # type: ignore[arg-type]


@pytest.mark.parametrize("env", list(Environment))
def test_only_production_is_production(env: Environment) -> None:
    assert make_settings(env).is_production is (env is Environment.PRODUCTION)


def test_secrets_not_in_repr() -> None:
    s = make_settings()
    assert "not-a-real-password" not in repr(s)
    assert "not-a-real-password" not in str(s.model_dump())


async def test_api_docs_hidden_in_production(app_factory: Callable[..., FastAPI]) -> None:
    for env, expected in ((Environment.STAGING, 200), (Environment.PRODUCTION, 404)):
        app = app_factory(env=env)
        transport = httpx.ASGITransport(app=app)
        async with httpx.AsyncClient(transport=transport, base_url="http://test") as c:
            assert (await c.get("/openapi.json")).status_code == expected


@pytest.mark.parametrize("env", ["staging", "production"])
def test_public_links_must_be_secure_outside_local(env: str) -> None:
    from telalaki.core.config import check_public_urls

    settings = make_settings(Environment(env))
    with pytest.raises(RuntimeError, match="PUBLIC_TRACKING_BASE_URL"):
        check_public_urls(settings)
    secure = settings.model_copy(
        update={
            "public_tracking_base_url": "https://telalaki.et/t",
            "realtime_public_url": "wss://ws.telalaki.et/v1/ws",
        }
    )
    check_public_urls(secure)
