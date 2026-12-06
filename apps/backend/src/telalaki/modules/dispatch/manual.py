"""Manual assignment and reassignment by operations (API-253, FR-ADM-TRP-02, FR-SYS-16).

The chosen driver must be able to take a trip at all (active, documents and vehicle valid,
wallet not blocked, not on another trip) and drive the booked vehicle category; being online
is not required, as the dispatcher has usually phoned them. The goods are checked against
the driver's own vehicle: rule F1 (goods the category may not carry) can never be
overridden; F2-F7 only when the admin names each failing rule. Everything happens in one
transaction under the trip lock, so the matching engine never offers the trip in between.
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from zoneinfo import ZoneInfo

from sqlalchemy import update
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.bookings.api import (
    Actor,
    TripSecrets,
    admin_free_for_assignment,
    assign_driver,
    record_fit_override,
    searching_trip,
)
from telalaki.modules.catalog.api import cargo_category_names, city_timezone
from telalaki.modules.dispatch.config import load_config
from telalaki.modules.dispatch.models import DriverAssignment
from telalaki.modules.drivers.api import (
    active_vehicle_of,
    claim_for_trip,
    ineligibility,
    release_from_trip,
)
from telalaki.modules.fleet.api import LoadingHelp, Reason, dispatch_vehicles, evaluate_fit

OVERRIDABLE = frozenset(r.value for r in Reason) - {Reason.CATEGORY_NOT_ALLOWED.value}


@dataclass(frozen=True)
class ManualAssignment:
    previous_driver_id: uuid.UUID | None
    vehicle_id: uuid.UUID
    overridden: tuple[str, ...]  # fit rules F2-F7 the admin overrode


def _refused(code: str, title: str, detail: str, **extra: object) -> AppError:
    return AppError(422, code, title, detail=detail, extra=extra or None)


async def manual_assign(
    session: AsyncSession,
    secrets: TripSecrets,
    *,
    admin_id: uuid.UUID,
    trip_id: uuid.UUID,
    cities: frozenset[uuid.UUID] | None,
    driver_id: uuid.UUID,
    overrides: frozenset[str],
    note: str,
    now: dt.datetime,
) -> ManualAssignment:
    """The caller audits and commits."""
    previous = await admin_free_for_assignment(
        session, admin_id=admin_id, trip_id=trip_id, cities=cities, new_driver_id=driver_id,
        note=note, now=now,
    )  # fmt: skip
    codes = {i: n.code for i, n in (await cargo_category_names(session)).items()}
    trip = await searching_trip(session, trip_id, codes)
    if trip is None:  # pragma: no cover - the trip is locked and SEARCHING here
        raise AppError(409, "INVALID_STATE_TRANSITION", "This is not possible at this stage")
    today = now.astimezone(ZoneInfo(await city_timezone(session, trip.city_id))).date()
    reasons = await ineligibility(session, driver_id, today)
    if reasons:
        raise _refused(
            "DRIVER_NOT_ELIGIBLE", "This driver cannot take trips now",
            "Fix the driver's account first.", reasons=reasons,
        )  # fmt: skip
    vehicle_id = await active_vehicle_of(session, driver_id)
    assert vehicle_id is not None  # ineligibility() checks it
    vehicle = (await dispatch_vehicles(session, [vehicle_id], today))[vehicle_id]
    if vehicle.category_id != trip.vehicle_category_id:
        raise _refused(
            "VEHICLE_CATEGORY_MISMATCH", "Wrong vehicle category",
            "The driver's vehicle is not of the booked category.",
        )  # fmt: skip
    cfg = await load_config(session)
    fit = evaluate_fit(
        trip.items, vehicle.capacity, LoadingHelp(helpers=trip.helpers_count), cfg.fill_factor
    )
    failing = tuple(r.value for r in fit.reasons)
    if Reason.CATEGORY_NOT_ALLOWED in fit.reasons:
        raise _refused(
            "GOODS_NOT_ALLOWED", "This vehicle may not carry these goods",
            "Rule F1 cannot be overridden.", fit_reasons=list(failing),
        )  # fmt: skip
    missing = [r for r in failing if r not in overrides]
    if missing:
        raise _refused(
            "FIT_OVERRIDE_REQUIRED", "The goods do not fit this vehicle",
            "Name each failing rule in override_fit to assign anyway.",
            fit_reasons=list(failing),
        )  # fmt: skip
    # One driver per trip (ux_drivers_current_trip): free the previous one first.
    if previous is not None:
        await session.execute(
            update(DriverAssignment)
            .where(
                DriverAssignment.trip_id == trip_id,
                DriverAssignment.driver_id == previous,
                DriverAssignment.ended_at.is_(None),
            )
            .values(ended_at=now, end_reason="REASSIGNED")
        )
        await release_from_trip(session, previous, trip_id)
        await session.flush()
    if not await claim_for_trip(session, driver_id, trip_id):
        raise AppError(409, "DRIVER_BUSY", "The driver is on another trip")
    assigned = await assign_driver(
        session, secrets, trip_id, driver_id=driver_id, vehicle_id=vehicle_id,
        actor=Actor("ADMIN", admin_id), now=now,
    )  # fmt: skip
    if not assigned:  # pragma: no cover - same lock
        raise AppError(409, "INVALID_STATE_TRANSITION", "This is not possible at this stage")
    await record_fit_override(
        session, trip_id, admin_id if failing else None,
        f"{', '.join(failing)}: {note}"[:1000] if failing else None,
    )  # fmt: skip
    session.add(
        DriverAssignment(
            trip_id=trip_id, driver_id=driver_id, vehicle_id=vehicle_id, source="ADMIN_MANUAL",
            assigned_at=now,
        )
    )  # fmt: skip
    await session.flush()
    return ManualAssignment(previous, vehicle_id, failing)
