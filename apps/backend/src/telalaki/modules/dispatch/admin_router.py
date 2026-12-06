"""Trips and live operations for staff under /v1/admin (API-212, API-250/251/254; DOC-13 §8).

The trip endpoints live in dispatch because the detail shows the offers and cancelling ends
the driver's assignment; payments and tickets come from their own modules.
"""

import datetime as dt
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from telalaki.core.deps import DbSession, client_ip
from telalaki.core.errors import AppError
from telalaki.modules.admin.api import AdminPrincipal, require
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.bookings.api import (
    ON_BEHALF_OF,
    AdminCancel,
    AdminTripOut,
    AdminTripsOut,
    TripFilters,
    TripSecretsDep,
    admin_cancel,
    admin_cancel_options,
    admin_trip,
    trip_page,
)
from telalaki.modules.dispatch import service
from telalaki.modules.dispatch.ops import OfferRow, drivers_with_offer, trip_offers
from telalaki.modules.drivers.api import online_drivers
from telalaki.modules.fleet.api import vehicle_card
from telalaki.modules.identity.api import user_search, users_by_id
from telalaki.modules.media.api import MediaStaticDep
from telalaki.modules.payments.api import PaymentRow, payments_of
from telalaki.modules.support.api import TicketRow, tickets_of
from telalaki.modules.tracking.api import last_fixes

router = APIRouter(prefix="/v1/admin", tags=["admin-trips"])
View = Annotated[AdminPrincipal, Depends(require("trips.view"))]
Cancel = Annotated[AdminPrincipal, Depends(require("trips.cancel"))]
Monitor = Annotated[AdminPrincipal, Depends(require("trips.monitor"))]
NO_STORE = {"Cache-Control": "no-store"}
TripStatus = Literal[
    "ACTIVE", "SEARCHING", "DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT",
    "ARRIVED_AT_DROPOFF", "DELIVERED", "COMPLETED", "CANCELLED", "NO_DRIVER_FOUND",
    "DELIVERY_FAILED", "RETURNING", "RETURNED",
]  # fmt: skip


class AdminTripDetailOut(AdminTripOut):
    offers: list[OfferRow]
    payments: list[PaymentRow]
    tickets: list[TicketRow]


class FeeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")
    amount: int = Field(ge=0, le=100_000_000)  # santim
    currency: Literal["ETB"] = "ETB"


class AdminCancelIn(BaseModel):
    """FR-ADM-TRP-03: on whose behalf, why, and the fee (0 up to ``max_fee``)."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    on_behalf_of: Literal["CUSTOMER", "DRIVER", "PLATFORM"]
    reason_code: str = Field(pattern=r"^[A-Z][A-Z_]{2,39}$")
    note: str = Field(min_length=5, max_length=500)
    fee: FeeIn


class CancellationOptionsOut(BaseModel):
    allowed: bool
    max_fee: FeeIn
    on_behalf_of: list[str]


class LiveDriverOut(BaseModel):
    driver_id: uuid.UUID
    full_name: str | None
    phone: str
    city_id: uuid.UUID
    state: Literal["IDLE", "OFFERED", "ON_TRIP"]
    current_trip_id: uuid.UUID | None
    plate: str | None
    lat: float | None
    lng: float | None
    heading_deg: int | None
    recorded_at: dt.datetime | None
    stale: bool  # no location for 2 minutes


class LiveDriversOut(BaseModel):
    items: list[LiveDriverOut]
    at: dt.datetime


def _cities(principal: AdminPrincipal, permission: str) -> frozenset[uuid.UUID] | None:
    return principal.permissions.get(permission)


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


@router.get("/trips")
async def list_trips(
    principal: View,
    session: DbSession,
    response: Response,
    status: TripStatus | None = None,
    city_id: uuid.UUID | None = None,
    service_type_id: uuid.UUID | None = None,
    vehicle_category_id: uuid.UUID | None = None,
    driver_id: uuid.UUID | None = None,
    customer_id: uuid.UUID | None = None,
    payment_method: Literal["CASH", "DIGITAL"] | None = None,
    payment_status: Annotated[str | None, Query(pattern=r"^[A-Z_]{3,20}$")] = None,
    reference: Annotated[str | None, Query(min_length=2, max_length=64)] = None,
    customer: Annotated[str | None, Query(min_length=2, max_length=100)] = None,
    requested_from: dt.datetime | None = None,
    requested_to: dt.datetime | None = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
    offset: Annotated[int, Query(ge=0, le=100_000)] = 0,
) -> AdminTripsOut:
    """API-250 (AS-13): newest first. ``reference`` is a trip reference or part of the
    customer's order reference; ``customer`` a phone number or part of a name."""
    response.headers.update(NO_STORE)
    filters = TripFilters(
        status=status, city_id=city_id, service_type_id=service_type_id,
        vehicle_category_id=vehicle_category_id, driver_id=driver_id, customer_id=customer_id,
        payment_method=payment_method, payment_status=payment_status, reference=reference,
        requested_from=requested_from, requested_to=requested_to,
    )  # fmt: skip
    return await trip_page(
        session,
        _cities(principal, "trips.view"),
        filters,
        customer_ids=user_search(customer) if customer else None,
        limit=limit,
        offset=offset,
    )


async def _detail(
    session: DbSession,
    secrets: TripSecretsDep,
    static: MediaStaticDep,
    trip_id: uuid.UUID,
    principal: AdminPrincipal,
) -> AdminTripDetailOut:
    core = await admin_trip(session, secrets, static, trip_id, _cities(principal, "trips.view"))
    if core is None:
        raise _not_found()
    return AdminTripDetailOut(
        **dict(core),
        offers=await trip_offers(session, trip_id),
        payments=await payments_of(session, trip_id=trip_id),
        tickets=await tickets_of(session, trip_id=trip_id),
    )


@router.get("/trips/{trip_id}")
async def trip_detail(
    trip_id: uuid.UUID,
    principal: View,
    session: DbSession,
    secrets: TripSecretsDep,
    static: MediaStaticDep,
    response: Response,
) -> AdminTripDetailOut:
    """API-251 (AS-14): timeline, offers, cargo and photos, proofs, money and postings,
    payments, tickets. Photo links are valid for 5 minutes."""
    response.headers.update(NO_STORE)
    return await _detail(session, secrets, static, trip_id, principal)


@router.get("/trips/{trip_id}/cancellation")
async def cancellation_options(
    trip_id: uuid.UUID, principal: Cancel, session: DbSession, response: Response
) -> CancellationOptionsOut:
    """What API-254 allows now: the fee may be 0 up to ``max_fee`` (C3, DOC-16 §7)."""
    response.headers.update(NO_STORE)
    options = await admin_cancel_options(
        session, trip_id, _cities(principal, "trips.cancel"), dt.datetime.now(dt.UTC)
    )
    if options is None:
        raise _not_found()
    allowed, ceiling = options
    return CancellationOptionsOut(
        allowed=allowed, max_fee=FeeIn(amount=ceiling), on_behalf_of=list(ON_BEHALF_OF)
    )


@router.post("/trips/{trip_id}/cancel")
async def cancel_trip(
    trip_id: uuid.UUID,
    body: AdminCancelIn,
    principal: Cancel,
    session: DbSession,
    secrets: TripSecretsDep,
    static: MediaStaticDep,
    request: Request,
) -> AdminTripDetailOut:
    """API-254 (FR-ADM-TRP-03): cancel on behalf of a party, until pickup. The customer and
    the driver are notified; the change is audited."""
    now = dt.datetime.now(dt.UTC)
    trip, driver_id, fee = await admin_cancel(
        session,
        admin_id=principal.admin_id,
        trip_id=trip_id,
        cities=_cities(principal, "trips.cancel"),
        body=AdminCancel(body.on_behalf_of, body.reason_code, body.note, body.fee.amount),
        release_driver=service.end_assignment,
        now=now,
    )
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN",
            actor_id=principal.admin_id,
            action="trip.cancel",
            entity_type="trip",
            entity_id=str(trip.id),
            after_state={
                "status": "CANCELLED",
                "on_behalf_of": body.on_behalf_of,
                "reason_code": body.reason_code,
                "fee_santim": fee.amount,
                "driver_id": str(driver_id) if driver_id else None,
            },
            reason=body.note,
            ip_address=client_ip(request),
        ),
    )
    await session.commit()
    return await _detail(session, secrets, static, trip_id, principal)


@router.get("/live/drivers")
async def live_drivers(
    principal: Monitor, session: DbSession, response: Response
) -> LiveDriversOut:
    """API-212 (AS-05): online drivers with their latest position, idle / offered / on a
    trip. Poll every few seconds; the admin WebSocket topic is not implemented yet."""
    response.headers.update(NO_STORE)
    now = dt.datetime.now(dt.UTC)
    drivers = await online_drivers(session, _cities(principal, "trips.monitor"))
    ids = [d.driver_id for d in drivers]
    users = await users_by_id(session, ids)
    fixes = await last_fixes(session, ids)
    offered = await drivers_with_offer(session, ids, now)
    items = []
    for d in drivers:
        fix = fixes.get(d.driver_id)
        card = await vehicle_card(session, d.vehicle_id) if d.vehicle_id else None
        user = users[d.driver_id]
        state: Literal["IDLE", "OFFERED", "ON_TRIP"] = (
            "ON_TRIP" if d.current_trip_id else "OFFERED" if d.driver_id in offered else "IDLE"
        )
        items.append(
            LiveDriverOut(
                driver_id=d.driver_id, full_name=user.full_name, phone=user.phone_e164,
                city_id=d.city_id, state=state, current_trip_id=d.current_trip_id,
                plate=card.plate if card else None,
                lat=fix.lat if fix else None, lng=fix.lng if fix else None,
                heading_deg=fix.heading_deg if fix else None,
                recorded_at=fix.recorded_at if fix else None,
                stale=fix is None or now - fix.recorded_at > dt.timedelta(minutes=2),
            )
        )  # fmt: skip
    return LiveDriversOut(items=items, at=now)
