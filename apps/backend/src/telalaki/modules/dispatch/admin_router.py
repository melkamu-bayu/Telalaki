"""Trips and live operations for staff under /v1/admin (API-212, API-250/251/254; DOC-13 §8).

The trip endpoints live in dispatch because the detail shows the offers and cancelling ends
the driver's assignment; payments and tickets come from their own modules.
"""

import datetime as dt
import uuid
from collections.abc import Awaitable, Callable
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from telalaki.core import idempotency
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
    admin_pod_override,
    admin_trip,
    trip_page,
)
from telalaki.modules.dispatch import service
from telalaki.modules.dispatch.manual import manual_assign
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
Dispatch = Annotated[AdminPrincipal, Depends(require("trips.dispatch"))]
PodOverride = Annotated[AdminPrincipal, Depends(require("trips.pod_override"))]
FitOverride = Literal[
    "WEIGHT_EXCEEDED", "ITEM_TOO_HEAVY", "ITEM_TOO_LARGE", "VOLUME_EXCEEDED", "TOO_MANY_PIECES",
    "HANDLING_NOT_SUPPORTED",
]  # fmt: skip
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


IdempotencyKey = Annotated[str | None, Header(alias="Idempotency-Key")]
Work = Callable[[], Awaitable[None]]


async def _idempotent(
    session: DbSession,
    secrets: TripSecretsDep,
    static: MediaStaticDep,
    principal: AdminPrincipal,
    trip_id: uuid.UUID,
    endpoint: str,
    key_header: str | None,
    body: BaseModel,
    work: Work,
) -> JSONResponse:
    """(I) endpoints: a retried request with the same key returns the first answer and changes
    nothing; the same key with another body is refused (DOC-10 §5)."""
    key = idempotency.parse_key(key_header)
    endpoint = endpoint.replace("{id}", str(trip_id))
    replay = await idempotency.claim(
        session, user_id=principal.admin_id, endpoint=endpoint, key=key,
        body_hash=idempotency.request_hash(body.model_dump(mode="json")),
    )  # fmt: skip
    if replay is not None:
        await session.rollback()
        return JSONResponse(replay.body, status_code=replay.status, headers=NO_STORE)
    await work()
    out = (await _detail(session, secrets, static, trip_id, principal)).model_dump(mode="json")
    await idempotency.store(
        session, user_id=principal.admin_id, endpoint=endpoint, key=key, status=200, body=out
    )
    await session.commit()
    return JSONResponse(out, headers=NO_STORE)


def _audit(
    principal: AdminPrincipal,
    action: str,
    trip_id: uuid.UUID,
    request: Request,
    after: dict[str, Any],
    reason: str,
) -> AuditEntry:
    return AuditEntry(
        actor_type="ADMIN", actor_id=principal.admin_id, action=action, entity_type="trip",
        entity_id=str(trip_id), after_state=after, reason=reason, ip_address=client_ip(request),
    )  # fmt: skip


@router.post("/trips/{trip_id}/cancel", response_model=AdminTripDetailOut)
async def cancel_trip(
    trip_id: uuid.UUID,
    body: AdminCancelIn,
    principal: Cancel,
    session: DbSession,
    secrets: TripSecretsDep,
    static: MediaStaticDep,
    request: Request,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    """API-254 (FR-ADM-TRP-03): cancel on behalf of a party, until pickup. The customer and
    the driver are notified; the change is audited. Needs an Idempotency-Key."""

    async def work() -> None:
        trip, driver_id, fee = await admin_cancel(
            session,
            admin_id=principal.admin_id,
            trip_id=trip_id,
            cities=_cities(principal, "trips.cancel"),
            body=AdminCancel(body.on_behalf_of, body.reason_code, body.note, body.fee.amount),
            release_driver=service.end_assignment,
            now=dt.datetime.now(dt.UTC),
        )
        after = {
            "status": "CANCELLED", "on_behalf_of": body.on_behalf_of,
            "reason_code": body.reason_code, "fee_santim": fee.amount,
            "driver_id": str(driver_id) if driver_id else None,
        }  # fmt: skip
        await record(session, _audit(principal, "trip.cancel", trip.id, request, after, body.note))

    return await _idempotent(
        session, secrets, static, principal, trip_id, "POST /v1/admin/trips/{id}/cancel",
        idempotency_key, body, work,
    )  # fmt: skip


class AssignIn(BaseModel):
    """FR-ADM-TRP-02: the driver, why, and any fit rules F2-F7 knowingly overridden."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    driver_id: uuid.UUID
    reason: str = Field(min_length=10, max_length=500)
    override_fit: list[FitOverride] = Field(default_factory=list, max_length=6)


class PodOverrideIn(BaseModel):
    """FR-ADM-TRP-04: who received the goods and how support verified it."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    receiver_name: str = Field(min_length=2, max_length=120)
    reason: str = Field(min_length=20, max_length=1000)


@router.post("/trips/{trip_id}/assign", response_model=AdminTripDetailOut)
async def assign_trip(
    trip_id: uuid.UUID,
    body: AssignIn,
    principal: Dispatch,
    session: DbSession,
    secrets: TripSecretsDep,
    static: MediaStaticDep,
    request: Request,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    """API-253: assign a searching trip, or reassign one before loading. The new driver must
    drive the booked category; the goods are checked against their vehicle (F1 never
    overridable; F2-F7 only if named in ``override_fit``). The previous driver and the
    customer are notified; audited. Needs an Idempotency-Key."""

    async def work() -> None:
        result = await manual_assign(
            session, secrets, admin_id=principal.admin_id, trip_id=trip_id,
            cities=_cities(principal, "trips.dispatch"), driver_id=body.driver_id,
            overrides=frozenset(body.override_fit), note=body.reason,
            now=dt.datetime.now(dt.UTC),
        )  # fmt: skip
        after = {
            "driver_id": str(body.driver_id), "vehicle_id": str(result.vehicle_id),
            "previous_driver_id": str(result.previous_driver_id)
            if result.previous_driver_id else None,
            "fit_overridden": list(result.overridden),
        }  # fmt: skip
        action = "trip.reassign" if result.previous_driver_id else "trip.assign"
        await record(session, _audit(principal, action, trip_id, request, after, body.reason))

    return await _idempotent(
        session, secrets, static, principal, trip_id, "POST /v1/admin/trips/{id}/assign",
        idempotency_key, body, work,
    )  # fmt: skip


@router.post("/trips/{trip_id}/pod-override", response_model=AdminTripDetailOut)
async def pod_override(
    trip_id: uuid.UUID,
    body: PodOverrideIn,
    principal: PodOverride,
    session: DbSession,
    secrets: TripSecretsDep,
    static: MediaStaticDep,
    request: Request,
    idempotency_key: IdempotencyKey = None,
) -> JSONResponse:
    """API-255: mark a trip at the drop-off (or with a failed delivery) as delivered when the
    receiver has no code and support has verified the delivery. Recorded as an
    ``ADMIN_OVERRIDE`` proof; payment follows as usual. Audited; needs an Idempotency-Key."""

    async def work() -> None:
        now = dt.datetime.now(dt.UTC)
        trip, driver_id = await admin_pod_override(
            session, admin_id=principal.admin_id, trip_id=trip_id,
            cities=_cities(principal, "trips.pod_override"), receiver_name=body.receiver_name,
            reason=body.reason, now=now,
        )  # fmt: skip
        if driver_id is not None:
            await service.end_assignment(session, trip.id, driver_id, now, reason="COMPLETED")
        after = {"status": "DELIVERED", "receiver_name": body.receiver_name}
        await record(
            session, _audit(principal, "trip.pod_override", trip.id, request, after, body.reason)
        )

    return await _idempotent(
        session, secrets, static, principal, trip_id, "POST /v1/admin/trips/{id}/pod-override",
        idempotency_key, body, work,
    )  # fmt: skip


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
