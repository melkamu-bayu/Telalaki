"""Staff look-ups of users (admin search and lists)."""

import uuid
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.phone import InvalidPhoneError, normalize_et_mobile
from telalaki.modules.identity.models import User


def user_search(q: str) -> Select[Any]:
    """Ids of users whose phone is ``q`` (any Ethiopian mobile spelling) or whose name
    contains it."""
    try:
        return select(User.id).where(User.phone_e164 == normalize_et_mobile(q))
    except InvalidPhoneError:
        return select(User.id).where(User.full_name.icontains(q.strip(), autoescape=True))


async def users_by_id(session: AsyncSession, ids: list[uuid.UUID]) -> dict[uuid.UUID, User]:
    if not ids:
        return {}
    return {u.id: u for u in await session.scalars(select(User).where(User.id.in_(ids)))}
