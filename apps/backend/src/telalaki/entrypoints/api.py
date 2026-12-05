"""REST API process (`uvicorn telalaki.entrypoints.api:create_app --factory`)."""

from fastapi import APIRouter, FastAPI

from telalaki.core.app_factory import build_app
from telalaki.core.config import Settings, get_settings
from telalaki.entrypoints import schema
from telalaki.entrypoints.profiles import ModuleProfileDirectory
from telalaki.modules.customers import api as customers
from telalaki.modules.drivers import api as drivers
from telalaki.modules.identity import api as identity


def mount_v1(app: FastAPI) -> None:
    """Customer/driver API under /v1 (DOC-10 §2). Admin API (/admin/v1) follows in M2.3."""
    v1 = APIRouter(prefix="/v1")
    v1.include_router(identity.router)
    v1.include_router(customers.router)
    v1.include_router(drivers.router)
    app.include_router(v1)
    app.state.profile_directory = ModuleProfileDirectory()
    # Every model must be registered so foreign keys across modules resolve.
    assert schema.MODEL_MODULES


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    app = build_app("Telalaki API", settings=settings)
    # Fails at startup, not on the first request, if secrets or the SMS provider are missing.
    app.state.identity_static = identity.build_identity_static(settings)
    mount_v1(app)
    return app
