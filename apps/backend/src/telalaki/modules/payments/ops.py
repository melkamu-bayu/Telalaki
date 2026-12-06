"""Payments for operations staff: a trip's or a customer's payments and recent failures
(DOC-13 §4/§5/§8)."""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, select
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


async def failed_payments(
    session: AsyncSession, since: dt.datetime, trips: Select[Any] | None
) -> list[PaymentRow]:
    query = select(Payment).where(Payment.status == "FAILED", Payment.updated_at >= since)
    if trips is not None:
        query = query.where(Payment.trip_id.in_(trips))
    rows = await session.scalars(query.order_by(Payment.updated_at.desc()).limit(100))
    return [_row(p) for p in rows]
