"""Driver profile (FR-DRV-01, FR-AUTH-04; API-060/061). Selfie, documents and vehicles
are added by later onboarding milestones (FR-DRV-02/03)."""

import datetime as dt
import decimal
import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.security.jwt import App
from telalaki.modules.catalog.api import check_accepted_legal_versions, is_active_city
from telalaki.modules.drivers.models import Driver
from telalaki.modules.drivers.schemas import DriverProfileIn, DriverProfileOut
from telalaki.modules.identity.api import (
    PROFILE_REQUIRED,
    ProfileState,
    get_user,
    record_consents,
    update_user_details,
)

MIN_DRIVER_AGE_YEARS = 21  # FR-DRV-01 [BASELINE]
ETHIOPIA_TZ = dt.timezone(dt.timedelta(hours=3), "EAT")  # no daylight saving


def age_on(birth: dt.date, today: dt.date) -> int:
    return today.year - birth.year - ((today.month, today.day) < (birth.month, birth.day))


def _validation(field: str, code: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": code, "message": message}],
    )


async def driver_profile_state(session: AsyncSession, user_id: uuid.UUID) -> ProfileState:
    status = await session.scalar(select(Driver.status).where(Driver.user_id == user_id))
    if status is None:
        return ProfileState(PROFILE_REQUIRED, ())
    return ProfileState(f"DRIVER_{status}", ("driver",))


async def get_profile(session: AsyncSession, user_id: uuid.UUID) -> DriverProfileOut | None:
    driver = await session.get(Driver, user_id)
    user = await get_user(session, user_id)
    if driver is None or user is None:
        return None
    return DriverProfileOut(
        user_id=user_id,
        full_name=user.full_name,
        date_of_birth=driver.date_of_birth,
        gender=driver.gender,
        city_id=driver.city_id,
        emergency_contact_name=driver.emergency_contact_name,
        emergency_contact_phone=driver.emergency_contact_phone,
        status=driver.status,
        status_reason=driver.status_reason,
        created_at=driver.created_at,
    )


async def create_profile(
    session: AsyncSession,
    user_id: uuid.UUID,
    body: DriverProfileIn,
    ip: str | None,
    today: dt.date | None = None,
    *,
    production: bool,
) -> DriverProfileOut:
    if await session.get(Driver, user_id) is not None:
        raise AppError(409, "PROFILE_ALREADY_EXISTS", "Profile already exists")
    await check_accepted_legal_versions(
        session,
        terms=body.accepted_terms_version,
        privacy=body.accepted_privacy_version,
        production=production,
    )
    today = today or dt.datetime.now(ETHIOPIA_TZ).date()
    if body.date_of_birth > today or age_on(body.date_of_birth, today) < MIN_DRIVER_AGE_YEARS:
        raise _validation(
            "date_of_birth", "too_young", f"Drivers must be at least {MIN_DRIVER_AGE_YEARS}."
        )
    if not await is_active_city(session, body.city_id):
        raise _validation("city_id", "unknown_city", "Choose an operating city.")
    user = await get_user(session, user_id)
    if user is not None and user.phone_e164 == body.emergency_contact_phone:
        raise _validation("emergency_contact_phone", "own_number", "Use someone else's number.")
    try:
        await update_user_details(session, user_id, full_name=body.full_name)
        session.add(
            Driver(
                user_id=user_id,
                city_id=body.city_id,
                date_of_birth=body.date_of_birth,
                gender=body.gender,
                emergency_contact_name=body.emergency_contact_name,
                emergency_contact_phone=body.emergency_contact_phone,
            )
        )
        await record_consents(
            session,
            user_id,
            App.DRIVER,
            terms_version=body.accepted_terms_version,
            privacy_version=body.accepted_privacy_version,
            ip=ip,
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise AppError(409, "PROFILE_ALREADY_EXISTS", "Profile already exists") from exc
    profile = await get_profile(session, user_id)
    assert profile is not None
    return profile


async def driver_rating(session: AsyncSession, driver_id: uuid.UUID) -> float | None:
    rating = await session.scalar(select(Driver.rating_avg).where(Driver.user_id == driver_id))
    return float(rating) if rating is not None else None


async def set_driver_rating(
    session: AsyncSession, driver_id: uuid.UUID, average: decimal.Decimal | None, count: int
) -> None:
    """Shown on offers and to customers (FR-SYS-11: rolling average kept by ratings)."""
    await session.execute(
        update(Driver)
        .where(Driver.user_id == driver_id)
        .values(rating_avg=average, rating_count=count)
    )


async def driver_city(session: AsyncSession, driver_id: uuid.UUID) -> uuid.UUID | None:
    return await session.scalar(select(Driver.city_id).where(Driver.user_id == driver_id))
