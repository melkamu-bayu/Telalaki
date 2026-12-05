"""Profile status lookup, provided by the customers and drivers modules.

identity must not read their tables; the API entrypoint wires an implementation of
:class:`ProfileDirectory` into ``app.state.profile_directory``.
"""

import uuid
from dataclasses import dataclass
from typing import Protocol

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.security.jwt import App

PROFILE_REQUIRED = "PROFILE_REQUIRED"


@dataclass(frozen=True)
class ProfileState:
    profile_status: str  # PROFILE_REQUIRED, COMPLETE, DRIVER_<status>
    roles: tuple[str, ...]


class ProfileDirectory(Protocol):
    async def state(self, session: AsyncSession, user_id: uuid.UUID, app: App) -> ProfileState: ...
