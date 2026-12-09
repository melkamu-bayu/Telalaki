"""What the dispatcher reads about a trip and the moves it makes on it (DOC-15 §6-7).

The dispatcher works on trips locked with ``SKIP LOCKED`` so several workers never handle
the same trip at once; assignment re-checks the status under the lock (first valid accept
wins, FR-DRV-08).
"""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import and_, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.bookings.codes import TripSecrets
from telalaki.modules.bookings.models import Trip, TripCargo, TripItem, TripStatusHistory, TripStop
from telalaki.modules.bookings.state import SYSTEM, Actor, transition
from telalaki.modules.catalog.api import service_type_names
from telalaki.modules.fleet.api import Handling, Item


@dataclass(frozen=True)
class TripForDispatch:
    id: uuid.UUID
    city_id: uuid.UUID
    vehicle_category_id: uuid.UUID
    service_code: str
    quote_id: uuid.UUID
    pickup_lat: float
    pickup_lng: float
    pickup_area: str
    dropoff_lat: float
    dropoff_lng: float
    dropoff_area: str
    items: tuple[Item, ...]
    helpers_count: int
    total_weight_g: int
    total_pieces: int
    payment_method: str
    quoted_total_santim: int
    customer_order_reference: str | None
    matching_round: int
    searching_since: dt.datetime


def _fit_item(i: TripItem, cargo_code: str) -> Item:
    flags = frozenset(
        flag
        for flag, on in (
            (Handling.FRAGILE, i.is_fragile),
            (Handling.KEEP_UPRIGHT, i.keep_upright),
            (Handling.KEEP_DRY, i.keep_dry),
            (Handling.TWO_PERSON_LIFT, i.two_person_lift),
        )
        if on
    )
    # Bookings store the resolved dimensions (entered or from the size preset).
    assert i.length_cm is not None
    assert i.width_cm is not None
    assert i.height_cm is not None
    return Item(
        cargo_code, i.quantity, i.weight_per_piece_g, i.length_cm, i.width_cm, i.height_cm, flags
    )


async def searching_trip_ids(session: AsyncSession, limit: int) -> list[uuid.UUID]:
    rows = await session.scalars(
        select(Trip.id).where(Trip.status == "SEARCHING").order_by(Trip.requested_at).limit(limit)
    )
    return list(rows)


async def lock_searching_trip(
    session: AsyncSession, trip_id: uuid.UUID, cargo_codes: dict[uuid.UUID, str]
) -> TripForDispatch | None:
    """The trip, locked for this transaction, if it is still SEARCHING and nobody else holds it."""
    trip = await session.scalar(
        select(Trip)
        .where(Trip.id == trip_id, Trip.status == "SEARCHING")
        .with_for_update(skip_locked=True)
    )
    if trip is None:
        return None
    return await _for_dispatch(session, trip, cargo_codes)


async def searching_trip(
    session: AsyncSession, trip_id: uuid.UUID, cargo_codes: dict[uuid.UUID, str]
) -> TripForDispatch | None:
    """The same, read without a lock (for showing an offer)."""
    trip = await session.scalar(select(Trip).where(Trip.id == trip_id, Trip.status == "SEARCHING"))
    if trip is None:
        return None
    return await _for_dispatch(session, trip, cargo_codes)


async def trip_city(session: AsyncSession, trip_id: uuid.UUID) -> uuid.UUID:
    city = await session.scalar(select(Trip.city_id).where(Trip.id == trip_id))
    if city is None:
        raise LookupError(f"trip {trip_id} not found")
    return city


async def _for_dispatch(
    session: AsyncSession, trip: Trip, cargo_codes: dict[uuid.UUID, str]
) -> TripForDispatch:
    stops = {
        kind: (text_, lat, lng)
        for kind, text_, lat, lng in (
            await session.execute(
                select(
                    TripStop.stop_type,
                    TripStop.address_text,
                    func.ST_Y(func.geometry(TripStop.location)),
                    func.ST_X(func.geometry(TripStop.location)),
                ).where(TripStop.trip_id == trip.id)
            )
        ).all()
    }
    items = await session.scalars(
        select(TripItem).where(TripItem.trip_id == trip.id).order_by(TripItem.line_no)
    )
    cargo = await session.get(TripCargo, trip.id)
    assert cargo is not None
    since = await session.scalar(
        select(func.max(TripStatusHistory.created_at)).where(
            and_(TripStatusHistory.trip_id == trip.id, TripStatusHistory.to_status == "SEARCHING")
        )
    )
    services = await service_type_names(session)
    pickup, dropoff = stops["PICKUP"], stops["DROPOFF"]
    return TripForDispatch(
        id=trip.id,
        city_id=trip.city_id,
        vehicle_category_id=trip.vehicle_category_id,
        service_code=services[trip.service_type_id].code,
        quote_id=trip.quote_id,
        pickup_lat=pickup[1],
        pickup_lng=pickup[2],
        pickup_area=pickup[0],
        dropoff_lat=dropoff[1],
        dropoff_lng=dropoff[2],
        dropoff_area=dropoff[0],
        items=tuple(_fit_item(i, cargo_codes[i.cargo_category_id]) for i in items),
        helpers_count=trip.helpers_count,
        total_weight_g=cargo.total_weight_g,
        total_pieces=cargo.total_pieces,
        payment_method=trip.payment_method,
        quoted_total_santim=trip.quoted_total_santim,
        customer_order_reference=trip.customer_order_reference,
        matching_round=trip.matching_round,
        searching_since=since or trip.requested_at,
    )


async def set_matching_round(session: AsyncSession, trip_id: uuid.UUID, round_: int) -> None:
    trip = await session.get(Trip, trip_id)
    if trip is not None and trip.matching_round != round_:
        trip.matching_round = round_


async def no_driver_found(session: AsyncSession, trip_id: uuid.UUID, now: dt.datetime) -> None:
    trip = await session.get(Trip, trip_id)
    assert trip is not None
    await transition(session, trip, "NO_DRIVER_FOUND", SYSTEM, now=now)
    trip.cancelled_by = "SYSTEM"


async def trip_status(session: AsyncSession, trip_id: uuid.UUID) -> str | None:
    return await session.scalar(select(Trip.status).where(Trip.id == trip_id))


async def assign_driver(
    session: AsyncSession,
    secrets: TripSecrets,
    trip_id: uuid.UUID,
    *,
    driver_id: uuid.UUID,
    vehicle_id: uuid.UUID,
    actor: Actor,
    now: dt.datetime,
    idempotency_key: str | None = None,
    pickup_eta_s: int | None = None,
) -> bool:
    """SEARCHING -> DRIVER_ASSIGNED under the trip lock; False if the trip moved on."""
    trip = await session.scalar(select(Trip).where(Trip.id == trip_id).with_for_update())
    if trip is None or trip.status != "SEARCHING":
        return False
    trip.driver_id = driver_id
    trip.vehicle_id = vehicle_id
    trip.pickup_eta_at = None if pickup_eta_s is None else now + dt.timedelta(seconds=pickup_eta_s)
    # A fresh tracking token for the receiver's SMS (FR-CUS-29): only its hash is stored on
    # the trip; the worker gets it sealed in the outbox event. Earlier links stop working.
    token, trip.tracking_token_hash = secrets.new_tracking_token()
    await transition(
        session,
        trip,
        "DRIVER_ASSIGNED",
        actor,
        now=now,
        idempotency_key=idempotency_key,
        event_payload={
            "driver_id": str(driver_id),
            "tracking_token_sealed": secrets.seal_tracking_token(trip.id, token),
        },
    )
    return True
