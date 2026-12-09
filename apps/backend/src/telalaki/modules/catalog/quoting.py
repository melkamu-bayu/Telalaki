"""Catalog reads used when quoting (API-037): bookable cargo, the service type, the city's
time zone and numeric settings. Read-only; no personal data."""

import uuid
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.catalog.models import (
    CargoCategory,
    City,
    CityServiceType,
    Country,
    ServiceType,
    SystemSetting,
)
from telalaki.modules.catalog.service import SIZE_PRESETS


@dataclass(frozen=True)
class BookableCargo:
    id: uuid.UUID
    code: str
    surcharge_bps: int
    requires_dimensions: bool


@dataclass(frozen=True)
class QuotableServiceType:
    id: uuid.UUID
    code: str
    offers_helpers: bool
    size_presets: tuple[str, ...]


async def bookable_cargo(session: AsyncSession) -> dict[uuid.UUID, BookableCargo]:
    """Active cargo categories that are not prohibited, by id."""
    rows = await session.scalars(
        select(CargoCategory).where(CargoCategory.is_active, CargoCategory.is_prohibited.is_(False))
    )
    return {c.id: BookableCargo(c.id, c.code, c.surcharge_bps, c.requires_dimensions) for c in rows}


async def quotable_service_type(
    session: AsyncSession, city_id: uuid.UUID, code: str
) -> QuotableServiceType | None:
    """The service type ``code`` if it is active and offered in the city."""
    s = await session.scalar(
        select(ServiceType)
        .join(CityServiceType, CityServiceType.service_type_id == ServiceType.id)
        .where(
            ServiceType.code == code,
            ServiceType.is_active,
            CityServiceType.is_active,
            CityServiceType.city_id == city_id,
        )
    )
    if s is None:
        return None
    return QuotableServiceType(s.id, s.code, s.offers_helpers, tuple(s.size_presets))


def size_preset(code: str) -> tuple[int, int, int, int] | None:
    """Length, width, height (cm) and maximum weight per piece (g) of a size preset."""
    return SIZE_PRESETS.get(code)


async def city_timezone(session: AsyncSession, city_id: uuid.UUID) -> str:
    tz = await session.scalar(
        select(Country.timezone)
        .join(City, City.country_code == Country.code)
        .where(City.id == city_id)
    )
    if tz is None:
        raise LookupError(f"unknown city {city_id}")
    return tz


async def decimal_setting(session: AsyncSession, key: str) -> Decimal:
    """A numeric system setting; a missing or malformed value is a configuration error."""
    value = await session.scalar(select(SystemSetting.value).where(SystemSetting.key == key))
    if value is None:
        raise LookupError(f"setting {key} is missing")
    try:
        return Decimal(str(value))
    except InvalidOperation as exc:
        raise LookupError(f"setting {key} is not a number") from exc


async def service_type_ids(session: AsyncSession) -> dict[str, uuid.UUID]:
    """Every service type (active or not) by code."""
    rows = await session.execute(select(ServiceType.code, ServiceType.id))
    return {code: sid for code, sid in rows.all()}


@dataclass(frozen=True)
class Named:
    code: str
    name_en: str
    name_am: str


async def service_type_names(session: AsyncSession) -> dict[uuid.UUID, Named]:
    rows = await session.execute(
        select(ServiceType.id, ServiceType.code, ServiceType.name_en, ServiceType.name_am)
    )
    return {i: Named(c, en, am) for i, c, en, am in rows.all()}


async def stuck_alert_minutes(session: AsyncSession) -> dict[uuid.UUID, dict[str, int]]:
    """Minutes per status before a stuck-trip alert, per service type: the service type's
    own values over ``trip.stuck_alert_minutes`` (DOC-13 §11)."""
    default = await setting_value(session, "trip.stuck_alert_minutes")
    if not isinstance(default, dict):
        raise LookupError("setting trip.stuck_alert_minutes must be an object")
    rows = await session.execute(select(ServiceType.id, ServiceType.stuck_alert_minutes))
    return {i: {**default, **(own or {})} for i, own in rows.all()}


async def cargo_category_names(session: AsyncSession) -> dict[uuid.UUID, Named]:
    rows = await session.execute(
        select(CargoCategory.id, CargoCategory.code, CargoCategory.name_en, CargoCategory.name_am)
    )
    return {i: Named(c, en, am) for i, c, en, am in rows.all()}


async def photo_required_categories(session: AsyncSession, ids: set[uuid.UUID]) -> set[uuid.UUID]:
    """Those of ``ids`` whose cargo category needs a booking photo (FR-CUS-06)."""
    if not ids:
        return set()
    rows = await session.scalars(
        select(CargoCategory.id).where(CargoCategory.id.in_(ids), CargoCategory.requires_photo)
    )
    return set(rows.all())


async def setting_value(session: AsyncSession, key: str) -> object:
    """A system setting's JSON value; a missing one is a configuration error."""
    value = await session.scalar(select(SystemSetting.value).where(SystemSetting.key == key))
    if value is None:
        raise LookupError(f"setting {key} is missing")
    return value
