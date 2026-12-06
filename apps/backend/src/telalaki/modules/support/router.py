"""Support for customers and drivers (API-050…054, API-093)."""

import datetime as dt
import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Query, Response
from fastapi.responses import JSONResponse

from telalaki.core import idempotency
from telalaki.core.deps import DbSession
from telalaki.modules.drivers.api import current_trip_of
from telalaki.modules.identity.api import DriverPrincipal, PrincipalDep
from telalaki.modules.support import service
from telalaki.modules.support.schemas import (
    IncidentCreate,
    MessageIn,
    SosIn,
    TicketCreate,
    TicketOut,
    TicketsOut,
)

router = APIRouter(tags=["support"])
NO_STORE = {"Cache-Control": "no-store"}


@router.get("/support/tickets")
async def my_tickets(
    principal: PrincipalDep,
    session: DbSession,
    response: Response,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> TicketsOut:
    """Also open to suspended users: they appeal through a ticket (DOC-15 §19)."""
    response.headers.update(NO_STORE)
    return await service.list_tickets(
        session, principal.user_id, principal.app.value, cursor, limit
    )


@router.post("/support/tickets", status_code=201)
async def create_ticket(
    body: TicketCreate, principal: PrincipalDep, session: DbSession
) -> TicketOut:
    return await service.create(
        session, principal.user_id, principal.app.value, body, dt.datetime.now(dt.UTC)
    )


@router.get("/support/tickets/{ticket_id}")
async def ticket(
    ticket_id: uuid.UUID, principal: PrincipalDep, session: DbSession, response: Response
) -> TicketOut:
    response.headers.update(NO_STORE)
    return await service.detail(session, principal.user_id, ticket_id)


@router.post("/support/tickets/{ticket_id}/messages")
async def reply(
    ticket_id: uuid.UUID, body: MessageIn, principal: PrincipalDep, session: DbSession
) -> TicketOut:
    return await service.reply(session, principal.user_id, ticket_id, body, dt.datetime.now(dt.UTC))


@router.post("/trips/{trip_id}/incidents", status_code=201)
async def report_incident(
    trip_id: uuid.UUID, body: IncidentCreate, principal: PrincipalDep, session: DbSession
) -> TicketOut:
    """Damage, loss or safety on a trip, up to 72 h after delivery (API-050, FR-CUS-27)."""
    return await service.report_incident(
        session, principal.user_id, principal.app.value, trip_id, body, dt.datetime.now(dt.UTC)
    )


@router.post("/driver/sos", status_code=201, response_model=TicketOut, tags=["driver"])
async def sos(
    body: SosIn,
    principal: DriverPrincipal,
    session: DbSession,
    idempotency_key: Annotated[str | None, Header(alias="Idempotency-Key")] = None,
) -> JSONResponse:
    """Emergency alert with the current location (API-093, FR-DRV-22). Works for any
    signed-in driver, suspended or not."""
    key = idempotency.parse_key(idempotency_key)
    endpoint = "/v1/driver/sos"
    replay = await idempotency.claim(
        session, user_id=principal.user_id, endpoint=endpoint, key=key,
        body_hash=idempotency.request_hash(body.model_dump(mode="json")),
    )  # fmt: skip
    if replay is not None:
        await session.rollback()
        return JSONResponse(replay.body, status_code=replay.status, headers=NO_STORE)
    trip_id = await current_trip_of(session, principal.user_id)
    out = (
        await service.sos(session, principal.user_id, trip_id, body, dt.datetime.now(dt.UTC))
    ).model_dump(mode="json")
    await idempotency.store(
        session, user_id=principal.user_id, endpoint=endpoint, key=key, status=201, body=out
    )
    await session.commit()
    return JSONResponse(out, status_code=201, headers=NO_STORE)
