"""Shared FastAPI dependencies: database session, Redis and client metadata."""

from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import Depends, Request
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.config import Settings, get_settings
from telalaki.core.errors import AppError


def settings_dep() -> Settings:
    return get_settings()


async def db_session(request: Request) -> AsyncIterator[AsyncSession]:
    factory = getattr(request.app.state, "session_factory", None)
    if factory is None:
        raise AppError(503, "SERVICE_UNAVAILABLE", "Service unavailable")
    async with factory() as session:
        yield session


def redis_client(request: Request) -> Redis:
    client = getattr(request.app.state, "redis", None)
    if client is None:
        raise AppError(503, "SERVICE_UNAVAILABLE", "Service unavailable")
    return client  # type: ignore[no-any-return]


def client_ip(request: Request) -> str | None:
    """Peer address. Behind the ingress, uvicorn's --proxy-headers with a trusted
    --forwarded-allow-ips list must be configured so this is the real client (DOC-20)."""
    return request.client.host if request.client else None


SettingsDep = Annotated[Settings, Depends(settings_dep)]
DbSession = Annotated[AsyncSession, Depends(db_session)]
RedisDep = Annotated[Redis, Depends(redis_client)]
