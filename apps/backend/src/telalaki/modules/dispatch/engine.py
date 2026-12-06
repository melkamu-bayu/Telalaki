"""Matching engine (FR-SYS-01, DOC-15 §6).

A tick, run every few seconds by the worker, does three things:

1. expires offers whose 20 s are up (a driver who misses too many in a row goes offline);
2. withdraws pending offers of trips that are no longer searching (cancelled, assigned);
3. for each searching trip without a pending offer, sends one exclusive offer to the best
   candidate of the current round, widening the radius (3 -> 6 -> 10 km) when a round has
   no candidates left or has had its 5 offers. The last radius is searched again on later
   ticks, since drivers come online, until 5 minutes have passed: then ``NO_DRIVER_FOUND``.

Candidates (rules 1-4): fresh position within the radius, online, ACTIVE, not on a trip,
no pending offer, never offered this trip, approved active vehicle of the booked category
whose **own** cargo space and capacity pass F1-F7, no expired document.

Not yet: the wallet rule (needs the ledger) and the optional category upgrade (setting
``dispatch.allow_category_upgrade``, default off; only the default is supported).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal
from zoneinfo import ZoneInfo

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from telalaki.integrations.routes import estimated_duration_s
from telalaki.modules.bookings.api import (
    TripForDispatch,
    lock_searching_trip,
    no_driver_found,
    searching_trip_ids,
    set_matching_round,
    trip_status,
)
from telalaki.modules.catalog.api import cargo_category_names, city_timezone
from telalaki.modules.dispatch.config import DispatchConfig, Weights, load_config
from telalaki.modules.dispatch.models import DriverAssignment, TripOffer
from telalaki.modules.drivers.api import available_drivers, take_offline
from telalaki.modules.fleet.api import LoadingHelp, dispatch_vehicles, evaluate_fit
from telalaki.modules.pricing.api import quoted_driver_earning
from telalaki.modules.tracking.api import nearby_present

TRIPS_PER_TICK = 100
# New drivers without a rating or acceptance history score in the middle [PLACEHOLDER].
NEUTRAL = 0.5


@dataclass(frozen=True)
class Candidate:
    driver_id: uuid.UUID
    vehicle_id: uuid.UUID
    distance_m: int
    score: Decimal


def score(
    distance_m: int,
    radius_m: int,
    rating: float | None,
    acceptance: float | None,
    idle_min: float | None,
    w: Weights,
) -> Decimal:
    """DOC-15 §6: 0.60 x (1 - d/R) + 0.15 x (rating - 1)/4 + 0.15 x acceptance + 0.10 x idle."""
    d = 1 - min(distance_m / radius_m, 1.0)
    r = (rating - 1) / 4 if rating is not None else NEUTRAL
    a = acceptance if acceptance is not None else NEUTRAL
    i = 1.0 if idle_min is None else min(1.0, idle_min / 60)
    value = w.distance * d + w.rating * r + w.acceptance * a + w.idle * i
    return Decimal(str(round(value, 4)))


async def _idle_minutes(
    session: AsyncSession, driver_ids: list[uuid.UUID], now: dt.datetime
) -> dict[uuid.UUID, float]:
    rows = await session.execute(
        select(DriverAssignment.driver_id, func.max(DriverAssignment.ended_at))
        .where(DriverAssignment.driver_id.in_(driver_ids), DriverAssignment.ended_at.is_not(None))
        .group_by(DriverAssignment.driver_id)
    )
    return {d: (now - at).total_seconds() / 60 for d, at in rows.all() if at is not None}


async def candidates(
    session: AsyncSession,
    trip: TripForDispatch,
    radius_m: int,
    exclude: frozenset[uuid.UUID],
    cfg: DispatchConfig,
    now: dt.datetime,
) -> list[Candidate]:
    """Eligible drivers within ``radius_m`` of the pickup, best score first."""
    near = await nearby_present(session, trip.pickup_lat, trip.pickup_lng, radius_m, now, exclude)
    if not near:
        return []
    today = now.astimezone(ZoneInfo(await city_timezone(session, trip.city_id))).date()
    ids = [n.driver_id for n in near]
    available = {a.driver_id: a for a in await available_drivers(session, ids, today)}
    busy = set(
        await session.scalars(
            select(TripOffer.driver_id).where(
                TripOffer.driver_id.in_(ids), TripOffer.status == "PENDING"
            )
        )
    )
    vehicles = await dispatch_vehicles(session, [a.vehicle_id for a in available.values()], today)
    idle = await _idle_minutes(session, ids, now)
    help_ = LoadingHelp(helpers=trip.helpers_count)
    out = []
    for n in near:
        a = available.get(n.driver_id)
        if a is None or n.driver_id in busy:
            continue
        v = vehicles.get(a.vehicle_id)
        if (
            v is None
            or v.driver_id != a.driver_id
            or not v.approved
            or v.has_expired_document
            or v.category_id != trip.vehicle_category_id
            or not evaluate_fit(trip.items, v.capacity, help_, cfg.fill_factor).ok
        ):
            continue
        s = score(
            n.distance_m, radius_m, a.rating, a.acceptance_rate, idle.get(n.driver_id), cfg.weights
        )
        out.append(Candidate(n.driver_id, a.vehicle_id, n.distance_m, s))
    out.sort(key=lambda c: (-c.score, c.distance_m))
    return out


async def _expire_offers(session: AsyncSession, cfg: DispatchConfig, now: dt.datetime) -> int:
    expired = list(
        await session.scalars(
            update(TripOffer)
            .where(TripOffer.status == "PENDING", TripOffer.expires_at <= now)
            .values(status="EXPIRED", responded_at=now)
            .returning(TripOffer.driver_id)
        )
    )
    for driver_id in set(expired):
        recent = list(
            await session.scalars(
                select(TripOffer.status)
                .where(TripOffer.driver_id == driver_id, TripOffer.status != "CANCELLED")
                .order_by(TripOffer.sent_at.desc())
                .limit(cfg.missed_offers_auto_offline)
            )
        )
        if len(recent) == cfg.missed_offers_auto_offline and set(recent) == {"EXPIRED"}:
            await take_offline(session, driver_id)
    return len(expired)


async def _withdraw_stale_offers(session: AsyncSession, now: dt.datetime) -> int:
    pending = list(
        await session.execute(
            select(TripOffer.id, TripOffer.trip_id).where(TripOffer.status == "PENDING")
        )
    )
    stale = [oid for oid, tid in pending if await trip_status(session, tid) != "SEARCHING"]
    if stale:
        await session.execute(
            update(TripOffer)
            .where(TripOffer.id.in_(stale), TripOffer.status == "PENDING")
            .values(status="CANCELLED", responded_at=now)
        )
    return len(stale)


async def process_trip(
    session: AsyncSession,
    trip_id: uuid.UUID,
    cfg: DispatchConfig,
    cargo_codes: dict[uuid.UUID, str],
    now: dt.datetime,
) -> str:
    """One matching step for one trip; returns what happened (for logs and tests)."""
    trip = await lock_searching_trip(session, trip_id, cargo_codes)
    if trip is None:
        return "SKIPPED"
    pending = await session.scalar(
        select(TripOffer.id).where(TripOffer.trip_id == trip.id, TripOffer.status == "PENDING")
    )
    if pending is not None:
        return "WAITING_FOR_DRIVER"
    if (now - trip.searching_since).total_seconds() >= cfg.max_search_s:
        await no_driver_found(session, trip.id, now)
        return "NO_DRIVER_FOUND"
    offered = frozenset(
        await session.scalars(select(TripOffer.driver_id).where(TripOffer.trip_id == trip.id))
    )
    round_ = max(trip.matching_round, 1)
    while True:
        radius = cfg.radii_m[min(round_, len(cfg.radii_m)) - 1]
        sent = await session.scalar(
            select(func.count())
            .select_from(TripOffer)
            .where(
                TripOffer.trip_id == trip.id,
                TripOffer.round == round_,
                TripOffer.sent_at >= trip.searching_since,
            )
        )
        if (sent or 0) < cfg.max_offers_per_round:
            for c in await candidates(session, trip, radius, offered, cfg, now):
                try:
                    async with session.begin_nested():
                        session.add(
                            TripOffer(
                                trip_id=trip.id,
                                driver_id=c.driver_id,
                                round=round_,
                                rank_in_round=(sent or 0) + 1,
                                score=c.score,
                                pickup_distance_m=c.distance_m,
                                pickup_eta_s=estimated_duration_s(c.distance_m),
                                driver_earning_santim=await quoted_driver_earning(
                                    session, trip.quote_id
                                ),
                                sent_at=now,
                                expires_at=now + dt.timedelta(seconds=cfg.offer_timeout_s),
                            )
                        )
                except IntegrityError:
                    continue  # the driver was just offered another trip
                await set_matching_round(session, trip.id, round_)
                return "OFFERED"
        if round_ < len(cfg.radii_m):
            round_ += 1
            continue
        await set_matching_round(session, trip.id, round_)
        return "SEARCHING"


@dataclass(frozen=True)
class TickResult:
    expired: int
    withdrawn: int
    outcomes: dict[uuid.UUID, str]


async def tick(
    factory: async_sessionmaker[AsyncSession], now: dt.datetime | None = None
) -> TickResult:
    now = now or dt.datetime.now(dt.UTC)
    async with factory() as session:
        cfg = await load_config(session)
        expired = await _expire_offers(session, cfg, now)
        withdrawn = await _withdraw_stale_offers(session, now)
        await session.commit()
        codes = {i: n.code for i, n in (await cargo_category_names(session)).items()}
        trip_ids = await searching_trip_ids(session, TRIPS_PER_TICK)
    outcomes = {}
    for trip_id in trip_ids:
        async with factory() as session:
            outcomes[trip_id] = await process_trip(session, trip_id, cfg, codes, now)
            await session.commit()
    return TickResult(expired, withdrawn, outcomes)
