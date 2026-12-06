"""Trips for operations staff (API-250/251/254, FR-ADM-TRP-01/03, DOC-13 §8, DOC-16 §7).

Callers check permissions and city scope: listing functions take the cities a grant covers
(``None`` = all cities). Admin cancellation ("on behalf of" a party) charges a fee chosen by
the admin between 0 and the C3 amount (``CUSTOMER_AFTER_ARRIVAL``), never more; a fee needs
an assigned driver, who receives it less commission, as for a customer cancellation.
"""

import datetime as dt
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.bookings import errors
from telalaki.modules.bookings.admin_schemas import (
    AdminMoneyOut,
    AdminPhotoOut,
    AdminProofOut,
    AdminTimelineOut,
    AdminTripOut,
    AdminTripRowOut,
    AdminTripsOut,
    PersonOut,
    PostingLineOut,
    PostingOut,
)
from telalaki.modules.bookings.cancellation import CUSTOMER_CANCELLABLE, charge_fee
from telalaki.modules.bookings.codes import TripSecrets
from telalaki.modules.bookings.models import (
    ACTIVE_STATUSES,
    Trip,
    TripCargoPhoto,
    TripProof,
    TripStatusHistory,
)
from telalaki.modules.bookings.schemas import MoneyOut
from telalaki.modules.bookings.service import trip_view
from telalaki.modules.bookings.state import Actor, transition
from telalaki.modules.catalog.api import service_type_names
from telalaki.modules.fleet.api import vehicle_category_names
from telalaki.modules.identity.api import users_by_id
from telalaki.modules.ledger.api import trip_postings
from telalaki.modules.media.api import MediaStatic, review_urls
from telalaki.modules.pricing.api import AFTER_ARRIVAL, Fee, cancellation_fee

Cities = frozenset[uuid.UUID] | None
ReleaseDriver = Callable[[AsyncSession, uuid.UUID, uuid.UUID, dt.datetime], Awaitable[None]]
ON_BEHALF_OF = ("CUSTOMER", "DRIVER", "PLATFORM")


@dataclass(frozen=True)
class TripFilters:
    status: str | None = None  # a status, or "ACTIVE" for every active status
    city_id: uuid.UUID | None = None
    service_type_id: uuid.UUID | None = None
    vehicle_category_id: uuid.UUID | None = None
    driver_id: uuid.UUID | None = None
    customer_id: uuid.UUID | None = None
    payment_method: str | None = None
    payment_status: str | None = None
    reference: str | None = None  # trip reference (exact) or customer order reference (part)
    requested_from: dt.datetime | None = None
    requested_to: dt.datetime | None = None


def _money(amount: int | None) -> MoneyOut | None:
    return None if amount is None else MoneyOut(amount=amount)


def trips_in(cities: Cities) -> Select[Any]:
    """Ids of the trips in these cities (all trips for None)."""
    query = select(Trip.id)
    return query if cities is None else query.where(Trip.city_id.in_(cities))


def customers_in(cities: frozenset[uuid.UUID]) -> Select[Any]:
    """Customers with at least one trip in these cities (customer city scope)."""
    return select(Trip.customer_id).where(Trip.city_id.in_(cities)).distinct()


async def customer_in_cities(
    session: AsyncSession, customer_id: uuid.UUID, cities: frozenset[uuid.UUID]
) -> bool:
    found = await session.scalar(
        select(Trip.id).where(Trip.customer_id == customer_id, Trip.city_id.in_(cities)).limit(1)
    )
    return found is not None


async def _people(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, PersonOut]:
    users = await users_by_id(session, list(set(ids)))
    return {
        uid: PersonOut(id=uid, full_name=u.full_name, phone=u.phone_e164)
        for uid, u in users.items()
    }


async def _rows(session: AsyncSession, trips: list[Trip]) -> list[AdminTripRowOut]:
    people = await _people(
        session,
        [t.customer_id for t in trips] + [t.driver_id for t in trips if t.driver_id is not None],
    )
    services = await service_type_names(session)
    categories = await vehicle_category_names(session)
    return [
        AdminTripRowOut(
            id=t.id, reference=t.reference, status=t.status, city_id=t.city_id,
            service_type=services[t.service_type_id].code,
            vehicle_category=categories[t.vehicle_category_id][0],
            customer=people[t.customer_id],
            driver=people.get(t.driver_id) if t.driver_id else None,
            payment_method=t.payment_method, payment_status=t.payment_status,
            total=MoneyOut(amount=t.final_total_santim or t.quoted_total_santim),
            customer_order_reference=t.customer_order_reference,
            requested_at=t.requested_at, updated_at=t.updated_at,
        )
        for t in trips
    ]  # fmt: skip


async def trip_page(
    session: AsyncSession,
    cities: Cities,
    filters: TripFilters,
    *,
    customer_ids: Select[Any] | None = None,
    limit: int,
    offset: int,
) -> AdminTripsOut:
    """API-250: newest first. ``customer_ids`` limits to these customers (phone/name
    search)."""
    f = filters
    query = select(Trip)
    if cities is not None:
        query = query.where(Trip.city_id.in_(cities))
    if f.status == "ACTIVE":
        query = query.where(Trip.status.in_(ACTIVE_STATUSES))
    elif f.status is not None:
        query = query.where(Trip.status == f.status)
    for column, value in (
        (Trip.city_id, f.city_id),
        (Trip.service_type_id, f.service_type_id),
        (Trip.vehicle_category_id, f.vehicle_category_id),
        (Trip.driver_id, f.driver_id),
        (Trip.customer_id, f.customer_id),
        (Trip.payment_method, f.payment_method),
        (Trip.payment_status, f.payment_status),
    ):
        if value is not None:
            query = query.where(column == value)
    if f.reference:
        query = query.where(
            or_(
                Trip.reference == f.reference.upper(),
                Trip.customer_order_reference.icontains(f.reference, autoescape=True),
            )
        )
    if f.requested_from is not None:
        query = query.where(Trip.requested_at >= f.requested_from)
    if f.requested_to is not None:
        query = query.where(Trip.requested_at < f.requested_to)
    if customer_ids is not None:
        query = query.where(Trip.customer_id.in_(customer_ids))
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = await session.scalars(
        query.order_by(Trip.requested_at.desc(), Trip.id.desc()).limit(limit).offset(offset)
    )
    return AdminTripsOut(items=await _rows(session, list(page)), total=total)


async def trip_city_of(session: AsyncSession, trip_id: uuid.UUID) -> uuid.UUID | None:
    return await session.scalar(select(Trip.city_id).where(Trip.id == trip_id))


async def admin_trip(
    session: AsyncSession,
    secrets: TripSecrets,
    static: MediaStatic,
    trip_id: uuid.UUID,
    cities: Cities,
) -> AdminTripOut | None:
    """API-251 (None when missing or outside ``cities``). The delivery code is not shown:
    staff override proof of delivery instead (FR-ADM-TRP-04)."""
    trip = await session.get(Trip, trip_id)
    if trip is None or (cities is not None and trip.city_id not in cities):
        return None
    view = await trip_view(session, secrets, trip)
    view.delivery_code = None
    people = await _people(
        session, [trip.customer_id] + ([trip.driver_id] if trip.driver_id else [])
    )
    history = (
        await session.execute(
            select(
                TripStatusHistory,
                func.ST_Y(func.geometry(TripStatusHistory.location)),
                func.ST_X(func.geometry(TripStatusHistory.location)),
            )
            .where(TripStatusHistory.trip_id == trip.id)
            .order_by(TripStatusHistory.created_at, TripStatusHistory.id)
        )
    ).all()
    proofs = await session.scalars(
        select(TripProof).where(TripProof.trip_id == trip.id).order_by(TripProof.created_at)
    )
    photos = list(
        await session.scalars(
            select(TripCargoPhoto)
            .where(TripCargoPhoto.trip_id == trip.id)
            .order_by(TripCargoPhoto.created_at)
        )
    )
    urls = await review_urls(session, static, [p.file_id for p in photos])
    return AdminTripOut(
        trip=view,
        city_id=trip.city_id,
        customer=people[trip.customer_id],
        driver=people.get(trip.driver_id) if trip.driver_id else None,
        vehicle_id=trip.vehicle_id,
        cancelled_by=trip.cancelled_by,
        cancel_reason_code=trip.cancel_reason_code,
        cancel_reason_note=trip.cancel_reason_note,
        fit_override_by=trip.fit_override_by,
        fit_override_reason=trip.fit_override_reason,
        timeline=[
            AdminTimelineOut(
                from_status=h.from_status,
                to_status=h.to_status,
                actor_type=h.actor_type,
                actor_id=h.actor_id,
                reason_code=h.reason_code,
                note=h.note,
                lat=lat,
                lng=lng,
                client_time=h.client_time,
                at=h.created_at,
            )
            for h, lat, lng in history
        ],
        proofs=[
            AdminProofOut(
                proof_type=p.proof_type,
                method=p.method,
                receiver_name=p.receiver_name,
                has_signature=p.signature_file_id is not None,
                distance_to_stop_m=p.distance_to_stop_m,
                override_by=p.override_by,
                override_reason=p.override_reason,
                at=p.created_at,
            )
            for p in proofs
        ],
        photos=[
            AdminPhotoOut(
                stage=p.stage,
                url=urls[p.file_id].url,
                expires_at=urls[p.file_id].expires_at,
                uploaded_by=p.uploaded_by,
                at=p.created_at,
            )
            for p in photos
            if p.file_id in urls
        ],
        money=AdminMoneyOut(
            quoted_total=MoneyOut(amount=trip.quoted_total_santim),
            waiting_fee=MoneyOut(amount=trip.waiting_fee_santim),
            adjustment=MoneyOut(amount=trip.adjustment_santim),
            discount=MoneyOut(amount=trip.discount_santim),
            cancellation_fee=MoneyOut(amount=trip.cancellation_fee_santim),
            prior_balance=MoneyOut(amount=trip.prior_balance_santim),
            final_fare=_money(trip.final_fare_santim),
            final_total=_money(trip.final_total_santim),
            commission=_money(trip.commission_santim),
            driver_earning=_money(trip.driver_earning_santim),
        ),
        postings=[
            PostingOut(
                transaction_id=p.transaction_id,
                tx_type=p.tx_type,
                description=p.description,
                at=p.created_at,
                lines=[
                    PostingLineOut(
                        account_type=line.account_type,
                        owner_user_id=line.owner_user_id,
                        amount=line.amount_santim,
                    )
                    for line in p.lines
                ],
            )
            for p in await trip_postings(session, trip.id)
        ],
    )


# ------------------------------------------------------------------ admin cancellation
@dataclass(frozen=True)
class AdminCancel:
    on_behalf_of: str  # CUSTOMER | DRIVER | PLATFORM
    reason_code: str
    note: str
    fee_santim: int


async def max_admin_fee(session: AsyncSession, trip: Trip, now: dt.datetime) -> Fee:
    """The C3 amount: the most an admin may charge (DOC-16 §7)."""
    if trip.driver_id is None or trip.status == "SEARCHING":
        return Fee(0, 0)
    return await cancellation_fee(
        session,
        city_id=trip.city_id,
        vehicle_category_id=trip.vehicle_category_id,
        quote_id=trip.quote_id,
        scenario=AFTER_ARRIVAL,
        at=now,
    )


async def admin_cancel_options(
    session: AsyncSession, trip_id: uuid.UUID, cities: Cities, now: dt.datetime
) -> tuple[bool, int] | None:
    """Whether staff may cancel now, and the highest fee (None: not found or out of scope)."""
    trip = await session.get(Trip, trip_id)
    if trip is None or (cities is not None and trip.city_id not in cities):
        return None
    if trip.status not in CUSTOMER_CANCELLABLE:
        return False, 0
    return True, (await max_admin_fee(session, trip, now)).amount


async def admin_cancel(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID,
    trip_id: uuid.UUID,
    cities: Cities,
    body: AdminCancel,
    release_driver: ReleaseDriver,
    now: dt.datetime,
) -> tuple[Trip, uuid.UUID | None, Fee]:
    """API-254 (the caller audits and commits). Possible until pickup, as for customers;
    after pickup only the exception flows apply."""
    trip = await session.scalar(select(Trip).where(Trip.id == trip_id).with_for_update())
    if trip is None or (cities is not None and trip.city_id not in cities):
        raise AppError(404, "NOT_FOUND", "Not found")
    if trip.status not in CUSTOMER_CANCELLABLE:
        raise errors.invalid_transition()
    ceiling = await max_admin_fee(session, trip, now)
    if body.fee_santim > ceiling.amount:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Validation error",
            errors=[
                {
                    "field": "fee",
                    "code": "too_high",
                    "message": f"At most {ceiling.amount} santim for this trip.",
                }
            ],
            extra={"max_fee": {"amount": ceiling.amount, "currency": "ETB"}},
        )
    commission = body.fee_santim * ceiling.commission // ceiling.amount if ceiling.amount else 0
    fee = Fee(body.fee_santim, commission)
    driver_id = trip.driver_id if trip.status != "SEARCHING" else None
    await charge_fee(session, trip, fee, f"ADMIN_{body.on_behalf_of}")
    await transition(
        session,
        trip,
        "CANCELLED",
        Actor("ADMIN", admin_id),
        now=now,
        reason_code=body.reason_code,
        note=body.note,
        event_payload={"fee_santim": fee.amount, "on_behalf_of": body.on_behalf_of}
        | ({"driver_id": str(driver_id)} if driver_id else {}),
    )
    trip.cancelled_by = "ADMIN"
    trip.cancel_reason_code = body.reason_code
    trip.cancel_reason_note = body.note
    if driver_id is not None:
        await release_driver(session, trip.id, driver_id, now)
    await session.flush()
    return trip, driver_id, fee


# ------------------------------------------------------------------ dashboard figures
@dataclass(frozen=True)
class DayFigures:
    day: dt.date
    completed: int
    cancelled: int
    no_driver_found: int
    gmv_santim: int


@dataclass(frozen=True)
class TripKpis:
    active_by_status: dict[str, int]
    completed: int
    cancelled_by: dict[str, int]
    no_driver_found: int
    match_rate: float | None  # assigned / (requests with a dispatch outcome)
    median_time_to_match_s: int | None
    gmv_santim: int
    commission_santim: int
    digital_share: float | None
    days: list[DayFigures]


async def trip_kpis(
    session: AsyncSession, cities: Cities, start: dt.datetime, end: dt.datetime, tz: dt.tzinfo
) -> TripKpis:
    """FR-ADM-DSH-01 for [start, end); days are counted in ``tz``."""
    scope = [Trip.city_id.in_(cities)] if cities is not None else []
    active = await session.execute(
        select(Trip.status, func.count())
        .where(Trip.status.in_(ACTIVE_STATUSES), *scope)
        .group_by(Trip.status)
    )
    done = and_(Trip.completed_at >= start, Trip.completed_at < end, *scope)
    completed, gmv, commission, digital = (
        await session.execute(
            select(
                func.count(),
                func.coalesce(func.sum(Trip.final_total_santim), 0),
                func.coalesce(func.sum(Trip.commission_santim), 0),
                func.count().filter(Trip.payment_method == "DIGITAL"),
            ).where(done)
        )
    ).one()
    cancelled = await session.execute(
        select(Trip.cancelled_by, func.count())
        .where(Trip.cancelled_at >= start, Trip.cancelled_at < end, *scope)
        .group_by(Trip.cancelled_by)
    )
    requested = and_(Trip.requested_at >= start, Trip.requested_at < end, *scope)
    assigned, no_driver, median = (
        await session.execute(
            select(
                func.count().filter(Trip.assigned_at.is_not(None)),
                func.count().filter(Trip.status == "NO_DRIVER_FOUND"),
                func.percentile_cont(0.5).within_group(
                    func.extract("epoch", Trip.assigned_at - Trip.requested_at)
                ),
            ).where(requested)
        )
    ).one()
    outcomes = assigned + no_driver
    day = func.date(func.timezone(str(tz), func.coalesce(Trip.completed_at, Trip.cancelled_at)))
    daily = await session.execute(
        select(
            day,
            func.count().filter(Trip.status == "COMPLETED"),
            func.count().filter(Trip.status == "CANCELLED"),
            func.count().filter(Trip.status == "NO_DRIVER_FOUND"),
            func.coalesce(func.sum(Trip.final_total_santim).filter(Trip.status == "COMPLETED"), 0),
        )
        .where(
            or_(
                and_(Trip.completed_at >= start, Trip.completed_at < end),
                and_(Trip.cancelled_at >= start, Trip.cancelled_at < end),
                and_(
                    Trip.status == "NO_DRIVER_FOUND",
                    Trip.updated_at >= start,
                    Trip.updated_at < end,
                ),
            ),
            *scope,
        )
        .group_by(day)
        .order_by(day)
    )
    return TripKpis(
        active_by_status=dict(active.all()),
        completed=completed,
        cancelled_by={k or "UNKNOWN": v for k, v in cancelled.all()},
        no_driver_found=no_driver,
        match_rate=round(assigned / outcomes, 4) if outcomes else None,
        median_time_to_match_s=round(median) if median is not None else None,
        gmv_santim=int(gmv),
        commission_santim=int(commission),
        digital_share=round(digital / completed, 4) if completed else None,
        days=[DayFigures(d, c, x, n, int(g)) for d, c, x, n, g in daily.all() if d is not None],
    )


@dataclass(frozen=True)
class ActiveTrip:
    id: uuid.UUID
    reference: str
    status: str
    city_id: uuid.UUID
    service_type_id: uuid.UUID
    driver_id: uuid.UUID | None
    status_since: dt.datetime


async def active_trips(session: AsyncSession, cities: Cities) -> list[ActiveTrip]:
    """Active trips with the time of their last status change (stuck-trip alerts)."""
    since = (
        select(func.max(TripStatusHistory.created_at))
        .where(TripStatusHistory.trip_id == Trip.id)
        .scalar_subquery()
    )
    query = select(
        Trip.id, Trip.reference, Trip.status, Trip.city_id, Trip.service_type_id,
        Trip.driver_id, func.coalesce(since, Trip.requested_at),
    ).where(Trip.status.in_(ACTIVE_STATUSES))  # fmt: skip
    if cities is not None:
        query = query.where(Trip.city_id.in_(cities))
    return [ActiveTrip(*row) for row in (await session.execute(query)).all()]


async def held_driver_earnings(
    session: AsyncSession, trip_ids: list[uuid.UUID], driver_ids: list[uuid.UUID]
) -> dict[uuid.UUID, int]:
    """Earnings of these drivers on these trips (payout holds)."""
    if not trip_ids or not driver_ids:
        return {}
    rows = await session.execute(
        select(Trip.driver_id, func.coalesce(func.sum(Trip.driver_earning_santim), 0))
        .where(
            Trip.id.in_(trip_ids),
            Trip.driver_id.in_(driver_ids),
            Trip.driver_earning_santim.is_not(None),
        )
        .group_by(Trip.driver_id)
    )
    return {d: int(v) for d, v in rows.all() if d is not None and v}


@dataclass(frozen=True)
class CashCollected:
    trips: int
    collected_santim: int  # what customers paid the driver in cash


async def cash_collected(
    session: AsyncSession, cities: Cities, start: dt.datetime, end: dt.datetime
) -> dict[uuid.UUID, CashCollected]:
    """Completed cash trips per driver in [start, end) (cash reconciliation)."""
    query = (
        select(Trip.driver_id, func.count(), func.coalesce(func.sum(Trip.final_total_santim), 0))
        .where(
            Trip.status == "COMPLETED",
            Trip.payment_method == "CASH",
            Trip.completed_at >= start,
            Trip.completed_at < end,
        )
        .group_by(Trip.driver_id)
    )
    if cities is not None:
        query = query.where(Trip.city_id.in_(cities))
    return {d: CashCollected(n, int(v)) for d, n, v in (await session.execute(query)).all() if d}


# ------------------------------------------------------- manual assignment (API-253)
REASSIGNABLE = ("DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP")


async def _locked_trip(session: AsyncSession, trip_id: uuid.UUID, cities: Cities) -> Trip:
    trip = await session.scalar(select(Trip).where(Trip.id == trip_id).with_for_update())
    if trip is None or (cities is not None and trip.city_id not in cities):
        raise AppError(404, "NOT_FOUND", "Not found")
    return trip


async def admin_free_for_assignment(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID,
    trip_id: uuid.UUID,
    cities: Cities,
    new_driver_id: uuid.UUID,
    note: str,
    now: dt.datetime,
) -> uuid.UUID | None:
    """API-253, first half (the caller assigns the new driver in the same transaction, ends
    the old assignment, audits and commits). A searching trip needs nothing; an assigned trip
    goes back to SEARCHING without its driver, whose id is returned. Possible until loading
    starts, as for drivers cancelling."""
    trip = await _locked_trip(session, trip_id, cities)
    if trip.status == "SEARCHING":
        return None
    if trip.status not in REASSIGNABLE:
        raise errors.invalid_transition()
    old = trip.driver_id
    if old == new_driver_id:
        raise AppError(409, "ALREADY_ASSIGNED", "This driver already has the trip")
    trip.driver_id, trip.vehicle_id, trip.matching_round = None, None, 0
    await transition(
        session, trip, "SEARCHING", Actor("ADMIN", admin_id), now=now,
        reason_code="ADMIN_REASSIGN", note=note,
        event_payload={"event": "ADMIN_REASSIGN"} | ({"driver_id": str(old)} if old else {}),
    )  # fmt: skip
    await session.flush()
    return old


# ------------------------------------------------------- proof-of-delivery override (API-255)
POD_OVERRIDABLE = ("ARRIVED_AT_DROPOFF", "DELIVERY_FAILED")


async def admin_pod_override(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID,
    trip_id: uuid.UUID,
    cities: Cities,
    receiver_name: str,
    reason: str,
    now: dt.datetime,
) -> tuple[Trip, uuid.UUID | None]:
    """API-255 (FR-ADM-TRP-04): the receiver has no code and support has verified the
    delivery (e.g. by calling the customer). Recorded as an ``ADMIN_OVERRIDE`` delivery proof
    with the admin and the reason; the trip is then DELIVERED as if the code had been entered
    (payment follows as usual). Returns the trip and its driver, whose assignment the caller
    ends; the caller audits and commits."""
    trip = await _locked_trip(session, trip_id, cities)
    if trip.status not in POD_OVERRIDABLE:
        raise errors.invalid_transition()
    session.add(
        TripProof(
            trip_id=trip.id, proof_type="DELIVERY", method="ADMIN_OVERRIDE",
            receiver_name=receiver_name, override_by=admin_id, override_reason=reason,
        )
    )  # fmt: skip
    trip.payment_status = "PENDING"
    driver = trip.driver_id
    await transition(
        session, trip, "DELIVERED", Actor("ADMIN", admin_id), now=now,
        reason_code="POD_OVERRIDE", note=reason,
        event_payload={"event": "POD_OVERRIDE"} | ({"driver_id": str(driver)} if driver else {}),
    )  # fmt: skip
    await session.flush()
    return trip, driver


async def record_fit_override(
    session: AsyncSession, trip_id: uuid.UUID, admin_id: uuid.UUID | None, reason: str | None
) -> None:
    """Who let the goods go with a vehicle that fails F2-F7, and why (cleared when the trip
    is given to a vehicle they fit)."""
    trip = await session.get(Trip, trip_id)
    if trip is not None:
        trip.fit_override_by, trip.fit_override_reason = admin_id, reason
