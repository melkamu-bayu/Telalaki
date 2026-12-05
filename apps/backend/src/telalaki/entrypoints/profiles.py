"""Wires the customers and drivers modules into identity's ProfileDirectory."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.security.jwt import App
from telalaki.modules.customers.api import customer_profile_state
from telalaki.modules.drivers.api import driver_profile_state
from telalaki.modules.identity.api import ProfileState


class ModuleProfileDirectory:
    async def state(self, session: AsyncSession, user_id: uuid.UUID, app: App) -> ProfileState:
        if app is App.CUSTOMER:
            return await customer_profile_state(session, user_id)
        return await driver_profile_state(session, user_id)
