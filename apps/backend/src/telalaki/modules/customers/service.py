"""Customer profile (FR-CUS-01, FR-AUTH-04; API-030/031)."""

import decimal
import uuid

from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.security.jwt import App
from telalaki.modules.catalog.api import check_accepted_legal_versions
from telalaki.modules.customers.models import Customer
from telalaki.modules.customers.schemas import CustomerProfileIn, CustomerProfileOut
from telalaki.modules.identity.api import (
    PROFILE_REQUIRED,
    ProfileState,
    get_user,
    record_consents,
    update_user_details,
)


async def customer_profile_state(session: AsyncSession, user_id: uuid.UUID) -> ProfileState:
    exists = await session.scalar(select(Customer.user_id).where(Customer.user_id == user_id))
    if exists is None:
        return ProfileState(PROFILE_REQUIRED, ())
    return ProfileState("COMPLETE", ("customer",))


async def get_profile(session: AsyncSession, user_id: uuid.UUID) -> CustomerProfileOut | None:
    customer = await session.get(Customer, user_id)
    user = await get_user(session, user_id)
    if customer is None or user is None:
        return None
    return CustomerProfileOut(
        user_id=user_id,
        full_name=user.full_name,
        email=user.email,
        language=user.language_code,
        customer_type=customer.customer_type,
        status=customer.status,
        created_at=customer.created_at,
    )


async def create_profile(
    session: AsyncSession,
    user_id: uuid.UUID,
    body: CustomerProfileIn,
    ip: str | None,
    *,
    production: bool,
) -> CustomerProfileOut:
    if await session.get(Customer, user_id) is not None:
        raise AppError(409, "PROFILE_ALREADY_EXISTS", "Profile already exists")
    await check_accepted_legal_versions(
        session,
        terms=body.accepted_terms_version,
        privacy=body.accepted_privacy_version,
        production=production,
    )
    try:
        await update_user_details(
            session, user_id, full_name=body.full_name, email=body.email, language=body.language
        )
        session.add(Customer(user_id=user_id))
        await record_consents(
            session,
            user_id,
            App.CUSTOMER,
            terms_version=body.accepted_terms_version,
            privacy_version=body.accepted_privacy_version,
            ip=ip,
        )
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if "ux_users_email" in str(exc.orig):
            raise AppError(
                409,
                "EMAIL_IN_USE",
                "Email already in use",
                errors=[{"field": "email", "code": "in_use", "message": "Use another email."}],
            ) from exc
        raise AppError(409, "PROFILE_ALREADY_EXISTS", "Profile already exists") from exc
    profile = await get_profile(session, user_id)
    assert profile is not None
    return profile


async def set_customer_rating(
    session: AsyncSession, customer_id: uuid.UUID, average: decimal.Decimal | None, count: int
) -> None:
    """Shown to drivers on offers (FR-SYS-11: rolling average kept by ratings)."""
    await session.execute(
        update(Customer)
        .where(Customer.user_id == customer_id)
        .values(rating_avg=average, rating_count=count)
    )
