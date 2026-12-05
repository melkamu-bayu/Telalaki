"""Admin endpoints for driver and vehicle review (API-230…238, API-240…244).

Vehicle endpoints live here because a vehicle's city scope is its driver's city; the vehicle
logic itself is in the fleet module.
"""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Request, status

from telalaki.core.deps import DbSession, client_ip
from telalaki.modules.admin.api import AdminPrincipal, require
from telalaki.modules.drivers import review
from telalaki.modules.drivers.review_schemas import (
    DriverDetailOut,
    DriverDocumentReviewIn,
    DriversOut,
    DriverStatusFilter,
    RejectApplicationIn,
    RequestChangesIn,
    SuspendIn,
)
from telalaki.modules.drivers.service import ETHIOPIA_TZ
from telalaki.modules.fleet import api as fleet
from telalaki.modules.media.api import MediaStaticDep

router = APIRouter(prefix="/v1/admin", tags=["admin-drivers"])

DriversView = Annotated[AdminPrincipal, Depends(require("drivers.view"))]
DriversVerify = Annotated[AdminPrincipal, Depends(require("drivers.verify"))]
DriversApprove = Annotated[AdminPrincipal, Depends(require("drivers.approve"))]
DriversSuspend = Annotated[AdminPrincipal, Depends(require("drivers.suspend"))]
VehiclesView = Annotated[AdminPrincipal, Depends(require("vehicles.view"))]
VehiclesVerify = Annotated[AdminPrincipal, Depends(require("vehicles.verify"))]
Limit = Annotated[int, Query(ge=1, le=100)]
Offset = Annotated[int, Query(ge=0, le=100_000)]


def _today() -> dt.date:
    return dt.datetime.now(ETHIOPIA_TZ).date()


# --------------------------------------------------------------------------- drivers
@router.get("/drivers")
async def list_drivers(
    principal: DriversView,
    session: DbSession,
    status_: Annotated[DriverStatusFilter | None, Query(alias="status")] = None,
    city_id: uuid.UUID | None = None,
    q: Annotated[str | None, Query(min_length=2, max_length=100)] = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> DriversOut:
    """API-230. ``status=PENDING_REVIEW`` is the application queue (oldest first, SLA)."""
    return await review.list_drivers(
        session, principal, status=status_, city_id=city_id, q=q, limit=limit, offset=offset
    )


@router.get("/drivers/{driver_id}")
async def driver_detail(
    driver_id: uuid.UUID,
    principal: DriversView,
    session: DbSession,
    static: MediaStaticDep,
    request: Request,
) -> DriverDetailOut:
    """API-231. File links are valid for 5 minutes; reload the detail for fresh ones."""
    return await review.driver_detail(
        session, principal, static, driver_id, _today(), client_ip(request)
    )


@router.post("/drivers/{driver_id}/documents/{document_id}/review")
async def review_driver_document(
    driver_id: uuid.UUID,
    document_id: uuid.UUID,
    body: DriverDocumentReviewIn,
    principal: DriversVerify,
    session: DbSession,
    request: Request,
) -> fleet.ReviewDocumentOut:
    """API-232."""
    return await review.review_document(
        session, principal, driver_id, document_id, body, _today(), client_ip(request)
    )


@router.post("/drivers/{driver_id}/approve", status_code=status.HTTP_204_NO_CONTENT)
async def approve_driver(
    driver_id: uuid.UUID, principal: DriversApprove, session: DbSession, request: Request
) -> None:
    """API-233."""
    await review.approve(session, principal, driver_id, _today(), client_ip(request))


@router.post("/drivers/{driver_id}/reject", status_code=status.HTTP_204_NO_CONTENT)
async def reject_driver(
    driver_id: uuid.UUID,
    body: RejectApplicationIn,
    principal: DriversApprove,
    session: DbSession,
    request: Request,
) -> None:
    """API-234."""
    await review.reject(session, principal, driver_id, body, client_ip(request))


@router.post("/drivers/{driver_id}/request-changes", status_code=status.HTTP_204_NO_CONTENT)
async def request_changes(
    driver_id: uuid.UUID,
    body: RequestChangesIn,
    principal: DriversVerify,
    session: DbSession,
    request: Request,
) -> None:
    """API-235."""
    await review.request_changes(session, principal, driver_id, body, _today(), client_ip(request))


@router.post("/drivers/{driver_id}/suspend", status_code=status.HTTP_204_NO_CONTENT)
async def suspend_driver(
    driver_id: uuid.UUID,
    body: SuspendIn,
    principal: DriversSuspend,
    session: DbSession,
    request: Request,
) -> None:
    """API-236."""
    await review.suspend(session, principal, driver_id, body, client_ip(request))


@router.post("/drivers/{driver_id}/reactivate", status_code=status.HTTP_204_NO_CONTENT)
async def reactivate_driver(
    driver_id: uuid.UUID,
    body: fleet.ReasonIn,
    principal: DriversSuspend,
    session: DbSession,
    request: Request,
) -> None:
    """API-237."""
    await review.reactivate(session, principal, driver_id, body, client_ip(request))


@router.post("/drivers/{driver_id}/deactivate", status_code=status.HTTP_204_NO_CONTENT)
async def deactivate_driver(
    driver_id: uuid.UUID,
    body: fleet.ReasonIn,
    principal: DriversSuspend,
    session: DbSession,
    request: Request,
) -> None:
    """API-238."""
    await review.deactivate(session, principal, driver_id, body, client_ip(request))


# -------------------------------------------------------------------------- vehicles
@router.get("/vehicles")
async def list_vehicles(
    principal: VehiclesView,
    session: DbSession,
    status_: Annotated[fleet.VehicleStatusFilter | None, Query(alias="status")] = None,
    category_code: Annotated[str | None, Query(max_length=40)] = None,
    plate: Annotated[str | None, Query(min_length=2, max_length=20)] = None,
    expiring_within_days: Annotated[int | None, Query(ge=0, le=365)] = None,
    driver_id: uuid.UUID | None = None,
    limit: Limit = 50,
    offset: Offset = 0,
) -> fleet.AdminVehiclesOut:
    """API-240 (expiry view: ``expiring_within_days``)."""
    return await fleet.admin_list_vehicles(
        session,
        driver_scope=review.driver_scope(principal, "vehicles.view"),
        status=status_,
        category_code=category_code,
        plate=plate,
        expiring_before=_today() + dt.timedelta(days=expiring_within_days)
        if expiring_within_days is not None
        else None,
        driver_id=driver_id,
        limit=limit,
        offset=offset,
    )


@router.get("/vehicles/{vehicle_id}")
async def vehicle_detail(
    vehicle_id: uuid.UUID, principal: VehiclesView, session: DbSession, static: MediaStaticDep
) -> fleet.AdminVehicleDetailOut:
    """API-241."""
    await review.scoped_vehicle(session, principal, "vehicles.view", vehicle_id)
    return await fleet.vehicle_detail(session, static, vehicle_id)


@router.post("/vehicles/{vehicle_id}/review")
async def review_vehicle(
    vehicle_id: uuid.UUID,
    body: fleet.VehicleReviewIn,
    principal: VehiclesVerify,
    session: DbSession,
    request: Request,
) -> fleet.AdminVehicleOut:
    """API-242: approve (also lifts a suspension) or reject."""
    await review.scoped_vehicle(session, principal, "vehicles.verify", vehicle_id, reviewing=True)
    return await fleet.review_vehicle(
        session,
        admin_id=principal.admin_id,
        vehicle_id=vehicle_id,
        body=body,
        today=_today(),
        ip=client_ip(request),
    )


@router.post("/vehicles/{vehicle_id}/documents/{document_id}/review")
async def review_vehicle_document(
    vehicle_id: uuid.UUID,
    document_id: uuid.UUID,
    body: fleet.DocumentReviewIn,
    principal: VehiclesVerify,
    session: DbSession,
    request: Request,
) -> fleet.ReviewDocumentOut:
    """API-243."""
    await review.scoped_vehicle(session, principal, "vehicles.verify", vehicle_id, reviewing=True)
    return await fleet.review_vehicle_document(
        session,
        admin_id=principal.admin_id,
        vehicle_id=vehicle_id,
        document_id=document_id,
        body=body,
        today=_today(),
        ip=client_ip(request),
    )


@router.post("/vehicles/{vehicle_id}/suspend")
async def suspend_vehicle(
    vehicle_id: uuid.UUID,
    body: fleet.ReasonIn,
    principal: VehiclesVerify,
    session: DbSession,
    request: Request,
) -> fleet.AdminVehicleOut:
    """API-244."""
    await review.scoped_vehicle(session, principal, "vehicles.verify", vehicle_id)
    return await fleet.suspend_vehicle(
        session,
        admin_id=principal.admin_id,
        vehicle_id=vehicle_id,
        body=body,
        ip=client_ip(request),
    )
