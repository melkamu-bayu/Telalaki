"""Catalog endpoints under /v1/catalog."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from telalaki.core.deps import DbSession, SettingsDep
from telalaki.modules.catalog import service
from telalaki.modules.catalog.schemas import (
    AppConfigOut,
    CargoCategoriesOut,
    ServiceAreaCheckOut,
    ServiceTypesOut,
)
from telalaki.modules.identity.api import PrincipalDep

router = APIRouter(prefix="/catalog", tags=["catalog"])

# Reference data for signed-in apps: the same for everyone, cached briefly by the client only.
PRIVATE_CACHE = "private, max-age=300"


@router.get("/app-config")
async def app_config(session: DbSession, settings: SettingsDep, response: Response) -> AppConfigOut:
    """API-014: read by the apps at start (CS-01, DS-01). Public, no personal data."""
    response.headers["Cache-Control"] = "public, max-age=300"
    return await service.app_config(session, production=settings.is_production)


@router.get("/cargo-categories")
async def cargo_categories(
    _principal: PrincipalDep, session: DbSession, response: Response
) -> CargoCategoriesOut:
    """API-016 (FR-CUS-05/06)."""
    response.headers["Cache-Control"] = PRIVATE_CACHE
    return await service.cargo_categories(session)


@router.get("/service-types")
async def service_types(
    _principal: PrincipalDep,
    session: DbSession,
    response: Response,
    city_id: Annotated[uuid.UUID, Query()],
) -> ServiceTypesOut:
    """API-029 (FR-CUS-31/32)."""
    response.headers["Cache-Control"] = PRIVATE_CACHE
    return await service.service_types(session, city_id)


@router.get("/service-areas/check")
async def service_area_check(
    _principal: PrincipalDep,
    session: DbSession,
    response: Response,
    lat: Annotated[float, Query(ge=-90, le=90)],
    lng: Annotated[float, Query(ge=-180, le=180)],
) -> ServiceAreaCheckOut:
    """API-017 (FR-CUS-04). The location is not stored or logged."""
    response.headers["Cache-Control"] = "no-store"
    return await service.service_area_at(session, lat, lng)
