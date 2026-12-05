"""REST API process (`uvicorn telalaki.entrypoints.api:create_app --factory`)."""

from fastapi import FastAPI

from telalaki.core.app_factory import build_app


def create_app() -> FastAPI:
    app = build_app("Telalaki API")
    # Module routers are mounted under /v1 (customer/driver) and /admin/v1 from Milestone 2.
    return app
