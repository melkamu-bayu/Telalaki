"""Request id per request (DOC-07 §13): taken from X-Request-ID when it is a valid
UUID, otherwise a new UUIDv7. Returned in the response header and bound to logs."""

import uuid
from collections.abc import Awaitable, Callable

import structlog
from fastapi import Request, Response

from telalaki.core.ids import uuid7

HEADER = "X-Request-ID"


def _incoming_id(request: Request) -> str | None:
    raw = request.headers.get(HEADER)
    if raw is None or len(raw) > 64:
        return None
    try:
        return str(uuid.UUID(raw))
    except ValueError:
        return None


async def request_id_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    request_id = _incoming_id(request) or str(uuid7())
    request.state.request_id = request_id
    structlog.contextvars.clear_contextvars()
    structlog.contextvars.bind_contextvars(request_id=request_id)
    response = await call_next(request)
    response.headers[HEADER] = request_id
    return response
