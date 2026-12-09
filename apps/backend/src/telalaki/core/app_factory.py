"""Shared FastAPI application setup for the api and realtime processes."""

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable, Mapping
from contextlib import asynccontextmanager
from typing import Any

import structlog
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from telalaki import __version__
from telalaki.core import db, metrics
from telalaki.core import redis as redis_core
from telalaki.core.config import Settings, get_settings
from telalaki.core.errors import register_error_handlers
from telalaki.core.health import Check
from telalaki.core.health import router as health_router
from telalaki.core.logging import configure_logging
from telalaki.core.request_id import request_id_middleware

log = structlog.get_logger(__name__)


def build_app(
    title: str,
    settings: Settings | None = None,
    readiness_checks: Mapping[str, Check] | None = None,
    gauges: Callable[[Any], Callable[[], Awaitable[Mapping[str, float]]]] | None = None,
) -> FastAPI:
    """Create an app. Tests pass ``readiness_checks`` to avoid real connections."""
    settings = settings or get_settings()
    configure_logging(settings)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = None
        redis_client = None
        if readiness_checks is None:
            engine = db.create_engine(settings.database_url.get_secret_value())
            app.state.db_engine = engine
            app.state.session_factory = db.create_session_factory(engine)
            checks: dict[str, Check] = {"database": lambda: db.ping(engine)}
            if settings.redis_url is not None:
                redis_client = redis_core.create_redis(settings.redis_url.get_secret_value())
                app.state.redis = redis_client
                checks["redis"] = lambda: redis_core.ping(redis_client)
            app.state.readiness_checks = checks
        metrics_server = None
        refresher: asyncio.Task[None] | None = None
        if settings.metrics_port is not None:
            metrics_server = metrics.serve(settings.metrics_port)
            if gauges is not None and readiness_checks is None:
                collect = gauges(app.state.session_factory)
                refresher = asyncio.create_task(metrics.refresh_forever(collect))
        log.info("startup", process=settings.telalaki_process, env=settings.telalaki_env)
        try:
            yield
        finally:
            if refresher is not None:
                refresher.cancel()
            if metrics_server is not None:
                metrics_server.shutdown()
            if redis_client is not None:
                await redis_client.aclose()
            if engine is not None:
                await engine.dispose()
            log.info("shutdown")

    app = FastAPI(
        title=title,
        version=__version__,
        lifespan=lifespan,
        # API docs are not published in production (DOC-18 §5).
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.state.readiness_checks = dict(readiness_checks or {})
    app.state.readiness_timeout_s = settings.readiness_timeout_s
    app.middleware("http")(metrics.http_middleware(settings.telalaki_process.value))
    app.middleware("http")(request_id_middleware)
    if settings.cors_allowed_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=settings.cors_allowed_origins,
            allow_credentials=True,
            allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
            allow_headers=[
                "Authorization",
                "Content-Type",
                "Idempotency-Key",
                "If-Match",
                "Accept-Language",
                "X-Request-ID",
            ],
            expose_headers=["X-Request-ID", "ETag", "Location"],
        )
    register_error_handlers(app)
    app.include_router(health_router)
    return app
