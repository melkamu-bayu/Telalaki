"""Customer app profile endpoints under /v1/customer (API-030, API-031)."""

from fastapi import APIRouter, Request, status

from telalaki.core.deps import DbSession, SettingsDep, client_ip
from telalaki.core.errors import AppError
from telalaki.modules.customers import service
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
