"""Trip state machine (DOC-15 §3, FR-SYS-04).

Every change of status goes through :func:`transition`: it checks the move is allowed,
stamps the matching timeline column, bumps the optimistic-lock version, records the status
history row (actor, reason, location, device time) and writes an outbox event in the same
transaction.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import func
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.outbox import OutboxEvent
from telalaki.modules.bookings import errors
from telalaki.modules.bookings.models import Trip, TripStatusHistory

ALLOWED: dict[str, frozenset[str]] = {
    "SEARCHING": frozenset({"DRIVER_ASSIGNED", "NO_DRIVER_FOUND", "CANCELLED"}),
    "DRIVER_ASSIGNED": frozenset({"ARRIVED_AT_PICKUP", "SEARCHING", "CANCELLED"}),
    "ARRIVED_AT_PICKUP": frozenset({"LOADING", "CANCELLED", "SEARCHING"}),
    "LOADING": frozenset({"IN_TRANSIT", "CANCELLED"}),
    "IN_TRANSIT": frozenset({"ARRIVED_AT_DROPOFF", "DELIVERY_FAILED"}),
    "ARRIVED_AT_DROPOFF": frozenset({"DELIVERED", "DELIVERY_FAILED"}),
    "DELIVERY_FAILED": frozenset({"ARRIVED_AT_DROPOFF", "RETURNING", "DELIVERED"}),
    "RETURNING": frozenset({"RETURNED"}),
    "DELIVERED": frozenset({"COMPLETED"}),
    "RETURNED": frozenset({"COMPLETED"}),
}

_STAMP = {
    "DRIVER_ASSIGNED": "assigned_at",
    "ARRIVED_AT_PICKUP": "arrived_pickup_at",
    "LOADING": "loading_started_at",
    "IN_TRANSIT": "picked_up_at",
    "ARRIVED_AT_DROPOFF": "arrived_dropoff_at",
    "DELIVERED": "delivered_at",
    "COMPLETED": "completed_at",
    "CANCELLED": "cancelled_at",
}


@dataclass(frozen=True)
class Actor:
    type: str  # CUSTOMER | DRIVER | ADMIN | SYSTEM
    id: uuid.UUID | None = None


SYSTEM = Actor("SYSTEM")


def can_move(from_status: str, to_status: str) -> bool:
    return to_status in ALLOWED.get(from_status, frozenset())


async def transition(
    session: AsyncSession,
    trip: Trip,
    to_status: str,
    actor: Actor,
    *,
    now: dt.datetime,
    reason_code: str | None = None,
    note: str | None = None,
    location: tuple[float, float] | None = None,  # (lat, lng)
    client_time: dt.datetime | None = None,
    idempotency_key: str | None = None,
    event_payload: dict[str, Any] | None = None,
) -> None:
    """Move ``trip`` (locked by the caller) to ``to_status``."""
    before = trip.status
    if not can_move(before, to_status):
        raise errors.invalid_transition()
    trip.status = to_status
    trip.version += 1
    stamp = _STAMP.get(to_status)
    if stamp is not None:
        setattr(trip, stamp, now)
    point = None
    if location is not None:
        lat, lng = location
        point = func.ST_GeogFromText(f"SRID=4326;POINT({lng!r} {lat!r})")
    session.add(
        TripStatusHistory(
            trip_id=trip.id,
            from_status=before,
            to_status=to_status,
            actor_type=actor.type,
            actor_id=actor.id,
            reason_code=reason_code,
            note=note,
            location=point,
            client_time=client_time,
            idempotency_key=idempotency_key,
            created_at=now,
        )
    )
    session.add(
        OutboxEvent(
            aggregate_type="trip",
            aggregate_id=trip.id,
            event_type=f"trip.{to_status.lower()}",
            payload={
                "from_status": before,
                "to_status": to_status,
                "actor_type": actor.type,
                **(event_payload or {}),
            },
        )
    )
