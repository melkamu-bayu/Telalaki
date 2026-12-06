"""WebSocket ticket (API-013) under /v1."""

from fastapi import APIRouter, Response
from pydantic import BaseModel

from telalaki.core.deps import RedisDep, SettingsDep
from telalaki.modules.identity.api import PrincipalDep
from telalaki.modules.realtime.tickets import TICKET_TTL_S, issue

router = APIRouter(tags=["realtime"])


class TicketOut(BaseModel):
    ticket: str
    expires_in: int
    url: str  # where to connect, with ?ticket=


@router.post("/ws/ticket", status_code=201)
async def ws_ticket(
    principal: PrincipalDep, redis: RedisDep, settings: SettingsDep, response: Response
) -> TicketOut:
    """A one-time ticket for the WebSocket connection; valid 60 s (DOC-10 §11)."""
    response.headers["Cache-Control"] = "no-store"
    ticket = await issue(redis, principal)
    return TicketOut(ticket=ticket, expires_in=TICKET_TTL_S, url=settings.realtime_public_url)
