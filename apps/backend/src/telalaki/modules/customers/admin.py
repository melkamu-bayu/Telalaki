"""Customer administration (API-220…223, FR-ADM-CUS-01/02, DOC-13 §5).

A suspended customer keeps their account: they can still sign in, follow and pay for their
trips, settle a balance and contact support, but cannot get prices or book (FR-ADM-CUS-02).
Trips already booked continue. Suspension and reactivation are audited and the customer is
notified (``customer.suspended`` / ``customer.reactivated``).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.outbox import OutboxEvent
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.customers.models import Customer
from telalaki.modules.identity.api import user_search, users_by_id

STATUSES = ("ACTIVE", "SUSPENDED")


@dataclass(frozen=True)
class CustomerRow:
    user_id: uuid.UUID
    full_name: str | None
    phone_e164: str
    email: str | None
    language_code: str
    customer_type: str
    status: str
    suspended_reason: str | None
    account_status: str  # the user account (ACTIVE, SUSPENDED, DELETION_REQUESTED, …)
    rating_avg: float | None
    rating_count: int
    completed_trips: int
    last_login_at: dt.datetime | None
    created_at: dt.datetime


def suspended() -> AppError:
    return AppError(
        403,
        "CUSTOMER_SUSPENDED",
        "Your account is suspended",
        detail="You cannot book until support reactivates your account.",
    )


async def ensure_can_book(session: AsyncSession, user_id: uuid.UUID) -> None:
    """Quotes and bookings are refused while the customer is suspended."""
    status = await session.scalar(select(Customer.status).where(Customer.user_id == user_id))
    if status == "SUSPENDED":
        raise suspended()


async def _rows(session: AsyncSession, customers: list[Customer]) -> list[CustomerRow]:
    users = await users_by_id(session, [c.user_id for c in customers])
    out = []
    for c in customers:
        u = users[c.user_id]
        out.append(
            CustomerRow(
                user_id=c.user_id, full_name=u.full_name, phone_e164=u.phone_e164,
                email=u.email, language_code=u.language_code, customer_type=c.customer_type,
                status=c.status, suspended_reason=c.suspended_reason, account_status=u.status,
                rating_avg=float(c.rating_avg) if c.rating_avg is not None else None,
                rating_count=c.rating_count, completed_trips=c.completed_trips,
                last_login_at=u.last_login_at, created_at=c.created_at,
            )
        )  # fmt: skip
    return out


async def customer_page(
    session: AsyncSession,
    *,
    within: Select[Any] | None,
    owing: Select[Any] | None,
    status: str | None,
    q: str | None,
    registered_from: dt.datetime | None,
    registered_to: dt.datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[CustomerRow], int]:
    """Newest first. ``within`` limits to these customer ids (the admin's city scope);
    ``owing`` to customers with an unpaid balance."""
    query = select(Customer)
    if within is not None:
        query = query.where(Customer.user_id.in_(within))
    if owing is not None:
        query = query.where(Customer.user_id.in_(owing))
    if status is not None:
        query = query.where(Customer.status == status)
    if q:
        query = query.where(Customer.user_id.in_(user_search(q)))
    if registered_from is not None:
        query = query.where(Customer.created_at >= registered_from)
    if registered_to is not None:
        query = query.where(Customer.created_at < registered_to)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    page = await session.scalars(
        query.order_by(Customer.created_at.desc(), Customer.user_id).limit(limit).offset(offset)
    )
    return await _rows(session, list(page)), total


async def customer_row(session: AsyncSession, user_id: uuid.UUID) -> CustomerRow | None:
    customer = await session.get(Customer, user_id)
    return (await _rows(session, [customer]))[0] if customer else None


async def customer_counts(session: AsyncSession, within: Select[Any] | None) -> dict[str, int]:
    """Registered customers by status (dashboard); ``within`` as for ``customer_page``."""
    query = select(Customer.status, func.count()).group_by(Customer.status)
    if within is not None:
        query = query.where(Customer.user_id.in_(within))
    rows = await session.execute(query)
    return {status: count for status, count in rows.all()}


async def set_status(
    session: AsyncSession,
    *,
    admin_id: uuid.UUID,
    user_id: uuid.UUID,
    suspend: bool,
    reason: str,
    ip: str | None,
) -> None:
    """API-222/223 (the caller has checked permission and scope, and commits)."""
    customer = await session.get(Customer, user_id, with_for_update=True)
    if customer is None:
        raise AppError(404, "NOT_FOUND", "Not found")
    before, after = customer.status, "SUSPENDED" if suspend else "ACTIVE"
    if before == after:
        raise AppError(
            409,
            "INVALID_STATE_TRANSITION",
            "This is not possible at this stage",
            detail=f"The customer is already {before.lower()}.",
        )
    customer.status = after
    customer.suspended_reason = reason if suspend else None
    event = "suspended" if suspend else "reactivated"
    session.add(
        OutboxEvent(
            aggregate_type="customer",
            aggregate_id=user_id,
            event_type=f"customer.{event}",
            payload={"from_status": before, "to_status": after},
        )
    )
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN",
            actor_id=admin_id,
            action=f"customer.{event}",
            entity_type="customer",
            entity_id=str(user_id),
            before_state={"status": before},
            after_state={"status": after},
            reason=reason,
            ip_address=ip,
        ),
    )
