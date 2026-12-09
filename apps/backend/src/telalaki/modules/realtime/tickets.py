"""One-time WebSocket tickets (API-013, DOC-10 §11): valid 60 s, single use.

Browsers and mobile WebSocket clients cannot send an Authorization header, so the app
exchanges its access token for a short ticket that goes in the connection URL. Only the
ticket's hash is kept in Redis; redeeming deletes it.
"""

import json
import uuid
from dataclasses import dataclass

from redis.asyncio import Redis

from telalaki.core.security.tokens import hash_token, new_token
from telalaki.modules.identity.api import Principal

TICKET_TTL_S = 60


@dataclass(frozen=True)
class TicketClaims:
    user_id: uuid.UUID
    session_id: uuid.UUID
    app: str


def _key(ticket: str) -> str:
    return f"ws:ticket:{hash_token(ticket)}"


async def issue(redis: Redis, principal: Principal) -> str:
    ticket = new_token()
    claims = {
        "user_id": str(principal.user_id),
        "session_id": str(principal.session_id),
        "app": principal.app.value,
    }
    await redis.set(_key(ticket), json.dumps(claims), ex=TICKET_TTL_S)
    return ticket


async def redeem(redis: Redis, ticket: str) -> TicketClaims | None:
    if not 20 <= len(ticket) <= 100:
        return None
    raw = await redis.getdel(_key(ticket))
    if raw is None:
        return None
    data = json.loads(raw)
    return TicketClaims(uuid.UUID(data["user_id"]), uuid.UUID(data["session_id"]), data["app"])
