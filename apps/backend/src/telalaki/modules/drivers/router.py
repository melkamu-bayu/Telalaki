"""Driver app endpoints under /v1/driver: profile and onboarding (API-060…071)."""

import datetime as dt
import uuid

from fastapi import APIRouter, Request, status

from telalaki.core.deps import DbSession, SettingsDep, client_ip
from telalaki.core.errors import AppError
from telalaki.modules.drivers import onboarding, service
from telalaki.modules.drivers.onboarding_schemas import (
    DriverDocumentIn,
    DriverDocumentOut,
    DriverDocumentsOut,
    DriverProfilePatch,
    OnboardingOut,
)
from telalaki.modules.drivers.schemas import DriverProfileIn, DriverProfileOut
from telalaki.modules.drivers.service import ETHIOPIA_TZ
from telalaki.modules.fleet import api as fleet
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


# ------------------------------------------------------------ onboarding (M3.3, DS-05…12)
def _today() -> dt.date:
    return dt.datetime.now(ETHIOPIA_TZ).date()


@router.patch("/profile")
async def update_profile(
    body: DriverProfilePatch, principal: ActiveDriver, session: DbSession
) -> DriverProfileOut:
    """API-062: selfie (DS-06), gender and emergency contact."""
    await onboarding.update_profile(session, principal.user_id, body)
    profile = await service.get_profile(session, principal.user_id)
    assert profile is not None
    return profile


@router.get("/onboarding")
async def get_onboarding(principal: ActiveDriver, session: DbSession) -> OnboardingOut:
    """API-063: checklist with per-item status and rejection reasons (DS-05, DS-12)."""
    return await onboarding.onboarding(session, principal.user_id, _today())


@router.get("/documents")
async def list_documents(principal: ActiveDriver, session: DbSession) -> DriverDocumentsOut:
    """API-064."""
    return await onboarding.list_documents(session, principal.user_id)


@router.post("/documents", status_code=status.HTTP_201_CREATED)
async def add_document(
    body: DriverDocumentIn, principal: ActiveDriver, session: DbSession
) -> DriverDocumentOut:
    """API-065: add or replace an identity or licence document (DS-07, FR-DRV-21)."""
    return await onboarding.add_document(session, principal.user_id, body, _today())


@router.get("/vehicles")
async def list_vehicles(principal: ActiveDriver, session: DbSession) -> fleet.VehiclesOut:
    """API-066."""
    await onboarding.driver_context(session, principal.user_id)  # profile required
    return fleet.VehiclesOut(items=await fleet.list_vehicles(session, principal.user_id))


@router.post("/vehicles", status_code=status.HTTP_201_CREATED)
async def register_vehicle(
    body: fleet.VehicleIn, principal: ActiveDriver, session: DbSession
) -> fleet.VehicleOut:
    """API-067: vehicle with measured cargo space (DS-08)."""
    ctx = await onboarding.driver_context(session, principal.user_id)
    return await fleet.register_vehicle(session, ctx, body)


@router.patch("/vehicles/{vehicle_id}")
async def update_vehicle(
    vehicle_id: uuid.UUID, body: fleet.VehiclePatch, principal: ActiveDriver, session: DbSession
) -> fleet.VehicleOut:
    """API-068: edit a vehicle that is not approved yet."""
    ctx = await onboarding.driver_context(session, principal.user_id)
    return await fleet.update_vehicle(session, ctx, vehicle_id, body)


@router.post("/vehicles/{vehicle_id}/documents", status_code=status.HTTP_201_CREATED)
async def add_vehicle_document(
    vehicle_id: uuid.UUID,
    body: fleet.VehicleDocumentIn,
    principal: ActiveDriver,
    session: DbSession,
) -> fleet.VehicleOut:
    """API-069 (DS-09)."""
    ctx = await onboarding.driver_context(session, principal.user_id)
    return await fleet.add_vehicle_document(session, ctx, vehicle_id, body, _today())


@router.put("/vehicles/{vehicle_id}/photos/{angle}")
async def put_vehicle_photo(
    vehicle_id: uuid.UUID,
    angle: fleet.PhotoAngle,
    body: fleet.VehiclePhotoIn,
    principal: ActiveDriver,
    session: DbSession,
) -> fleet.VehicleOut:
    """API-070 (DS-09)."""
    ctx = await onboarding.driver_context(session, principal.user_id)
    return await fleet.put_vehicle_photo(session, ctx, vehicle_id, angle, body)


@router.post("/application/submit")
async def submit_application(
    principal: ActiveDriver, session: DbSession, request: Request
) -> OnboardingOut:
    """API-071: REGISTERED or CHANGES_REQUESTED → PENDING_REVIEW (DS-11)."""
    return await onboarding.submit(session, principal.user_id, _today(), client_ip(request))
