"""Driver app profile endpoints under /v1/driver (API-060, API-061)."""

from fastapi import APIRouter, Request, status

from telalaki.core.deps import DbSession, SettingsDep, client_ip
from telalaki.core.errors import AppError
from telalaki.modules.drivers import service
from telalaki.modules.drivers.schemas import DriverProfileIn, DriverProfileOut
from telalaki.modules.identity.api import ActiveDriver, DriverPrincipal

router = APIRouter(prefix="/driver", tags=["driver"])


@router.post("/profile", status_code=status.HTTP_201_CREATED)
async def create_profile(
    body: DriverProfileIn,
    principal: ActiveDriver,
    session: DbSession,
    request: Request,
    settings: SettingsDep,
) -> DriverProfileOut:
    return await service.create_profile(
        session, principal.user_id, body, client_ip(request), production=settings.is_production
    )


@router.get("/profile")
async def get_profile(principal: DriverPrincipal, session: DbSession) -> DriverProfileOut:
    profile = await service.get_profile(session, principal.user_id)
    if profile is None:
        raise AppError(404, "PROFILE_NOT_FOUND", "Profile not found")
    return profile
