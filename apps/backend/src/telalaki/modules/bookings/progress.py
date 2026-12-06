"""Trip progress by the assigned driver (API-080, FR-DRV-10…14, DOC-15 §8, §10, §15).

Each event carries the device's ``event_id``: it is stored on the status history row (unique
per trip), so an event replayed from the offline queue is applied once (FR-DRV-16). Events
that are no longer valid get ``409 INVALID_STATE_TRANSITION``.

Arrivals must be within the stop's geofence (300 m); with a poor GPS fix (accuracy worse
than 100 m) the driver may still arrive by giving a reason, and the arrival is flagged.
Delivery needs the receiver's 4-digit code (5 attempts, then support: admin POD override),
1-5 delivery photos and the receiver's name; a signature is optional.

A customer no-show (FR-DRV-13) needs 15 min of waiting since arrival and 2 calls logged by
the app after arrival; the trip is cancelled with the C4 fee, shared with the driver.

Not here yet: return to pickup (decided by operations) and the admin POD override.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.integrations.routes import Point, great_circle_m
from telalaki.modules.bookings import errors
from telalaki.modules.bookings.cancellation import charge_fee
from telalaki.modules.bookings.codes import TripSecrets
from telalaki.modules.bookings.models import (
    Trip,
    TripCargoPhoto,
    TripProof,
    TripStatusHistory,
    TripStop,
)
from telalaki.modules.bookings.schemas import (
    CannotDeliverReason,
    DriverCancelReason,
    TripEventIn,
)
from telalaki.modules.bookings.state import Actor, transition
from telalaki.modules.catalog.api import setting_value
from telalaki.modules.media.api import attach_file
from telalaki.modules.pricing.api import NO_SHOW, cancellation_fee

POOR_GPS_M = 100  # [BASELINE] a fix worse than this may arrive with a reason
MAX_PHOTOS = 5
CANNOT_DELIVER_REASONS = frozenset(CannotDeliverReason.__args__)  # type: ignore[attr-defined]
DRIVER_CANCEL_REASONS = frozenset(DriverCancelReason.__args__)  # type: ignore[attr-defined]

# What the driver may send in each status (also shown to the app as ``allowed_events``).
DRIVER_EVENTS: dict[str, tuple[str, ...]] = {
    "DRIVER_ASSIGNED": ("ARRIVED_AT_PICKUP", "DRIVER_CANCEL"),
    "ARRIVED_AT_PICKUP": ("START_LOADING", "DRIVER_CANCEL", "CUSTOMER_NO_SHOW"),
    "LOADING": ("PICKED_UP",),
    "IN_TRANSIT": ("ARRIVED_AT_DROPOFF", "CANNOT_DELIVER"),
    "ARRIVED_AT_DROPOFF": ("DELIVERED", "CANNOT_DELIVER"),
    "DELIVERY_FAILED": ("ARRIVED_AT_DROPOFF",),  # retry agreed with operations
}
TARGET = {
    "ARRIVED_AT_PICKUP": "ARRIVED_AT_PICKUP",
    "START_LOADING": "LOADING",
    "PICKED_UP": "IN_TRANSIT",
    "ARRIVED_AT_DROPOFF": "ARRIVED_AT_DROPOFF",
    "DELIVERED": "DELIVERED",
    "CANNOT_DELIVER": "DELIVERY_FAILED",
    "DRIVER_CANCEL": "SEARCHING",
    "CUSTOMER_NO_SHOW": "CANCELLED",
}
CLOCK_SKEW = dt.timedelta(minutes=2)  # device clocks: a call just before arrival still counts


@dataclass(frozen=True)
class EventOutcome:
    trip_id: uuid.UUID
    status: str
    replayed: bool
    driver_released: bool  # the driver is no longer on this trip (delivered or cancelled)
    end_reason: str | None  # for the driver assignment: COMPLETED | DRIVER_CANCELLED


def geofence_violation(distance_m: int, limit_m: int) -> AppError:
    return AppError(
        422,
        "GEOFENCE_VIOLATION",
        "You are not at the stop yet",
        detail=f"You are {distance_m} m away; arrive within {limit_m} m.",
        extra={"distance_m": distance_m, "limit_m": limit_m},
    )


def code_invalid(attempts_left: int) -> AppError:
    return AppError(
        422,
        "DELIVERY_CODE_INVALID",
        "Wrong delivery code",
        detail=(
            "Ask the receiver for the code again."
            if attempts_left
            else "Too many wrong codes. Contact support to confirm the delivery."
        ),
        extra={"attempts_left": attempts_left},
    )


def no_show_too_early(seconds_left: int) -> AppError:
    return AppError(
        409,
        "NO_SHOW_TOO_EARLY",
        "Please keep waiting",
        detail=f"You can report a no-show in {max(1, round(seconds_left / 60))} min.",
        extra={"seconds_left": seconds_left},
    )


def calls_required(minimum: int) -> AppError:
    return AppError(
        422,
        "CALLS_REQUIRED",
        "Call the customer first",
        detail=f"Call the customer at least {minimum} times before reporting a no-show.",
        errors=[{"field": "payload.call_attempts", "code": "too_few", "message": "Call again."}],
    )


def photo_required(field: str) -> AppError:
    return AppError(
        422,
        "PHOTO_REQUIRED",
        "Photo required",
        errors=[{"field": field, "code": "required", "message": "Take at least one photo."}],
    )


async def _int_setting(session: AsyncSession, key: str) -> int:
    value = await setting_value(session, key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise LookupError(f"setting {key} must be an integer")
    return value


def _point(lat: float, lng: float) -> Any:
    return func.ST_GeogFromText(f"SRID=4326;POINT({lng!r} {lat!r})")


async def _stop(session: AsyncSession, trip_id: uuid.UUID, kind: str) -> Point:
    lat, lng = (
        await session.execute(
            select(
                func.ST_Y(func.geometry(TripStop.location)),
                func.ST_X(func.geometry(TripStop.location)),
            ).where(TripStop.trip_id == trip_id, TripStop.stop_type == kind)
        )
    ).one()
    return Point(lat, lng)


async def _check_geofence(
    session: AsyncSession, trip_id: uuid.UUID, kind: str, body: TripEventIn
) -> tuple[int, str | None]:
    """Distance to the stop and, for a flagged arrival, the reason code."""
    key = "trip.pickup_geofence_m" if kind == "PICKUP" else "trip.dropoff_geofence_m"
    limit = await _int_setting(session, key)
    here = Point(body.location.lat, body.location.lng)
    distance = round(great_circle_m(here, await _stop(session, trip_id, kind)))
    if distance <= limit:
        return distance, None
    poor_fix = body.location.accuracy_m is None or body.location.accuracy_m > POOR_GPS_M
    if poor_fix and body.payload.geofence_override_reason:
        return distance, "GEOFENCE_OVERRIDE"
    raise geofence_violation(distance, limit)


async def _photos(
    session: AsyncSession,
    trip_id: uuid.UUID,
    driver_id: uuid.UUID,
    body: TripEventIn,
    *,
    purpose: str,
    stage: str,
) -> None:
    ids = body.payload.photo_file_ids
    if not ids:
        raise photo_required("payload.photo_file_ids")
    if len(set(ids)) != len(ids):
        raise errors.validation("payload.photo_file_ids", "duplicate", "Each photo only once.")
    for i, file_id in enumerate(ids):
        await attach_file(
            session,
            file_id=file_id,
            owner_id=driver_id,
            purposes=frozenset({purpose}),
            field=f"payload.photo_file_ids[{i}]",
        )
        session.add(
            TripCargoPhoto(trip_id=trip_id, file_id=file_id, stage=stage, uploaded_by=driver_id)
        )


async def replayed_event(
    session: AsyncSession, trip_id: uuid.UUID, driver_id: uuid.UUID, event_id: uuid.UUID
) -> bool:
    found = await session.scalar(
        select(TripStatusHistory.id).where(
            TripStatusHistory.trip_id == trip_id,
            TripStatusHistory.idempotency_key == str(event_id),
            TripStatusHistory.actor_id == driver_id,
        )
    )
    return found is not None


async def apply_driver_event(
    session: AsyncSession,
    secrets: TripSecrets,
    driver_id: uuid.UUID,
    trip_id: uuid.UUID,
    body: TripEventIn,
    now: dt.datetime,
) -> EventOutcome:
    """Apply one event under the trip lock. The caller commits (and handles the driver's
    assignment when ``driver_released``)."""
    if await replayed_event(session, trip_id, driver_id, body.event_id):
        status = await session.scalar(select(Trip.status).where(Trip.id == trip_id))
        return EventOutcome(trip_id, status or "", True, False, None)
    trip = await session.scalar(
        select(Trip).where(Trip.id == trip_id, Trip.driver_id == driver_id).with_for_update()
    )
    if trip is None:
        raise errors.not_found()
    if body.type not in DRIVER_EVENTS.get(trip.status, ()):
        raise errors.invalid_transition()

    p = body.payload
    actor = Actor("DRIVER", driver_id)
    reason: str | None = None
    note = p.note
    released, end_reason = False, None
    extra: dict[str, Any] = {}

    if body.type in ("ARRIVED_AT_PICKUP", "ARRIVED_AT_DROPOFF"):
        kind = "PICKUP" if body.type == "ARRIVED_AT_PICKUP" else "DROPOFF"
        _, reason = await _check_geofence(session, trip.id, kind, body)
        if reason:
            note = p.geofence_override_reason
    elif body.type == "PICKED_UP":
        await _photos(session, trip.id, driver_id, body, purpose="PICKUP_PHOTO", stage="PICKUP")
        session.add(
            TripProof(
                trip_id=trip.id,
                proof_type="PICKUP",
                method="PHOTO_ONLY",
                location=_point(body.location.lat, body.location.lng),
                distance_to_stop_m=round(
                    great_circle_m(
                        Point(body.location.lat, body.location.lng),
                        await _stop(session, trip.id, "PICKUP"),
                    )
                ),
            )
        )
        if p.cargo_mismatch:
            reason = "CARGO_MISMATCH"  # operations may adjust the fare (DOC-16 E3)
    elif body.type == "DELIVERED":
        await _deliver(session, secrets, trip, driver_id, body)
        trip.payment_status = "PENDING"
        released, end_reason = True, "COMPLETED"
    elif body.type == "CANNOT_DELIVER":
        if p.reason_code not in CANNOT_DELIVER_REASONS:
            raise errors.validation(
                "payload.reason_code", "invalid", "Choose why the delivery is not possible."
            )
        await _photos(session, trip.id, driver_id, body, purpose="DELIVERY_PHOTO", stage="INCIDENT")
        reason = p.reason_code
    elif body.type == "DRIVER_CANCEL":
        if p.reason_code not in DRIVER_CANCEL_REASONS:
            raise errors.validation("payload.reason_code", "invalid", "Choose a reason.")
        reason = p.reason_code
        trip.driver_id = None
        trip.vehicle_id = None
        trip.matching_round = 0
        released, end_reason = True, "DRIVER_CANCELLED"
    elif body.type == "CUSTOMER_NO_SHOW":
        fee = await _no_show(session, trip, body, now)
        reason = "CUSTOMER_NO_SHOW"
        extra = {"fee_santim": fee}
        released, end_reason = True, "TRIP_CANCELLED"

    await transition(
        session,
        trip,
        TARGET[body.type],
        actor,
        now=now,
        reason_code=reason,
        note=note,
        location=(body.location.lat, body.location.lng),
        client_time=body.client_time,
        idempotency_key=str(body.event_id),
        event_payload={"event": body.type, "driver_id": str(driver_id), **extra},
    )
    return EventOutcome(trip.id, trip.status, False, released, end_reason)


async def _no_show(session: AsyncSession, trip: Trip, body: TripEventIn, now: dt.datetime) -> int:
    """FR-DRV-13 / X9: after the wait and the calls, cancel with the C4 fee (DOC-16 §7)."""
    arrived = trip.arrived_pickup_at or now
    wait = await _int_setting(session, "trip.no_show_wait_s")
    waited = (now - arrived).total_seconds()
    if waited < wait:
        raise no_show_too_early(int(wait - waited))
    minimum = await _int_setting(session, "trip.no_show_min_calls")
    calls = [
        c for c in body.payload.call_attempts if c >= arrived - CLOCK_SKEW and c <= now + CLOCK_SKEW
    ]
    if len(calls) < minimum:
        raise calls_required(minimum)
    fee = await cancellation_fee(
        session,
        city_id=trip.city_id,
        vehicle_category_id=trip.vehicle_category_id,
        quote_id=trip.quote_id,
        scenario=NO_SHOW,
        at=now,
    )
    await charge_fee(session, trip, fee, NO_SHOW)
    trip.cancelled_by = "SYSTEM"  # not counted as the driver's cancellation
    trip.cancel_reason_code = "CUSTOMER_NO_SHOW"
    trip.cancel_reason_note = body.payload.note
    return fee.amount


async def _deliver(
    session: AsyncSession,
    secrets: TripSecrets,
    trip: Trip,
    driver_id: uuid.UUID,
    body: TripEventIn,
) -> None:
    p = body.payload
    max_attempts = await _int_setting(session, "trip.delivery_code_max_attempts")
    if trip.delivery_code_attempts >= max_attempts:
        raise code_invalid(0)
    if p.delivery_code is None:
        raise errors.validation("payload.delivery_code", "required", "Enter the receiver's code.")
    if not secrets.verify_delivery_code(trip.id, p.delivery_code, trip.delivery_code_hash):
        trip.delivery_code_attempts += 1
        await session.commit()  # the failed attempt counts even though the event is refused
        raise code_invalid(max_attempts - trip.delivery_code_attempts)
    if p.receiver_name is None:
        raise errors.validation("payload.receiver_name", "required", "Who received the goods?")
    await _photos(session, trip.id, driver_id, body, purpose="DELIVERY_PHOTO", stage="DELIVERY")
    if p.signature_file_id is not None:
        await attach_file(
            session,
            file_id=p.signature_file_id,
            owner_id=driver_id,
            purposes=frozenset({"SIGNATURE"}),
            field="payload.signature_file_id",
        )
    here = Point(body.location.lat, body.location.lng)
    session.add(
        TripProof(
            trip_id=trip.id,
            proof_type="DELIVERY",
            method="DELIVERY_CODE",
            receiver_name=p.receiver_name,
            signature_file_id=p.signature_file_id,
            location=_point(here.lat, here.lng),
            distance_to_stop_m=round(
                great_circle_m(here, await _stop(session, trip.id, "DROPOFF"))
            ),
        )
    )
