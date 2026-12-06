"""Liveness and readiness endpoints (DOC-20 §6).

/healthz has no dependencies. /readyz checks PostgreSQL and Redis with a timeout
and reports which dependency failed, without exposing connection details.
"""

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

from telalaki.core.errors import problem

Check = Callable[[], Awaitable[None]]

router = APIRouter(tags=["health"])


@router.get("/healthz")
async def healthz() -> dict[str, str]:
    return {"status": "ok"}


@router.get("/readyz", response_model=None)
async def readyz(request: Request) -> JSONResponse | dict[str, Any]:
    checks: dict[str, Check] = request.app.state.readiness_checks
    timeout: float = request.app.state.readiness_timeout_s
    results: dict[str, str] = {}
    for name, check in checks.items():
        try:
            await asyncio.wait_for(check(), timeout=timeout)
            results[name] = "ok"
        except Exception:  # any failure means "not ready"
            results[name] = "unavailable"
    if all(v == "ok" for v in results.values()):
        return {"status": "ok", "checks": results}
    return problem(
        request, 503, "SERVICE_UNAVAILABLE", "Service unavailable", extra={"checks": results}
    )
