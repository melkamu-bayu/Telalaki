"""Support for customers and drivers (API-050…054, API-093; FR-CUS-26/27, FR-DRV-22).

Users see their own tickets and only the messages meant for them (never internal notes).
Linking a trip requires being its customer or driver. Incidents can be reported during a
trip and up to 72 h after delivery; an SOS opens an URGENT ticket with the driver's
location and raises ``support.sos`` for operations.
"""

import base64
import datetime as dt
import json
import uuid

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.outbox import OutboxEvent
from telalaki.modules.bookings.api import ACTIVE_STATUSES, TripParties, trip_parties
from telalaki.modules.media.api import attach_file
from telalaki.modules.support import rules
from telalaki.modules.support.models import Incident, SupportTicket, TicketMessage
from telalaki.modules.support.schemas import (
    IncidentCreate,
    MessageIn,
    MessageOut,
    SosIn,
    TicketCreate,
    TicketOut,
    TicketsOut,
    TicketSummaryOut,
)

ATTACHMENT = frozenset({"TICKET_ATTACHMENT"})


def not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


def ticket_closed() -> AppError:
    return AppError(409, "TICKET_CLOSED", "This ticket is closed", detail="Open a new ticket.")


def incident_window_closed() -> AppError:
    return AppError(
        409,
        "INCIDENT_WINDOW_CLOSED",
        "Too late to report an incident in the app",
        detail="Incidents can be reported up to 72 hours after delivery. Contact support.",
    )


def _validation(field: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": "invalid", "message": message}],
    )


async def _reference(session: AsyncSession) -> str:
    seq = await session.scalar(text("SELECT nextval('ticket_reference_seq')"))
    return f"TK-{int(seq or 0):06d}"


async def _own_trip(
    session: AsyncSession, trip_id: uuid.UUID, user_id: uuid.UUID, field: str = "trip_id"
) -> TripParties:
    trip = await trip_parties(session, trip_id)
    if trip is None or user_id not in (trip.customer_id, trip.driver_id):
        raise _validation(field, "Choose one of your trips.")
    return trip


async def _attach(
    session: AsyncSession, owner: uuid.UUID, file_ids: list[uuid.UUID], field: str
) -> list[uuid.UUID]:
    if len(set(file_ids)) != len(file_ids):
        raise _validation(field, "Each file only once.")
    for i, file_id in enumerate(file_ids):
        await attach_file(
            session, file_id=file_id, owner_id=owner, purposes=ATTACHMENT, field=f"{field}[{i}]"
        )
    return file_ids


async def open_ticket(
    session: AsyncSession,
    *,
    requester_id: uuid.UUID,
    requester_role: str,
    ticket_type: str,
    subject: str,
    body: str,
    now: dt.datetime,
    trip: TripParties | None = None,
    category: str | None = None,
    priority: str | None = None,
    author_type: str = "USER",
    attachments: list[uuid.UUID] | None = None,
) -> SupportTicket:
    """Create a ticket with its first message (the caller commits). Also used by other
    modules for system tickets, e.g. a cash amount that differs from the fare."""
    priority = priority or rules.default_priority(
        ticket_type, trip is not None and trip.status in ACTIVE_STATUSES
    )
    ticket = SupportTicket(
        reference=await _reference(session),
        requester_id=requester_id,
        requester_role=requester_role,
        trip_id=trip.id if trip else None,
        ticket_type=ticket_type,
        category=category or ticket_type.lower(),
        priority=priority,
        status="OPEN",
        subject=subject,
        sla_due_at=rules.sla_due(priority, now),
    )
    session.add(ticket)
    await session.flush()
    session.add(
        TicketMessage(
            ticket_id=ticket.id,
            author_type=author_type,
            author_id=requester_id if author_type == "USER" else None,
            body=body,
            attachment_file_ids=attachments or [],
        )
    )
    return ticket


async def create(
    session: AsyncSession, user_id: uuid.UUID, role: str, body: TicketCreate, now: dt.datetime
) -> TicketOut:
    trip = await _own_trip(session, body.trip_id, user_id) if body.trip_id else None
    files = await _attach(session, user_id, body.attachment_file_ids, "attachment_file_ids")
    ticket = await open_ticket(
        session,
        requester_id=user_id,
        requester_role=role,
        ticket_type=body.ticket_type,
        subject=body.subject,
        body=body.body,
        now=now,
        trip=trip,
        category=body.category,
        attachments=files,
    )
    await session.commit()
    return await detail(session, user_id, ticket.id)


def _summary(t: SupportTicket) -> TicketSummaryOut:
    return TicketSummaryOut(
        id=t.id,
        reference=t.reference,
        ticket_type=t.ticket_type,
        subject=t.subject,
        status=t.status,
        trip_id=t.trip_id,
        created_at=t.created_at,
        updated_at=t.updated_at,
    )


async def list_tickets(
    session: AsyncSession, user_id: uuid.UUID, role: str, cursor: str | None, limit: int
) -> TicketsOut:
    query = (
        select(SupportTicket)
        .where(SupportTicket.requester_id == user_id, SupportTicket.requester_role == role)
        .order_by(SupportTicket.created_at.desc(), SupportTicket.id.desc())
        .limit(limit + 1)
    )
    if cursor:
        try:
            at, tid = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
            before = (dt.datetime.fromisoformat(at), uuid.UUID(tid))
        except (ValueError, TypeError) as exc:
            raise _validation("cursor", "Start from the first page.") from exc
        query = query.where(
            func.row(SupportTicket.created_at, SupportTicket.id) < func.row(*before)
        )
    rows = list(await session.scalars(query))
    page = rows[:limit]
    next_cursor = None
    if len(rows) > limit:
        raw = json.dumps([page[-1].created_at.isoformat(), str(page[-1].id)]).encode()
        next_cursor = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return TicketsOut(items=[_summary(t) for t in page], next_cursor=next_cursor)


async def _own(session: AsyncSession, user_id: uuid.UUID, ticket_id: uuid.UUID) -> SupportTicket:
    ticket = await session.scalar(
        select(SupportTicket).where(
            SupportTicket.id == ticket_id, SupportTicket.requester_id == user_id
        )
    )
    if ticket is None:
        raise not_found()
    return ticket


def _can_reply(t: SupportTicket, now: dt.datetime) -> bool:
    if t.status == "CLOSED":
        return False
    if t.status == "RESOLVED":  # the user may disagree within 3 days (DOC-15 §17)
        return t.resolved_at is not None and now - t.resolved_at <= rules.RESOLVED_CLOSES_AFTER
    return True


async def detail(session: AsyncSession, user_id: uuid.UUID, ticket_id: uuid.UUID) -> TicketOut:
    t = await _own(session, user_id, ticket_id)
    messages = await session.scalars(
        select(TicketMessage)
        .where(TicketMessage.ticket_id == t.id, TicketMessage.is_internal.is_(False))
        .order_by(TicketMessage.created_at, TicketMessage.id)
    )
    return TicketOut(
        **_summary(t).model_dump(),
        category=t.category,
        priority=t.priority,
        resolution_code=t.resolution_code,
        resolution_note=t.resolution_note,
        can_reply=_can_reply(t, dt.datetime.now(dt.UTC)),
        messages=[
            MessageOut(
                id=m.id,
                author=(
                    "ME"
                    if m.author_type == "USER"
                    else "SUPPORT"
                    if m.author_type == "ADMIN"
                    else "SYSTEM"
                ),
                body=m.body,
                attachment_file_ids=list(m.attachment_file_ids),
                created_at=m.created_at,
            )
            for m in messages
        ],
    )


async def reply(
    session: AsyncSession,
    user_id: uuid.UUID,
    ticket_id: uuid.UUID,
    body: MessageIn,
    now: dt.datetime,
) -> TicketOut:
    t = await session.scalar(
        select(SupportTicket)
        .where(SupportTicket.id == ticket_id, SupportTicket.requester_id == user_id)
        .with_for_update()
    )
    if t is None:
        raise not_found()
    if not _can_reply(t, now):
        raise ticket_closed()
    files = await _attach(session, user_id, body.attachment_file_ids, "attachment_file_ids")
    session.add(
        TicketMessage(
            ticket_id=t.id, author_type="USER", author_id=user_id, body=body.body,
            attachment_file_ids=files,
        )
    )  # fmt: skip
    if t.status == "WAITING_ON_USER":
        t.status = "IN_PROGRESS"
    elif t.status == "RESOLVED":
        t.status = "REOPENED"
    t.updated_at = now
    await session.commit()
    return await detail(session, user_id, t.id)


async def report_incident(
    session: AsyncSession,
    user_id: uuid.UUID,
    role: str,
    trip_id: uuid.UUID,
    body: IncidentCreate,
    now: dt.datetime,
) -> TicketOut:
    """FR-CUS-27: during the trip or up to 72 h after delivery. CRITICAL incidents are
    URGENT tickets and raise ``support.sos`` so operations call at once (DOC-15 §18)."""
    trip = await trip_parties(session, trip_id)
    if trip is None or user_id not in (trip.customer_id, trip.driver_id):
        raise not_found()
    if trip.status in ("SEARCHING", "CANCELLED", "NO_DRIVER_FOUND"):
        raise incident_window_closed()
    if trip.delivered_at is not None and now - trip.delivered_at > rules.INCIDENT_WINDOW:
        raise incident_window_closed()
    files = await _attach(session, user_id, body.evidence_file_ids, "evidence_file_ids")
    priority = rules.SEVERITY_PRIORITY[body.severity]
    ticket = await open_ticket(
        session,
        requester_id=user_id,
        requester_role=role,
        ticket_type="DISPUTE"
        if body.incident_type in ("CARGO_DAMAGE", "CARGO_LOSS")
        else "COMPLAINT",
        subject=f"Incident on {trip.reference}: {body.incident_type.replace('_', ' ').lower()}",
        body=body.description,
        now=now,
        trip=trip,
        category=body.incident_type.lower(),
        priority=priority,
        attachments=files,
    )
    loc = body.location
    session.add(
        Incident(
            ticket_id=ticket.id,
            trip_id=trip.id,
            incident_type=body.incident_type,
            severity=body.severity,
            reported_by=role,
            occurred_at=body.occurred_at,
            location=f"SRID=4326;POINT({loc.lng!r} {loc.lat!r})" if loc else None,
            description=body.description,
            evidence_file_ids=files,
        )
    )
    if body.severity == "CRITICAL":
        _alert(session, ticket, user_id, loc.lat if loc else None, loc.lng if loc else None)
    await session.commit()
    return await detail(session, user_id, ticket.id)


def _alert(
    session: AsyncSession,
    ticket: SupportTicket,
    user_id: uuid.UUID,
    lat: float | None,
    lng: float | None,
) -> None:
    session.add(
        OutboxEvent(
            aggregate_type="ticket",
            aggregate_id=ticket.id,
            event_type="support.sos",
            payload={
                "reference": ticket.reference,
                "user_id": str(user_id),
                "trip_id": str(ticket.trip_id) if ticket.trip_id else None,
                "lat": lat,
                "lng": lng,
            },
        )
    )


async def sos(
    session: AsyncSession,
    driver_id: uuid.UUID,
    active_trip_id: uuid.UUID | None,
    body: SosIn,
    now: dt.datetime,
) -> TicketOut:
    """API-093 / X17: URGENT ticket with the location; operations call back within 5 min."""
    trip = await trip_parties(session, active_trip_id) if active_trip_id else None
    where = f"{body.location.lat:.6f}, {body.location.lng:.6f}"
    accuracy = f" (±{body.location.accuracy_m:.0f} m)" if body.location.accuracy_m else ""
    text_body = f"SOS from the driver at {where}{accuracy}." + (
        f"\n{body.note}" if body.note else ""
    )
    ticket = await open_ticket(
        session,
        requester_id=driver_id,
        requester_role="DRIVER",
        ticket_type="SOS",
        subject="SOS" + (f" on {trip.reference}" if trip else ""),
        body=text_body,
        now=now,
        trip=trip,
        category="sos",
        priority="URGENT",
        author_type="SYSTEM",
    )
    _alert(session, ticket, driver_id, body.location.lat, body.location.lng)
    return await _committed_detail(session, driver_id, ticket.id)


async def _committed_detail(
    session: AsyncSession, user_id: uuid.UUID, ticket_id: uuid.UUID
) -> TicketOut:
    await session.flush()
    return await detail(session, user_id, ticket_id)


async def auto_close(session: AsyncSession, now: dt.datetime) -> int:
    """DOC-15 §17: no reply for 7 days while waiting on the user, or 3 days after
    resolution, closes the ticket."""
    rows = list(
        await session.scalars(
            select(SupportTicket)
            .where(
                (
                    (SupportTicket.status == "WAITING_ON_USER")
                    & (SupportTicket.updated_at < now - rules.WAITING_CLOSES_AFTER)
                )
                | (
                    (SupportTicket.status == "RESOLVED")
                    & (SupportTicket.resolved_at < now - rules.RESOLVED_CLOSES_AFTER)
                )
            )
            .with_for_update(skip_locked=True)
        )
    )
    for t in rows:
        session.add(
            TicketMessage(
                ticket_id=t.id, author_type="SYSTEM", body="Closed automatically.", is_internal=True
            )
        )
        t.status = "CLOSED"
        t.updated_at = now
    await session.commit()
    return len(rows)
