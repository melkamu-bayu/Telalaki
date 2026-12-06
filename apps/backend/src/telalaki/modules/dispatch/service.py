"""Driver side of dispatch: availability (API-072), the current offer (API-074), accept and
decline (API-075/076, FR-DRV-08: first valid accept wins on the server)."""

import datetime as dt
import uuid
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core import idempotency
from telalaki.core.errors import AppError
from telalaki.integrations.routes import Point, great_circle_m
from telalaki.modules.bookings.api import (
    Actor,
    DriverTripOut,
    TripEventIn,
    TripSecrets,
    apply_driver_event,
    assign_driver,
    driver_trip_view,
    searching_trip,
    trip_city,
)
from telalaki.modules.catalog.api import cargo_category_names, city_timezone
from telalaki.modules.dispatch.models import DriverAssignment, TripOffer
from telalaki.modules.dispatch.schemas import (
    AvailabilityOut,
    DeclineIn,
    ItemSummaryOut,
    MoneyOut,
    OfferOut,
)
from telalaki.modules.drivers.api import (
    active_vehicle_of,
    claim_for_trip,
    current_trip_of,
    ineligibility,
    release_from_trip,
    set_online,
)
from telalaki.modules.fleet.api import dispatch_vehicles

ENDPOINT_ACCEPT = "POST /v1/driver/offers/{id}/accept"


def not_eligible(reasons: list[str]) -> AppError:
    return AppError(
        403,
        "DRIVER_NOT_ELIGIBLE",
        "You cannot go online yet",
        errors=[{"field": "online", "code": r, "message": r} for r in reasons],
    )


def offer_gone() -> AppError:
    return AppError(409, "OFFER_NO_LONGER_AVAILABLE", "This job is no longer available")


def not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


async def set_availability(
    session: AsyncSession, driver_id: uuid.UUID, online: bool, now: dt.datetime
) -> AvailabilityOut:
    if online:
        reasons = await ineligibility(session, driver_id, now.date())
        if reasons:
            raise not_eligible(reasons)
    elif await ineligibility(session, driver_id, now.date()) == ["PROFILE_REQUIRED"]:
        raise not_eligible(["PROFILE_REQUIRED"])
    await set_online(session, driver_id, online)
    await session.commit()
    return AvailabilityOut(online=online)


async def _offer_view(session: AsyncSession, offer: TripOffer) -> OfferOut:
    codes = {i: n.code for i, n in (await cargo_category_names(session)).items()}
    trip = await searching_trip(session, offer.trip_id, codes)
    if trip is None:
        raise offer_gone()
    largest = max(trip.items, key=lambda i: i.volume_cm3)
    return OfferOut(
        id=offer.id,
        trip_id=offer.trip_id,
        expires_at=offer.expires_at,
        pickup_area=trip.pickup_area,
        dropoff_area=trip.dropoff_area,
        pickup_distance_m=offer.pickup_distance_m,
        pickup_eta_s=offer.pickup_eta_s,
        trip_distance_m=round(
            great_circle_m(
                Point(trip.pickup_lat, trip.pickup_lng), Point(trip.dropoff_lat, trip.dropoff_lng)
            )
        ),
        service_type=trip.service_code,
        items=ItemSummaryOut(
            pieces=trip.total_pieces,
            total_weight_g=trip.total_weight_g,
            largest_item_cm=[largest.length_cm, largest.width_cm, largest.height_cm],
            heaviest_piece_g=max(i.weight_g for i in trip.items),
            handling=sorted({h.value for i in trip.items for h in i.handling}),
        ),
        helpers_count=trip.helpers_count,
        customer_order_reference=trip.customer_order_reference,
        payment_method=trip.payment_method,
        fare=MoneyOut(amount=trip.quoted_total_santim),
        driver_earning=MoneyOut(amount=offer.driver_earning_santim),
        is_category_upgrade=offer.is_category_upgrade,
    )


async def current_offer(
    session: AsyncSession, driver_id: uuid.UUID, now: dt.datetime
) -> OfferOut | None:
    """The pending offer, for the app to recover it after a reconnect (API-074)."""
    offer = await session.scalar(
        select(TripOffer).where(
            TripOffer.driver_id == driver_id,
            TripOffer.status == "PENDING",
            TripOffer.expires_at > now,
        )
    )
    if offer is None:
        return None
    try:
        return await _offer_view(session, offer)
    except AppError:
        return None


async def accept(
    session: AsyncSession,
    secrets: TripSecrets,
    driver_id: uuid.UUID,
    offer_id: uuid.UUID,
    key: str,
    now: dt.datetime,
) -> tuple[int, dict[str, Any]]:
    endpoint = ENDPOINT_ACCEPT.replace("{id}", str(offer_id))
    replay = await idempotency.claim(
        session,
        user_id=driver_id,
        endpoint=endpoint,
        key=key,
        body_hash=idempotency.request_hash({}),
    )
    if replay is not None:
        await session.rollback()
        return replay.status, replay.body
    offer = await session.scalar(
        select(TripOffer)
        .where(TripOffer.id == offer_id, TripOffer.driver_id == driver_id)
        .with_for_update()
    )
    if offer is None:
        raise not_found()
    if offer.status != "PENDING" or offer.expires_at <= now:
        raise offer_gone()
    tz = ZoneInfo(await city_timezone(session, await trip_city(session, offer.trip_id)))
    if await ineligibility(session, driver_id, now.astimezone(tz).date()):
        raise offer_gone()
    vehicle_id = await _active_vehicle(session, driver_id, now.astimezone(tz).date())
    if vehicle_id is None or not await claim_for_trip(session, driver_id, offer.trip_id):
        raise offer_gone()
    assigned = await assign_driver(
        session,
        secrets,
        offer.trip_id,
        driver_id=driver_id,
        vehicle_id=vehicle_id,
        actor=Actor("DRIVER", driver_id),
        now=now,
        idempotency_key=key,
        pickup_eta_s=offer.pickup_eta_s,
    )
    if not assigned:
        await session.rollback()
        await _withdraw(session, offer_id, now)
        raise offer_gone()
    offer.status = "ACCEPTED"
    offer.responded_at = now
    session.add(
        DriverAssignment(
            trip_id=offer.trip_id,
            driver_id=driver_id,
            vehicle_id=vehicle_id,
            source="AUTO_OFFER",
            assigned_at=now,
        )
    )
    await session.flush()
    out = (await driver_trip_view(session, secrets, offer.trip_id, driver_id)).model_dump(
        mode="json"
    )
    await idempotency.store(
        session, user_id=driver_id, endpoint=endpoint, key=key, status=200, body=out
    )
    await session.commit()
    return 200, out


async def _withdraw(session: AsyncSession, offer_id: uuid.UUID, now: dt.datetime) -> None:
    offer = await session.get(TripOffer, offer_id, with_for_update=True)
    if offer is not None and offer.status == "PENDING":
        offer.status = "CANCELLED"
        offer.responded_at = now
    await session.commit()


async def decline(
    session: AsyncSession,
    driver_id: uuid.UUID,
    offer_id: uuid.UUID,
    body: DeclineIn,
    now: dt.datetime,
) -> None:
    offer = await session.scalar(
        select(TripOffer)
        .where(TripOffer.id == offer_id, TripOffer.driver_id == driver_id)
        .with_for_update()
    )
    if offer is None:
        raise not_found()
    if offer.status == "DECLINED":
        return  # repeated tap
    if offer.status != "PENDING":
        raise offer_gone()
    offer.status = "DECLINED"
    offer.decline_reason = body.reason
    offer.responded_at = now
    await session.commit()


async def active_trip(session: AsyncSession, secrets: TripSecrets, driver_id: uuid.UUID) -> Any:
    trip_id = await current_trip_of(session, driver_id)
    if trip_id is None:
        return None
    return await driver_trip_view(session, secrets, trip_id, driver_id)


async def _active_vehicle(
    session: AsyncSession, driver_id: uuid.UUID, today: dt.date
) -> uuid.UUID | None:
    vehicle_id = await active_vehicle_of(session, driver_id)
    if vehicle_id is None:
        return None
    v = (await dispatch_vehicles(session, [vehicle_id], today)).get(vehicle_id)
    return vehicle_id if v is not None and v.approved and not v.has_expired_document else None


async def trip_event(
    session: AsyncSession,
    secrets: TripSecrets,
    driver_id: uuid.UUID,
    trip_id: uuid.UUID,
    body: TripEventIn,
    now: dt.datetime,
) -> DriverTripOut | None:
    """Apply a progress event (API-080). Delivery or a driver cancellation ends the
    assignment and frees the driver for new offers. Returns the driver's view, or None when
    the trip is no longer the driver's (after a cancellation)."""
    outcome = await apply_driver_event(session, secrets, driver_id, trip_id, body, now)
    if outcome.driver_released:
        await session.execute(
            update(DriverAssignment)
            .where(
                DriverAssignment.trip_id == trip_id,
                DriverAssignment.driver_id == driver_id,
                DriverAssignment.ended_at.is_(None),
            )
            .values(ended_at=now, end_reason=outcome.end_reason)
        )
        await release_from_trip(session, driver_id, trip_id)
    await session.commit()
    try:
        return await driver_trip_view(session, secrets, trip_id, driver_id)
    except AppError as exc:
        if exc.status == 404:
            return None
        raise


async def end_assignment(
    session: AsyncSession,
    trip_id: uuid.UUID,
    driver_id: uuid.UUID,
    now: dt.datetime,
    reason: str = "TRIP_CANCELLED",
) -> None:
    """End the driver's assignment (by default because the trip was cancelled) and free the
    driver for new offers (the caller commits)."""
    await session.execute(
        update(DriverAssignment)
        .where(
            DriverAssignment.trip_id == trip_id,
            DriverAssignment.driver_id == driver_id,
            DriverAssignment.ended_at.is_(None),
        )
        .values(ended_at=now, end_reason="TRIP_CANCELLED")
    )
    await release_from_trip(session, driver_id, trip_id)


async def driver_trip(
    session: AsyncSession, secrets: TripSecrets, driver_id: uuid.UUID, trip_id: uuid.UUID
) -> DriverTripOut:
    return await driver_trip_view(session, secrets, trip_id, driver_id)
