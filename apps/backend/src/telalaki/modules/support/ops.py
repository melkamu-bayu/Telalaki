"""Support figures for operations staff: open tickets, SOS alerts, a trip's or a user's
tickets (DOC-13 §4/§5/§8). Tickets without a trip count for every city."""

import datetime as dt
import uuid
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Select, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.support import rules
from telalaki.modules.support.models import Incident, SupportTicket


@dataclass(frozen=True)
class TicketRow:
    id: uuid.UUID
    reference: str
    trip_id: uuid.UUID | None
    requester_id: uuid.UUID
    requester_role: str
    ticket_type: str
    category: str
    priority: str
    status: str
    subject: str
    created_at: dt.datetime


def _row(t: SupportTicket) -> TicketRow:
    return TicketRow(
        t.id, t.reference, t.trip_id, t.requester_id, t.requester_role, t.ticket_type,
        t.category, t.priority, t.status, t.subject, t.created_at,
    )  # fmt: skip


def _in_scope(trips: Select[Any] | None) -> list[Any]:
    if trips is None:
        return []
    return [or_(SupportTicket.trip_id.is_(None), SupportTicket.trip_id.in_(trips))]


async def open_ticket_counts(session: AsyncSession, trips: Select[Any] | None) -> dict[str, int]:
    rows = await session.execute(
        select(SupportTicket.priority, func.count())
        .where(SupportTicket.status.in_(rules.OPEN_STATUSES), *_in_scope(trips))
        .group_by(SupportTicket.priority)
    )
    return dict(rows.all())


async def open_sos(session: AsyncSession, trips: Select[Any] | None) -> list[TicketRow]:
    rows = await session.scalars(
        select(SupportTicket)
        .where(
            SupportTicket.ticket_type == "SOS",
            SupportTicket.status.in_(rules.OPEN_STATUSES),
            *_in_scope(trips),
        )
        .order_by(SupportTicket.created_at)
    )
    return [_row(t) for t in rows]


async def tickets_of(
    session: AsyncSession,
    *,
    trip_id: uuid.UUID | None = None,
    requester_id: uuid.UUID | None = None,
    limit: int = 50,
) -> list[TicketRow]:
    query = select(SupportTicket)
    if trip_id is not None:
        query = query.where(SupportTicket.trip_id == trip_id)
    if requester_id is not None:
        query = query.where(SupportTicket.requester_id == requester_id)
    rows = await session.scalars(query.order_by(SupportTicket.created_at.desc()).limit(limit))
    return [_row(t) for t in rows]


async def open_incident_trip_ids(session: AsyncSession) -> list[uuid.UUID]:
    """Trips with an incident still open (their earnings are held, DOC-16 §10)."""
    rows = await session.scalars(
        select(Incident.trip_id)
        .where(Incident.closed_at.is_(None), Incident.trip_id.is_not(None))
        .distinct()
    )
    return [t for t in rows if t is not None]
