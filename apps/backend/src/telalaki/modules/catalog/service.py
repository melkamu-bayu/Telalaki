"""Catalog reads: app configuration, cargo categories, service types and service areas
(API-014, API-016, API-017, API-029)."""

import uuid
from dataclasses import dataclass

from geoalchemy2 import Geography
from sqlalchemy import cast, func, select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.catalog.models import (
    CargoCategory,
    City,
    CityServiceType,
    Language,
    ServiceArea,
    ServiceType,
    SystemSetting,
)
from telalaki.modules.catalog.schemas import (
    AppConfigOut,
    CargoCategoriesOut,
    CargoCategoryOut,
    CityOut,
    LanguageOut,
    LegalOut,
    ServiceAreaCheckOut,
    ServiceTypeOut,
    ServiceTypesOut,
    SizePresetOut,
)

TERMS_KEY = "legal.terms_version"
PRIVACY_KEY = "legal.privacy_version"
APP_CONFIG_KEYS = (
    "app.min_supported_version.customer",
    "app.min_supported_version.driver",
    "support.phone",
    TERMS_KEY,
    PRIVACY_KEY,
)


# Size presets for small goods (CR-001 §6, DOC-09 §12) [PLACEHOLDER — NOT FOR PRODUCTION]:
# code -> (length cm, width cm, height cm, max weight g). Choosing a preset fills the item's
# dimensions and maximum weight; the fit rules treat it like entered dimensions.
SIZE_PRESETS: dict[str, tuple[int, int, int, int]] = {
    "ENVELOPE": (35, 25, 2, 500),
    "SMALL_BOX": (30, 30, 30, 5_000),
    "MEDIUM_BOX": (50, 40, 40, 15_000),
    "LARGE_BOX": (80, 60, 60, 30_000),
}


async def is_active_city(session: AsyncSession, city_id: uuid.UUID) -> bool:
    active = await session.scalar(select(City.is_active).where(City.id == city_id))
    return bool(active)


async def require_active_city(session: AsyncSession, city_id: uuid.UUID) -> None:
    if not await is_active_city(session, city_id):
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Validation error",
            errors=[{"field": "city_id", "code": "unknown_city", "message": "Unknown city."}],
        )


async def cargo_categories(session: AsyncSession) -> CargoCategoriesOut:
    """API-016: active cargo categories, prohibited ones included for education."""
    rows = await session.scalars(
        select(CargoCategory)
        .where(CargoCategory.is_active)
        .order_by(CargoCategory.sort_order, CargoCategory.code)
    )
    return CargoCategoriesOut(
        items=[
            CargoCategoryOut(
                id=c.id,
                code=c.code,
                name_en=c.name_en,
                name_am=c.name_am,
                description_en=c.description_en,
                description_am=c.description_am,
                suggests_helpers=c.suggests_helpers,
                requires_dimensions=c.requires_dimensions,
                requires_photo=c.requires_photo,
                is_prohibited=c.is_prohibited,
            )
            for c in rows
        ]
    )


async def bookable_cargo_codes(session: AsyncSession) -> dict[uuid.UUID, str]:
    """Active, not prohibited cargo categories by id (used by the fleet fit matrix)."""
    rows = await session.execute(
        select(CargoCategory.id, CargoCategory.code).where(
            CargoCategory.is_active, CargoCategory.is_prohibited.is_(False)
        )
    )
    return {cid: code for cid, code in rows.all()}


def _presets(codes: list[str]) -> list[SizePresetOut]:
    return [
        SizePresetOut(code=c, length_cm=p[0], width_cm=p[1], height_cm=p[2], max_weight_g=p[3])
        for c in codes
        if (p := SIZE_PRESETS.get(c)) is not None
    ]


async def service_types(session: AsyncSession, city_id: uuid.UUID) -> ServiceTypesOut:
    """API-029: service types active in the city, with defaults and size presets."""
    await require_active_city(session, city_id)
    bookable = set((await bookable_cargo_codes(session)).values())
    rows = await session.scalars(
        select(ServiceType)
        .join(CityServiceType, CityServiceType.service_type_id == ServiceType.id)
        .where(
            ServiceType.is_active,
            CityServiceType.is_active,
            CityServiceType.city_id == city_id,
        )
        .order_by(ServiceType.sort_order, ServiceType.code)
    )
    return ServiceTypesOut(
        city_id=city_id,
        items=[
            ServiceTypeOut(
                code=s.code,
                name_en=s.name_en,
                name_am=s.name_am,
                description_en=s.description_en,
                description_am=s.description_am,
                default_cargo_categories=[
                    c for c in s.default_cargo_category_codes if c in bookable
                ],
                size_presets=_presets(s.size_presets),
                offers_helpers=s.offers_helpers,
                has_loading_step=s.has_loading_step,
            )
            for s in rows
        ],
    )


async def service_area_at(session: AsyncSession, lat: float, lng: float) -> ServiceAreaCheckOut:
    """API-017 / FR-CUS-04: the active service area (of an active city) covering the point."""
    point = cast(func.ST_SetSRID(func.ST_MakePoint(lng, lat), 4326), Geography)
    row = (
        await session.execute(
            select(ServiceArea.id, ServiceArea.city_id)
            .join(City, City.id == ServiceArea.city_id)
            .where(
                ServiceArea.is_active,
                City.is_active,
                func.ST_Covers(ServiceArea.boundary, point),
            )
            .order_by(ServiceArea.created_at)
            .limit(1)
        )
    ).first()
    if row is None:
        return ServiceAreaCheckOut(inside=False, city_id=None, service_area_id=None)
    return ServiceAreaCheckOut(inside=True, city_id=row.city_id, service_area_id=row.id)


async def _settings(session: AsyncSession, keys: tuple[str, ...]) -> dict[str, object]:
    rows = await session.execute(
        select(SystemSetting.key, SystemSetting.value).where(SystemSetting.key.in_(keys))
    )
    return {key: value for key, value in rows.all()}


def is_draft(version: object) -> bool:
    """Legal texts not yet approved by counsel carry a ``draft`` version. Like placeholder
    prices (ADR-017), they are never accepted in production."""
    return isinstance(version, str) and version.lower().startswith("draft")


@dataclass(frozen=True)
class LegalVersions:
    terms: str | None
    privacy: str | None


def _published(value: object, production: bool) -> str | None:
    if not isinstance(value, str) or not value or (production and is_draft(value)):
        return None
    return value


async def legal_versions(session: AsyncSession, *, production: bool) -> LegalVersions:
    values = await _settings(session, (TERMS_KEY, PRIVACY_KEY))
    return LegalVersions(
        terms=_published(values.get(TERMS_KEY), production),
        privacy=_published(values.get(PRIVACY_KEY), production),
    )


async def check_accepted_legal_versions(
    session: AsyncSession, *, terms: str, privacy: str, production: bool
) -> None:
    """Consent counts only for the current published Terms and Privacy Notice (FR-AUTH-04)."""
    current = await legal_versions(session, production=production)
    if current.terms is None or current.privacy is None:
        raise AppError(
            503, "LEGAL_DOCUMENTS_NOT_PUBLISHED", "Terms and Privacy Notice are not published yet"
        )
    problems = [
        {
            "field": f"accepted_{name}_version",
            "code": "outdated",
            "message": "Not the current version.",
        }
        for name, sent, now in (
            ("terms", terms, current.terms),
            ("privacy", privacy, current.privacy),
        )
        if sent != now
    ]
    if problems:
        raise AppError(
            409,
            "LEGAL_VERSION_OUTDATED",
            "Accept the current Terms and Privacy Notice",
            errors=problems,
        )


async def app_config(session: AsyncSession, *, production: bool) -> AppConfigOut:
    values = await _settings(session, APP_CONFIG_KEYS)
    languages = await session.scalars(
        select(Language).where(Language.is_active).order_by(Language.code)
    )
    cities = await session.scalars(select(City).where(City.is_active).order_by(City.name_en))
    phone = values.get("support.phone")
    return AppConfigOut(
        min_supported_version={
            "customer": str(values.get("app.min_supported_version.customer") or "1.0.0"),
            "driver": str(values.get("app.min_supported_version.driver") or "1.0.0"),
        },
        support_phone=phone if isinstance(phone, str) and phone else None,
        languages=[
            LanguageOut(code=x.code, name=x.name, native_name=x.native_name) for x in languages
        ],
        cities=[CityOut(id=c.id, name_en=c.name_en, name_am=c.name_am) for c in cities],
        legal=LegalOut(
            terms_version=_published(values.get(TERMS_KEY), production),
            privacy_version=_published(values.get(PRIVACY_KEY), production),
        ),
        features={},
    )
