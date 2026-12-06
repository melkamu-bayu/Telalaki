import socket
import urllib.request
from collections.abc import Callable

import httpx
from fastapi import APIRouter, FastAPI

from telalaki.core import metrics


def _count(method: str, route: str, status: str) -> float:
    value = metrics.registry.get_sample_value(
        "telalaki_http_requests_total",
        {"app": "api", "method": method, "route": route, "status": status},
    )
    return value or 0.0


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


async def test_requests_are_counted_by_route_template(
    app_factory: Callable[..., FastAPI],
) -> None:
    app = app_factory()

    # Nested like the real API: /v1 + /things.
    things = APIRouter(prefix="/things")

    @things.get("/{thing_id}")
    async def thing(thing_id: str) -> dict[str, str]:
        return {"id": thing_id}

    v1 = APIRouter(prefix="/v1")
    v1.include_router(things)
    app.include_router(v1)

    before = _count("GET", "/v1/things/{thing_id}", "200")
    missing = _count("GET", "unmatched", "404")
    health = _count("GET", "/healthz", "200")
    async with httpx.AsyncClient(
        transport=httpx.ASGITransport(app=app), base_url="http://test"
    ) as c:
        for i in range(3):
            assert (await c.get(f"/v1/things/{i}-secret-id")).status_code == 200
        assert (await c.get("/no/such/path/123")).status_code == 404
        assert (await c.get("/healthz")).status_code == 200
        # The scrape endpoint is never served on the application port.
        assert (await c.get("/metrics")).status_code == 404

    assert _count("GET", "/v1/things/{thing_id}", "200") == before + 3
    assert _count("GET", "unmatched", "404") >= missing + 1
    assert _count("GET", "/healthz", "200") == health  # probes are not counted
    # Raw paths (with ids) never become labels.
    labels = {
        s.labels.get("route")
        for m in metrics.registry.collect()
        for s in m.samples
        if s.name == "telalaki_http_requests_total"
    }
    assert not any("secret-id" in (r or "") for r in labels)


def test_scrape_endpoint_serves_the_registry() -> None:
    port = _free_port()
    server = metrics.serve(port)
    try:
        metrics.GAUGES["drivers_online"].set(7)
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/metrics", timeout=5) as r:
            text = r.read().decode()
    finally:
        server.shutdown()
    assert "telalaki_drivers_online 7.0" in text
    assert "telalaki_http_request_duration_seconds_bucket" in text
