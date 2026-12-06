"""Wires the customers and drivers modules into identity's ProfileDirectory."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.security.jwt import App
from telalaki.modules.customers.api import customer_profile_state
from telalaki.modules.drivers.api import driver_profile_state, name_locked
from telalaki.modules.identity.api import ProfileState
from telalaki.modules.media.api import attach_file, release_file


class ModuleProfileDirectory:
    async def state(self, session: AsyncSession, user_id: uuid.UUID, app: App) -> ProfileState:
        if app is App.CUSTOMER:
            return await customer_profile_state(session, user_id)
        return await driver_profile_state(session, user_id)

    async def name_locked(self, session: AsyncSession, user_id: uuid.UUID) -> bool:
        return await name_locked(session, user_id)

    async def attach_photo(
        self, session: AsyncSession, user_id: uuid.UUID, file_id: uuid.UUID
    ) -> None:
        await attach_file(
            session, file_id=file_id, owner_id=user_id, purposes=frozenset({"PROFILE_PHOTO"}),
            field="profile_photo_id",
        )  # fmt: skip

    async def release_photo(self, session: AsyncSession, file_id: uuid.UUID) -> None:
        await release_file(session, file_id)
