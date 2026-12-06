"""Support desk (API-310…314) under /v1/admin."""

import datetime as dt
import uuid
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response

from telalaki.core.deps import DbSession, client_ip
from telalaki.modules.admin.api import AdminPrincipal, require
from telalaki.modules.support import admin
from telalaki.modules.support.schemas import (
    AdminMessageIn,
    AdminTicketOut,
    AdminTicketsOut,
    IncidentOut,
    IncidentPatch,
    RatingModerationIn,
    TicketPatch,
)

router = APIRouter(prefix="/v1/admin", tags=["admin-support"])
View = Annotated[AdminPrincipal, Depends(require(admin.VIEW))]
Manage = Annotated[AdminPrincipal, Depends(require(admin.MANAGE))]
Incidents = Annotated[AdminPrincipal, Depends(require(admin.INCIDENTS))]
NO_STORE = {"Cache-Control": "no-store"}


@router.get("/support/tickets")
async def queue(
    principal: View,
    session: DbSession,
    response: Response,
    status: Annotated[str | None, Query(max_length=20)] = "open",
    priority: Annotated[Literal["LOW", "NORMAL", "HIGH", "URGENT"] | None, Query()] = None,
    ticket_type: Annotated[str | None, Query(max_length=20)] = None,
    view: Annotated[Literal["mine", "unassigned", "breaching"] | None, Query()] = None,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AdminTicketsOut:
    response.headers.update(NO_STORE)
    return await admin.queue(
        session, principal, status=status or None, priority=priority, ticket_type=ticket_type,
        view=view, cursor=cursor, limit=limit, now=dt.datetime.now(dt.UTC),
    )  # fmt: skip


@router.get("/support/tickets/{ticket_id}")
async def ticket(
    ticket_id: uuid.UUID, principal: View, session: DbSession, response: Response
) -> AdminTicketOut:
    response.headers.update(NO_STORE)
    return await admin.get(session, principal, ticket_id, dt.datetime.now(dt.UTC))


@router.patch("/support/tickets/{ticket_id}")
async def update_ticket(
    ticket_id: uuid.UUID, body: TicketPatch, principal: Manage, session: DbSession, request: Request
) -> AdminTicketOut:
    """Assign, prioritise and move through the DOC-15 §17 workflow."""
    return await admin.update(
        session, principal, ticket_id, body, dt.datetime.now(dt.UTC), client_ip(request)
    )


@router.post("/support/tickets/{ticket_id}/messages")
async def message(
    ticket_id: uuid.UUID,
    body: AdminMessageIn,
    principal: Manage,
    session: DbSession,
    request: Request,
) -> AdminTicketOut:
    """Reply to the user, or add an internal note (never shown to the user)."""
    return await admin.add_message(
        session, principal, ticket_id, body, dt.datetime.now(dt.UTC), client_ip(request)
    )


@router.get("/support/incidents/{incident_id}")
async def incident(
    incident_id: uuid.UUID, principal: Incidents, session: DbSession, response: Response
) -> IncidentOut:
    response.headers.update(NO_STORE)
    return await admin.get_incident(session, principal, incident_id)


@router.patch("/support/incidents/{incident_id}")
async def update_incident(
    incident_id: uuid.UUID,
    body: IncidentPatch,
    principal: Incidents,
    session: DbSession,
    request: Request,
) -> IncidentOut:
    return await admin.update_incident(
        session, principal, incident_id, body, dt.datetime.now(dt.UTC), client_ip(request)
    )


@router.patch("/ratings/{rating_id}")
async def moderate_rating(
    rating_id: uuid.UUID,
    body: RatingModerationIn,
    principal: Manage,
    session: DbSession,
    request: Request,
) -> dict[str, Any]:
    """Hide an abusive review; it leaves the ratee's average (API-314)."""
    return await admin.moderate_rating(session, principal, rating_id, body, client_ip(request))
