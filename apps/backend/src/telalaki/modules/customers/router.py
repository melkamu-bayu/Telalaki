"""Customer app profile and saved places under /v1/customer (API-030, 031, 033…036)."""

import uuid

from fastapi import APIRouter, Request, Response, status

from telalaki.core.deps import DbSession, SettingsDep, client_ip
from telalaki.core.errors import AppError
from telalaki.modules.customers import places, service
from telalaki.modules.customers.places import (
    SavedPlaceIn,
    SavedPlaceOut,
    SavedPlacePatch,
    SavedPlacesOut,
)
from telalaki.modules.customers.schemas import CustomerProfileIn, CustomerProfileOut
from telalaki.modules.identity.api import ActiveCustomer, CustomerPrincipal

router = APIRouter(prefix="/customer", tags=["customer"])


@router.post("/profile", status_code=status.HTTP_201_CREATED)
async def create_profile(
    body: CustomerProfileIn,
    principal: ActiveCustomer,
    session: DbSession,
    request: Request,
    settings: SettingsDep,
) -> CustomerProfileOut:
    return await service.create_profile(
        session, principal.user_id, body, client_ip(request), production=settings.is_production
    )


@router.get("/profile")
async def get_profile(principal: CustomerPrincipal, session: DbSession) -> CustomerProfileOut:
    profile = await service.get_profile(session, principal.user_id)
    if profile is None:
        raise AppError(404, "PROFILE_NOT_FOUND", "Profile not found")
    return profile


@router.get("/saved-places")
async def list_saved_places(
    principal: CustomerPrincipal, session: DbSession, response: Response
) -> SavedPlacesOut:
    """API-033: oldest first."""
    response.headers["Cache-Control"] = "no-store"
    return await places.list_places(session, principal.user_id)


@router.post("/saved-places", status_code=status.HTTP_201_CREATED)
async def create_saved_place(
    body: SavedPlaceIn, principal: ActiveCustomer, session: DbSession
) -> SavedPlaceOut:
    """API-034: at most 20 (409 ``SAVED_PLACES_LIMIT``)."""
    return await places.create_place(session, principal.user_id, body)


@router.patch("/saved-places/{place_id}")
async def update_saved_place(
    place_id: uuid.UUID, body: SavedPlacePatch, principal: ActiveCustomer, session: DbSession
) -> SavedPlaceOut:
    """API-035: only the fields sent change; lat and lng go together."""
    return await places.update_place(session, principal.user_id, place_id, body)


@router.delete("/saved-places/{place_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_saved_place(
    place_id: uuid.UUID, principal: ActiveCustomer, session: DbSession
) -> None:
    """API-036."""
    await places.delete_place(session, principal.user_id, place_id)
