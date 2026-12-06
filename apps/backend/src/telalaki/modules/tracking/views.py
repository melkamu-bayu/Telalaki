"""Reading tracking data: the customer's live map (API-045), the receiver's public page
(API-055) and the admin replay (API-252)."""

import datetime as dt
import uuid

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.security.tokens import hash_token
from telalaki.modules.admin.api import AdminPrincipal
from telalaki.modules.bookings.api import (
    TERMINAL_STATUSES,
    TripParties,
    became_terminal_at,
    trip_id_for_tracking_token,
    trip_parties,
)
from telalaki.modules.fleet.api import vehicle_category_names
from telalaki.modules.tracking.live import LivePosition, live_position
from telalaki.modules.tracking.models import TripLocationPoint
from telalaki.modules.tracking.schemas import (
    LiveLocationOut,
    PublicTrackOut,
    PublicVehicleOut,
    TrackPointOut,
    TripLocationOut,
    TripTrackOut,
)

LINK_VALID_AFTER_END = dt.timedelta(hours=1)  # FR-CUS-30
MAX_TRACK_POINTS = 5000


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


def _location(p: LivePosition | None) -> LiveLocationOut | None:
    if p is None:
        return None
    return LiveLocationOut(
        lat=p.lat, lng=p.lng, heading_deg=p.heading_deg, recorded_at=p.recorded_at, stale=p.stale
    )


async def customer_location(
    session: AsyncSession, customer_id: uuid.UUID, trip_id: uuid.UUID, now: dt.datetime
) -> TripLocationOut:
    trip = await trip_parties(session, trip_id)
    if trip is None or trip.customer_id != customer_id:
        raise _not_found()
    p = await live_position(session, trip, now)
    return TripLocationOut(
        trip_id=trip.id, status=trip.status, location=_location(p), eta_s=p.eta_s if p else None
    )


async def _link_trip(session: AsyncSession, token: str, now: dt.datetime) -> TripParties:
    """The trip behind a receiver's link while it is valid; unknown and expired links look
    the same (404)."""
    if not 20 <= len(token) <= 100:
        raise _not_found()
    trip_id = await trip_id_for_tracking_token(session, hash_token(token))
    trip = await trip_parties(session, trip_id) if trip_id else None
    if trip is None:
        raise _not_found()
    if trip.status in TERMINAL_STATUSES:
        ended = await became_terminal_at(session, trip.id)
        if ended is None or now - ended > LINK_VALID_AFTER_END:
            raise _not_found()
    return trip


async def public_track(session: AsyncSession, token: str, now: dt.datetime) -> PublicTrackOut:
    trip = await _link_trip(session, token, now)
    p = await live_position(session, trip, now)
    vehicle = None
    if trip.plate and trip.vehicle_category_id:
        names = await vehicle_category_names(session)
        _, name_en, _ = names.get(trip.vehicle_category_id, ("", "", ""))
        vehicle = PublicVehicleOut(category=name_en, plate=trip.plate)
    return PublicTrackOut(
        reference=trip.reference,
        status=trip.status,
        vehicle=vehicle,
        location=_location(p),
        eta_s=p.eta_s if p else None,
    )


async def admin_track(
    session: AsyncSession, principal: AdminPrincipal, trip_id: uuid.UUID
) -> TripTrackOut:
    trip = await trip_parties(session, trip_id)
    if trip is None or not principal.allows("trips.view", trip.city_id):
        raise _not_found()
    count = (
        await session.scalar(select(func.count()).where(TripLocationPoint.trip_id == trip_id)) or 0
    )
    step = max(1, -(-count // MAX_TRACK_POINTS))  # ceil: thin long tracks evenly
    numbered = (
        select(
            func.ST_Y(func.geometry(TripLocationPoint.location)).label("lat"),
            func.ST_X(func.geometry(TripLocationPoint.location)).label("lng"),
            TripLocationPoint.recorded_at,
            TripLocationPoint.speed_mps,
            TripLocationPoint.accuracy_m,
            TripLocationPoint.is_mock,
            func.row_number().over(order_by=TripLocationPoint.recorded_at).label("n"),
        )
        .where(TripLocationPoint.trip_id == trip_id)
        .subquery()
    )
    rows = await session.execute(
        select(numbered).where((numbered.c.n - 1) % step == 0).order_by(numbered.c.recorded_at)
    )
    points = [
        TrackPointOut(
            lat=r.lat,
            lng=r.lng,
            recorded_at=r.recorded_at,
            speed_mps=float(r.speed_mps) if r.speed_mps is not None else None,
            accuracy_m=float(r.accuracy_m) if r.accuracy_m is not None else None,
            is_mock=r.is_mock,
        )
        for r in rows
    ]
    return TripTrackOut(trip_id=trip_id, points=points, sampled=step > 1)
