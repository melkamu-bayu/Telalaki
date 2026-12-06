"""In-app notification inbox (API-024…026, DS-28, FR-SYS-06)."""

import base64
import datetime as dt
import json
import uuid
from typing import Annotated

from fastapi import APIRouter, Query, Response

from telalaki.core.deps import DbSession
from telalaki.core.errors import AppError
from telalaki.modules.identity.api import PrincipalDep
from telalaki.modules.notifications import service
from telalaki.modules.notifications.schemas import InboxOut, NotificationOut, ReadOut

router = APIRouter(tags=["notifications"])
NO_STORE = {"Cache-Control": "no-store"}


def _decode(cursor: str) -> tuple[dt.datetime, uuid.UUID]:
    try:
        at, row = json.loads(base64.urlsafe_b64decode(cursor + "=" * (-len(cursor) % 4)))
        return dt.datetime.fromisoformat(at), uuid.UUID(row)
    except (ValueError, TypeError) as exc:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Validation error",
            errors=[
                {"field": "cursor", "code": "invalid", "message": "Start from the first page."}
            ],
        ) from exc


def _encode(at: dt.datetime, row: uuid.UUID) -> str:
    raw = json.dumps([at.isoformat(), str(row)]).encode()
    return base64.urlsafe_b64encode(raw).decode().rstrip("=")


@router.get("/notifications")
async def inbox(
    principal: PrincipalDep,
    session: DbSession,
    response: Response,
    cursor: Annotated[str | None, Query(max_length=200)] = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
) -> InboxOut:
    """Newest first, for the app the user is signed in to; suspended users still see it."""
    response.headers.update(NO_STORE)
    rows, unread = await service.inbox(
        session, principal.user_id, principal.app.value, _decode(cursor) if cursor else None, limit
    )
    page = rows[:limit]
    return InboxOut(
        items=[
            NotificationOut(
                id=n.id,
                event_code=n.event_code,
                title=n.title,
                body=n.body,
                data={k: v for k, v in n.data.items() if k != "app"},
                read=n.read_at is not None,
                created_at=n.created_at,
            )
            for n in page
        ],
        unread_count=unread,
        next_cursor=_encode(page[-1].created_at, page[-1].id) if len(rows) > limit else None,
    )


@router.post("/notifications/{notification_id}/read")
async def read_one(
    notification_id: uuid.UUID, principal: PrincipalDep, session: DbSession
) -> ReadOut:
    app = principal.app.value
    if not await service.owns(session, principal.user_id, app, notification_id):
        raise AppError(404, "NOT_FOUND", "Not found")
    updated = await service.mark_read(
        session, principal.user_id, app, notification_id, dt.datetime.now(dt.UTC)
    )
    return ReadOut(updated=updated)


@router.post("/notifications/read-all")
async def read_all(principal: PrincipalDep, session: DbSession) -> ReadOut:
    updated = await service.mark_read(
        session, principal.user_id, principal.app.value, None, dt.datetime.now(dt.UTC)
    )
    return ReadOut(updated=updated)
