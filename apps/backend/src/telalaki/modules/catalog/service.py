import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.catalog.models import City


async def is_active_city(session: AsyncSession, city_id: uuid.UUID) -> bool:
    active = await session.scalar(select(City.is_active).where(City.id == city_id))
    return bool(active)
