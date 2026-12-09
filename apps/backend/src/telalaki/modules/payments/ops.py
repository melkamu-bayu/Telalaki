"""Payments for operations staff: a trip's or a customer's payments and recent failures
(DOC-13 §4/§5/§8)."""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.payments.models import Payment


@dataclass(frozen=True)
class PaymentRow:
    id: uuid.UUID
    purpose: str
    trip_id: uuid.UUID | None
    payer_user_id: uuid.UUID
    method: str
    amount_santim: int
    status: str
    failure_code: str | None
    succeeded_at: dt.datetime | None
    created_at: dt.datetime


def _row(p: Payment) -> PaymentRow:
    return PaymentRow(
        p.id, p.purpose, p.trip_id, p.payer_user_id, p.method, p.amount_santim, p.status,
        p.failure_code, p.succeeded_at, p.created_at,
    )  # fmt: skip


async def payments_of(
    session: AsyncSession,
    *,
    trip_id: uuid.UUID | None = None,
    payer_id: uuid.UUID | None = None,
    limit: int = 50,
) -> list[PaymentRow]:
    query = select(Payment)
    if trip_id is not None:
        query = query.where(Payment.trip_id == trip_id)
    if payer_id is not None:
        query = query.where(Payment.payer_user_id == payer_id)
    rows = await session.scalars(query.order_by(Payment.created_at.desc()).limit(limit))
    return [_row(p) for p in rows]


async def payment_page(
    session: AsyncSession,
    *,
    method: str | None,
    status: str | None,
    purpose: str | None,
    trip_id: uuid.UUID | None,
    created_from: dt.datetime | None,
    created_to: dt.datetime | None,
    limit: int,
    offset: int,
) -> tuple[list[PaymentRow], int]:
    """API-270: newest first."""
    query = select(Payment)
    for column, value in (
        (Payment.method, method), (Payment.status, status), (Payment.purpose, purpose),
        (Payment.trip_id, trip_id),
    ):  # fmt: skip
        if value is not None:
            query = query.where(column == value)
    if created_from is not None:
        query = query.where(Payment.created_at >= created_from)
    if created_to is not None:
        query = query.where(Payment.created_at < created_to)
    total = await session.scalar(select(func.count()).select_from(query.subquery())) or 0
    rows = await session.scalars(
        query.order_by(Payment.created_at.desc(), Payment.id).limit(limit).offset(offset)
    )
    return [_row(p) for p in rows], total


async def payment_row(session: AsyncSession, payment_id: uuid.UUID) -> PaymentRow | None:
    p = await session.get(Payment, payment_id)
    return _row(p) if p else None


async def failed_payments(
    session: AsyncSession, since: dt.datetime, trips: Select[Any] | None
) -> list[PaymentRow]:
    query = select(Payment).where(Payment.status == "FAILED", Payment.updated_at >= since)
    if trips is not None:
        query = query.where(Payment.trip_id.in_(trips))
    rows = await session.scalars(query.order_by(Payment.updated_at.desc()).limit(100))
    return [_row(p) for p in rows]
