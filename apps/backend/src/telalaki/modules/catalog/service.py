"""Catalog reads: cities, languages and the public app configuration (API-014, FR-SYS-14)."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.catalog.models import City, Language, SystemSetting
from telalaki.modules.catalog.schemas import AppConfigOut, CityOut, LanguageOut, LegalOut

TERMS_KEY = "legal.terms_version"
PRIVACY_KEY = "legal.privacy_version"
APP_CONFIG_KEYS = (
    "app.min_supported_version.customer",
    "app.min_supported_version.driver",
    "support.phone",
    TERMS_KEY,
    PRIVACY_KEY,
)


async def is_active_city(session: AsyncSession, city_id: uuid.UUID) -> bool:
    active = await session.scalar(select(City.is_active).where(City.id == city_id))
    return bool(active)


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
