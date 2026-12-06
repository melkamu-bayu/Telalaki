import asyncio
from collections.abc import Callable

import httpx
from fastapi import FastAPI


async def _ok() -> None:
    return None


async def _fail() -> None:
    raise ConnectionError("db down at 10.0.0.5")


async def _slow() -> None:
    await asyncio.sleep(5)


def _client(app: FastAPI) -> httpx.AsyncClient:
    return httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url="http://test")


async def test_healthz_has_no_dependencies(app_factory: Callable[..., FastAPI]) -> None:
    async with _client(app_factory(checks={"database": _fail})) as c:
        r = await c.get("/healthz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok"}


async def test_readyz_ok_when_all_checks_pass(app_factory: Callable[..., FastAPI]) -> None:
    async with _client(app_factory(checks={"database": _ok, "redis": _ok})) as c:
        r = await c.get("/readyz")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "checks": {"database": "ok", "redis": "ok"}}


async def test_readyz_503_names_failed_dependency_without_details(
    app_factory: Callable[..., FastAPI],
) -> None:
    async with _client(app_factory(checks={"database": _fail, "redis": _ok})) as c:
        r = await c.get("/readyz")
    assert r.status_code == 503
    assert r.headers["content-type"] == "application/problem+json"
    body = r.json()
    assert body["code"] == "SERVICE_UNAVAILABLE"
    assert body["checks"] == {"database": "unavailable", "redis": "ok"}
    assert "10.0.0.5" not in r.text


async def test_readyz_times_out_slow_dependency(app_factory: Callable[..., FastAPI]) -> None:
    app = app_factory(checks={"redis": _slow}, readiness_timeout_s=0.05)
    async with _client(app) as c:
        r = await c.get("/readyz")
    assert r.status_code == 503
    assert r.json()["checks"] == {"redis": "unavailable"}
