import uuid
from collections.abc import Callable

import httpx
from fastapi import FastAPI
from pydantic import BaseModel, ConfigDict

from telalaki.core.errors import AppError


class Payload(BaseModel):
    model_config = ConfigDict(extra="forbid")
    quantity: int


def _app(app_factory: Callable[..., FastAPI]) -> FastAPI:
    app = app_factory()

    @app.post("/echo")
    async def echo(payload: Payload) -> Payload:
        return payload

    @app.get("/conflict")
    async def conflict() -> None:
        raise AppError(409, "QUOTE_EXPIRED", "Quote expired", "Please refresh the price.")

    @app.get("/boom")
    async def boom() -> None:
        raise RuntimeError("secret internal detail")

    return app


def _client(app: FastAPI) -> httpx.AsyncClient:
    transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
    return httpx.AsyncClient(transport=transport, base_url="http://test")


async def test_unknown_route_is_problem_details(client: httpx.AsyncClient) -> None:
    r = await client.get("/v1/nope")
    assert r.status_code == 404
    assert r.headers["content-type"] == "application/problem+json"
    body = r.json()
    assert body["code"] == "NOT_FOUND"
    assert body["type"] == "https://docs.telalaki.et/errors/not-found"
    assert body["instance"] == "/v1/nope"
    assert body["request_id"] == r.headers["X-Request-ID"]


async def test_validation_error_lists_fields(app_factory: Callable[..., FastAPI]) -> None:
    async with _client(_app(app_factory)) as c:
        r = await c.post("/echo", json={"quantity": "many", "unknown": 1})
    assert r.status_code == 422
    body = r.json()
    assert body["code"] == "VALIDATION_ERROR"
    fields = {e["field"] for e in body["errors"]}
    assert fields == {"quantity", "unknown"}  # unknown fields are rejected (DOC-10 §5)


async def test_app_error_renders_code_and_detail(app_factory: Callable[..., FastAPI]) -> None:
    async with _client(_app(app_factory)) as c:
        r = await c.get("/conflict")
    assert r.status_code == 409
    body = r.json()
    assert body["code"] == "QUOTE_EXPIRED"
    assert body["type"] == "https://docs.telalaki.et/errors/quote-expired"
    assert body["detail"] == "Please refresh the price."


async def test_unhandled_error_does_not_leak(app_factory: Callable[..., FastAPI]) -> None:
    async with _client(_app(app_factory)) as c:
        r = await c.get("/boom")
    assert r.status_code == 500
    assert r.json()["code"] == "INTERNAL_ERROR"
    assert "secret internal detail" not in r.text


async def test_request_id_kept_when_valid_uuid(client: httpx.AsyncClient) -> None:
    rid = str(uuid.uuid4())
    r = await client.get("/healthz", headers={"X-Request-ID": rid})
    assert r.headers["X-Request-ID"] == rid


async def test_request_id_replaced_when_invalid(client: httpx.AsyncClient) -> None:
    r = await client.get("/healthz", headers={"X-Request-ID": "<script>"})
    assert uuid.UUID(r.headers["X-Request-ID"]).version == 7
