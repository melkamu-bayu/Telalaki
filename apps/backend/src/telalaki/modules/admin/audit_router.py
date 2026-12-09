"""Audit log viewer under /v1/admin (API-320, FR-ADM-AUD-01, FR-SYS-09).

Read-only: the log is append-only and hash-chained. Entries are not tied to a city, so the
viewer needs an ``audit.view`` grant for all cities.
"""

import datetime as dt
import uuid
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response
from pydantic import BaseModel

from telalaki.core.deps import DbSession
from telalaki.modules.admin import errors
from telalaki.modules.admin.deps import require
from telalaki.modules.admin.service import AdminPrincipal
from telalaki.modules.audit.api import AuditQuery, AuditRow, search

router = APIRouter(prefix="/v1/admin", tags=["admin-audit"])
AuditView = Annotated[AdminPrincipal, Depends(require("audit.view"))]


class AuditLogsOut(BaseModel):
    items: list[AuditRow]
    next_before_id: int | None


@router.get("/audit-logs")
async def audit_logs(
    principal: AuditView,
    session: DbSession,
    response: Response,
    actor_type: Literal["ADMIN", "CUSTOMER", "DRIVER", "SYSTEM"] | None = None,
    actor_id: uuid.UUID | None = None,
    action: Annotated[str | None, Query(pattern=r"^[a-z_]+(\.[a-z_]+)*\.?$", max_length=80)] = None,
    entity_type: Annotated[str | None, Query(pattern=r"^[a-z_]{2,40}$")] = None,
    entity_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    occurred_from: dt.datetime | None = None,
    occurred_to: dt.datetime | None = None,
    before_id: Annotated[int | None, Query(ge=1)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> AuditLogsOut:
    """Newest first. ``action`` is exact (``trip.cancel``) or a prefix ending in a dot
    (``customer.``). Page with ``before_id``."""
    if principal.permissions.get("audit.view") is not None:
        raise errors.forbidden()  # a city-scoped grant cannot be applied to the log
    response.headers["Cache-Control"] = "no-store"
    query = AuditQuery(
        actor_type=actor_type, actor_id=actor_id, action=action, entity_type=entity_type,
        entity_id=entity_id, occurred_from=occurred_from, occurred_to=occurred_to,
    )  # fmt: skip
    rows = await search(session, query, before_id=before_id, limit=limit + 1)
    page = rows[:limit]
    return AuditLogsOut(
        items=page, next_before_id=page[-1].id if len(rows) > limit and page else None
    )
