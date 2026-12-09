"""Fleet endpoints. API-015 lives under /v1/catalog with the other reference data."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from telalaki.core.deps import DbSession
from telalaki.modules.fleet import service
from telalaki.modules.fleet.schemas import VehicleCategoriesOut
from telalaki.modules.identity.api import PrincipalDep

router = APIRouter(tags=["catalog"])


@router.get("/catalog/vehicle-categories")
async def vehicle_categories(
    _principal: PrincipalDep,
    session: DbSession,
    response: Response,
    city_id: Annotated[uuid.UUID, Query()],
) -> VehicleCategoriesOut:
    """API-015 (FR-CUS-07, FR-DRV-03)."""
    response.headers["Cache-Control"] = "private, max-age=300"
    return await service.vehicle_categories(session, city_id)
