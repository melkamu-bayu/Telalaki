"""Prometheus metrics (DOC-20 §14) on a separate internal port.

The public ingress routes only to the application port, so ``/metrics`` is never reachable
from the internet; Prometheus scrapes ``METRICS_PORT`` inside the cluster. Labels are kept
to bounded sets: the route *template* (``/v1/trips/{trip_id}``), never the raw path.
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

import structlog
from fastapi import Request, Response
from prometheus_client import CollectorRegistry, Counter, Gauge, Histogram, start_http_server

log = structlog.get_logger(__name__)

registry = CollectorRegistry(auto_describe=True)

HTTP_REQUESTS = Counter(
    "telalaki_http_requests_total",
    "HTTP requests handled",
    ["app", "method", "route", "status"],
    registry=registry,
)
HTTP_LATENCY = Histogram(
    "telalaki_http_request_duration_seconds",
    "HTTP request duration",
    ["app", "method", "route"],
    buckets=(0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
    registry=registry,
)
# Business and backlog gauges named in DOC-20 §14, refreshed by the API process.
GAUGES = {
    name: Gauge(f"telalaki_{name}", help_text, registry=registry)
    for name, help_text in {
        "trips_active": "Trips not yet finished",
        "trips_searching": "Trips waiting for a driver",
        "drivers_online": "Drivers online",
        "outbox_backlog": "Outbox events not yet processed",
        "outbox_oldest_age_seconds": "Age of the oldest unprocessed outbox event",
        "gauges_last_success_timestamp": "When the gauges were last refreshed",
    }.items()
}

Next = Callable[[Request], Awaitable[Response]]


def route_template(scope: Mapping[str, Any]) -> str:
    """The matched route's template with the prefixes of the routers it is nested in
    (``/v1/catalog/app-config``). FastAPI keeps only the innermost router's path on the
    route, so the prefix is taken from the request path's leading segments, which never
    hold parameters."""
    route = scope.get("route")
    inner = getattr(route, "path", None)
    if not inner:
        return "unmatched"
    path_segments = str(scope.get("path", "")).rstrip("/").split("/")
    inner_segments = inner.rstrip("/").split("/")
    extra = len(path_segments) - len(inner_segments)
    prefix = "/".join(path_segments[1 : extra + 1]) if extra > 0 else ""
    return f"/{prefix}{inner}" if prefix else inner


def http_middleware(app_name: str) -> Callable[[Request, Next], Awaitable[Response]]:
    async def middleware(request: Request, call_next: Next) -> Response:
        start = time.perf_counter()
        status = 500
        try:
            response = await call_next(request)
            status = response.status_code
            return response
        finally:
            template = route_template(request.scope)
            if template not in ("/healthz", "/readyz"):
                HTTP_REQUESTS.labels(app_name, request.method, template, str(status)).inc()
                HTTP_LATENCY.labels(app_name, request.method, template).observe(
                    time.perf_counter() - start
                )

    return middleware


def serve(port: int) -> Any:
    """Starts the scrape endpoint; returns the server, to be shut down with the app."""
    server, _thread = start_http_server(port, addr="0.0.0.0", registry=registry)  # noqa: S104  # nosec B104 - in-cluster scrape port, never routed by the ingress
    log.info("metrics_listening", port=port)
    return server


async def refresh_forever(
    collect: Callable[[], Awaitable[Mapping[str, float]]], every_s: float = 30.0
) -> None:
    """Keeps the gauges current; a failed refresh is logged and leaves the old values (the
    stale ``gauges_last_success_timestamp`` is what an alert watches)."""
    while True:
        try:
            values = await collect()
            for name, value in values.items():
                GAUGES[name].set(value)
            GAUGES["gauges_last_success_timestamp"].set(time.time())
        except asyncio.CancelledError:
            raise
        except Exception:
            log.warning("metrics_refresh_failed", exc_info=True)
        await asyncio.sleep(every_s)
