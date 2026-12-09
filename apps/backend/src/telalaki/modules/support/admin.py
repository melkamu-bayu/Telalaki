"""Support desk for agents (API-310…314, FR-ADM-SUP-01/02, DOC-15 §17/§18).

City-scoped agents see tickets about trips in their cities; tickets without a trip are
visible to every support agent. Every change is audited. A public reply notifies the user
(``ticket.replied``) and stops the first-response SLA clock.
"""

import base64
import datetime as dt
import json
import uuid
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.outbox import OutboxEvent
from telalaki.core.phone import mask_phone
from telalaki.modules.admin.api import AdminPrincipal
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.bookings.api import trip_parties
from telalaki.modules.identity.api import users_by_id
from telalaki.modules.ratings.api import set_hidden
from telalaki.modules.support import rules
from telalaki.modules.support.models import Incident, SupportTicket, TicketMessage
from telalaki.modules.support.schemas import (
    AdminMessageIn,
    AdminMessageOut,
    AdminTicketOut,
    AdminTicketsOut,
    IncidentOut,
    IncidentPatch,
    RatingModerationIn,
    TicketPatch,
)

VIEW, MANAGE, INCIDENTS = "support.view", "support.manage", "support.incidents"


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


def _conflict(code: str, title: str, detail: str | None = None) -> AppError:
    return AppError(409, code, title, detail=detail)


async def _visible(
    session: AsyncSession, principal: AdminPrincipal, permission: str, ticket: SupportTicket
) -> bool:
    if ticket.trip_id is None:
        return principal.allows(permission)
    trip = await trip_parties(session, ticket.trip_id)
    return trip is not None and principal.allows(permission, trip.city_id)


async def _load(
    session: AsyncSession,
    principal: AdminPrincipal,
    permission: str,
    ticket_id: uuid.UUID,
    lock: bool = False,
) -> SupportTicket:
    query = select(SupportTicket).where(SupportTicket.id == ticket_id)
    if lock:
        query = query.with_for_update()
    ticket = await session.scalar(query)
    if ticket is None or not await _visible(session, principal, permission, ticket):
        raise _not_found()
    return ticket


def _incident_out(i: Incident) -> IncidentOut:
    return IncidentOut(
        id=i.id, ticket_id=i.ticket_id, trip_id=i.trip_id, incident_type=i.incident_type,
        severity=i.severity, reported_by=i.reported_by, occurred_at=i.occurred_at,
        description=i.description, evidence_file_ids=list(i.evidence_file_ids),
        investigation_notes=i.investigation_notes, outcome=i.outcome,
        compensation_santim=i.compensation_santim, driver_action=i.driver_action,
        closed_at=i.closed_at, created_at=i.created_at,
    )  # fmt: skip


async def _out(
    session: AsyncSession, tickets: list[SupportTicket], now: dt.datetime, full: bool
) -> list[AdminTicketOut]:
    users = await users_by_id(session, list({t.requester_id for t in tickets}))
    out = []
    for t in tickets:
        trip = await trip_parties(session, t.trip_id) if t.trip_id else None
        user = users.get(t.requester_id)
        phone = user.phone_e164 if user else ""
        view = AdminTicketOut(
            id=t.id, reference=t.reference, requester_id=t.requester_id,
            requester_role=t.requester_role, requester_name=user.full_name if user else None,
            requester_phone=phone if full else mask_phone(phone),
            trip_id=t.trip_id, trip_reference=trip.reference if trip else None,
            ticket_type=t.ticket_type, category=t.category, priority=t.priority, status=t.status,
            subject=t.subject, assignee_id=t.assignee_id, sla_due_at=t.sla_due_at,
            sla_breached=t.sla_due_at is not None and t.sla_due_at < now,
            resolution_code=t.resolution_code, resolution_note=t.resolution_note,
            resolved_at=t.resolved_at, created_at=t.created_at, updated_at=t.updated_at,
        )  # fmt: skip
        if full:
            messages = await session.scalars(
                select(TicketMessage)
                .where(TicketMessage.ticket_id == t.id)
                .order_by(TicketMessage.created_at, TicketMessage.id)
            )
            view.messages = [
                AdminMessageOut(
                    id=m.id,
                    author_type=m.author_type,
                    author_id=m.author_id,
                    body=m.body,
                    is_internal=m.is_internal,
                    attachment_file_ids=list(m.attachment_file_ids),
                    created_at=m.created_at,
                )
                for m in messages
            ]
            incident = await session.scalar(select(Incident).where(Incident.ticket_id == t.id))
            view.incident = _incident_out(incident) if incident else None
        out.append(view)
    return out


async def queue(
    session: AsyncSession,
    principal: AdminPrincipal,
    *,
    status: str | None,
    priority: str | None,
    ticket_type: str | None,
    view: str | None,
    cursor: str | None,
    limit: int,
    now: dt.datetime,
) -> AdminTicketsOut:
    """Newest first; ``view`` is ``mine``, ``unassigned`` or ``breaching`` (AS-26)."""
    query = select(SupportTicket)
    if status == "open":
        query = query.where(SupportTicket.status.in_(rules.OPEN_STATUSES))
    elif status:
        query = query.where(SupportTicket.status == status)
    if priority:
        query = query.where(SupportTicket.priority == priority)
    if ticket_type:
        query = query.where(SupportTicket.ticket_type == ticket_type)
    if view == "mine":
        query = query.where(SupportTicket.assignee_id == principal.admin_id)
    elif view == "unassigned":
        query = query.where(SupportTicket.assignee_id.is_(None))
    elif view == "breaching":
        query = query.where(
            SupportTicket.sla_due_at < now, SupportTicket.status.in_(rules.OPEN_STATUSES)
        )
    if cursor:
        try:
            at, tid = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
            before = (dt.datetime.fromisoformat(at), uuid.UUID(tid))
        except (ValueError, TypeError) as exc:
            raise AppError(422, "VALIDATION_ERROR", "Validation error") from exc
        query = query.where(
            func.row(SupportTicket.created_at, SupportTicket.id) < func.row(*before)
        )
    query = query.order_by(SupportTicket.created_at.desc(), SupportTicket.id.desc())
    visible: list[SupportTicket] = []
    # Scope is checked per ticket (trip city); fetch in chunks until the page is full.
    for row in await session.scalars(query.limit(limit * 5 + 1)):
        if await _visible(session, principal, VIEW, row):
            visible.append(row)
            if len(visible) > limit:
                break
    page = visible[:limit]
    more = len(visible) > limit
    next_cursor = None
    if more and page:
        raw = json.dumps([page[-1].created_at.isoformat(), str(page[-1].id)]).encode()
        next_cursor = base64.urlsafe_b64encode(raw).decode().rstrip("=")
    return AdminTicketsOut(
        items=await _out(session, page, now, full=False), next_cursor=next_cursor
    )


async def get(
    session: AsyncSession, principal: AdminPrincipal, ticket_id: uuid.UUID, now: dt.datetime
) -> AdminTicketOut:
    ticket = await _load(session, principal, VIEW, ticket_id)
    return (await _out(session, [ticket], now, full=True))[0]


def _state(t: SupportTicket) -> dict[str, Any]:
    return {
        "status": t.status, "priority": t.priority,
        "assignee_id": str(t.assignee_id) if t.assignee_id else None,
        "resolution_code": t.resolution_code,
    }  # fmt: skip


async def update(
    session: AsyncSession,
    principal: AdminPrincipal,
    ticket_id: uuid.UUID,
    body: TicketPatch,
    now: dt.datetime,
    ip: str | None,
) -> AdminTicketOut:
    t = await _load(session, principal, MANAGE, ticket_id, lock=True)
    before = _state(t)
    if body.unassign:
        t.assignee_id = None
    elif body.assignee_id is not None:
        t.assignee_id = body.assignee_id
        if t.status in ("OPEN", "REOPENED") and body.status is None:
            t.status = "IN_PROGRESS"  # agent assigned (DOC-15 §17)
    if body.priority is not None and body.priority != t.priority:
        t.priority = body.priority
        if t.sla_due_at is not None:
            t.sla_due_at = rules.sla_due(body.priority, t.created_at)
    if body.status is not None and body.status != t.status:
        if not rules.can_move(t.status, body.status):
            raise _conflict(
                "INVALID_STATE_TRANSITION", "This is not possible at this stage",
                f"{t.status} cannot move to {body.status}.",
            )  # fmt: skip
        if body.status == "RESOLVED":
            if body.resolution_code not in rules.RESOLUTION_CODES:
                raise AppError(
                    422, "VALIDATION_ERROR", "Validation error",
                    errors=[{"field": "resolution_code", "code": "required",
                             "message": "Choose: " + ", ".join(sorted(rules.RESOLUTION_CODES))}],
                )  # fmt: skip
            t.resolution_code = body.resolution_code
            t.resolution_note = body.resolution_note
            t.resolved_at = now
        t.status = body.status
    t.updated_at = now
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN", actor_id=principal.admin_id, action="ticket.updated",
            entity_type="support_ticket", entity_id=str(t.id), before_state=before,
            after_state=_state(t), reason=body.resolution_note, ip_address=ip,
        ),
    )  # fmt: skip
    await session.commit()
    return await get(session, principal, t.id, now)


async def add_message(
    session: AsyncSession,
    principal: AdminPrincipal,
    ticket_id: uuid.UUID,
    body: AdminMessageIn,
    now: dt.datetime,
    ip: str | None,
) -> AdminTicketOut:
    t = await _load(session, principal, MANAGE, ticket_id, lock=True)
    if t.status == "CLOSED":
        raise _conflict("TICKET_CLOSED", "This ticket is closed")
    session.add(
        TicketMessage(
            ticket_id=t.id, author_type="ADMIN", author_id=principal.admin_id, body=body.body,
            is_internal=body.is_internal,
        )
    )  # fmt: skip
    if not body.is_internal:
        t.sla_due_at = None  # first response given
        if t.status in ("OPEN", "REOPENED"):
            t.status = "IN_PROGRESS"
        if t.assignee_id is None:
            t.assignee_id = principal.admin_id
        session.add(
            OutboxEvent(
                aggregate_type="ticket", aggregate_id=t.id, event_type="ticket.replied",
                payload={"reference": t.reference, "requester_id": str(t.requester_id),
                         "requester_role": t.requester_role},
            )
        )  # fmt: skip
    t.updated_at = now
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN", actor_id=principal.admin_id,
            action="ticket.note_added" if body.is_internal else "ticket.replied",
            entity_type="support_ticket", entity_id=str(t.id), ip_address=ip,
        ),
    )  # fmt: skip
    await session.commit()
    return await get(session, principal, t.id, now)


async def update_incident(
    session: AsyncSession,
    principal: AdminPrincipal,
    incident_id: uuid.UUID,
    body: IncidentPatch,
    now: dt.datetime,
    ip: str | None,
) -> IncidentOut:
    """Investigation, outcome, compensation decision and driver action (DOC-15 §18). The
    compensation is recorded here; paying it is a refund or adjustment in finance."""
    incident = await session.get(Incident, incident_id, with_for_update=True)
    if incident is None:
        raise _not_found()
    ticket = await _load(session, principal, INCIDENTS, incident.ticket_id)
    if incident.closed_at is not None:
        raise _conflict("INCIDENT_CLOSED", "This incident is closed")
    before = _incident_out(incident).model_dump(mode="json")
    for field in ("investigation_notes", "outcome", "compensation_santim", "driver_action"):
        value = getattr(body, field)
        if value is not None:
            setattr(incident, field, value)
    if body.close:
        if incident.outcome is None:
            raise AppError(
                422, "VALIDATION_ERROR", "Validation error",
                errors=[
                    {"field": "outcome", "code": "required", "message": "Record the outcome first."}
                ],
            )  # fmt: skip
        incident.closed_at = now
    ticket.updated_at = now
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN", actor_id=principal.admin_id,
            action="incident.closed" if body.close else "incident.updated",
            entity_type="incident", entity_id=str(incident.id), before_state=before,
            after_state=_incident_out(incident).model_dump(mode="json"), ip_address=ip,
        ),
    )  # fmt: skip
    await session.commit()
    return _incident_out(incident)


async def get_incident(
    session: AsyncSession, principal: AdminPrincipal, incident_id: uuid.UUID
) -> IncidentOut:
    incident = await session.get(Incident, incident_id)
    if incident is None:
        raise _not_found()
    await _load(session, principal, INCIDENTS, incident.ticket_id)
    return _incident_out(incident)


async def moderate_rating(
    session: AsyncSession,
    principal: AdminPrincipal,
    rating_id: uuid.UUID,
    body: RatingModerationIn,
    ip: str | None,
) -> dict[str, Any]:
    row = await set_hidden(session, rating_id, body.is_hidden)
    if row is None:
        raise _not_found()
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN", actor_id=principal.admin_id,
            action="rating.hidden" if body.is_hidden else "rating.restored",
            entity_type="rating", entity_id=str(rating_id), reason=body.reason, ip_address=ip,
        ),
    )  # fmt: skip
    await session.commit()
    return {"id": str(row.id), "is_hidden": row.is_hidden}
