"""Catalog settings: cargo categories (FR-ADM-CFG-03, API-293) and service types
(FR-ADM-CFG-07, API-298). Every change is audited with before and after values.

Callers check the staff member's permission; city activation is checked per city by the
caller too. Apps see changes when their 5-minute cache expires (TC-ADM-033, TC-ADM-047).
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.catalog.admin_schemas import (
    CargoCategoriesAdminOut,
    CargoCategoryAdminOut,
    CargoCategoryIn,
    CargoCategoryPatch,
    ServiceTypeAdminOut,
    ServiceTypeIn,
    ServiceTypePatch,
    ServiceTypesAdminOut,
)
from telalaki.modules.catalog.models import CargoCategory, City, CityServiceType, ServiceType

CARGO_FIELDS = tuple(CargoCategoryAdminOut.model_fields.keys() - {"id"})
SERVICE_FIELDS = tuple(ServiceTypeAdminOut.model_fields.keys() - {"id", "cities"})


def _validation(field: str, code: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": code, "message": message}],
    )


def _snapshot(row: Any, fields: tuple[str, ...]) -> dict[str, Any]:
    return {f: getattr(row, f) for f in sorted(fields)}


async def _audit(
    session: AsyncSession,
    admin_id: uuid.UUID,
    action: str,
    entity: str,
    entity_id: uuid.UUID,
    before: dict[str, Any] | None,
    after: dict[str, Any],
    reason: str | None,
    ip: str | None,
) -> None:
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN",
            actor_id=admin_id,
            action=action,
            entity_type=entity,
            entity_id=str(entity_id),
            before_state=before,
            after_state=after,
            reason=reason,
            ip_address=ip,
        ),
    )


async def _commit_unique(session: AsyncSession, field: str = "code") -> None:
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        raise _validation(field, "taken", "This code is already used.") from exc


# ------------------------------------------------------------------- cargo categories
def cargo_out(c: CargoCategory) -> CargoCategoryAdminOut:
    return CargoCategoryAdminOut(id=c.id, **_snapshot(c, CARGO_FIELDS))


async def list_cargo(session: AsyncSession) -> CargoCategoriesAdminOut:
    rows = await session.scalars(select(CargoCategory).order_by(CargoCategory.sort_order))
    return CargoCategoriesAdminOut(items=[cargo_out(c) for c in rows])


async def create_cargo(
    session: AsyncSession, admin_id: uuid.UUID, body: CargoCategoryIn, ip: str | None
) -> CargoCategoryAdminOut:
    """New categories may not travel in any vehicle until the fit matrix allows it (F1)."""
    row = CargoCategory(**body.model_dump(exclude={"reason"}))
    session.add(row)
    await session.flush()
    await _audit(
        session, admin_id, "catalog.cargo_category_created", "cargo_category", row.id, None,
        _snapshot(row, CARGO_FIELDS), body.reason, ip,
    )  # fmt: skip
    await _commit_unique(session)
    return cargo_out(row)


async def update_cargo(
    session: AsyncSession,
    admin_id: uuid.UUID,
    category_id: uuid.UUID,
    body: CargoCategoryPatch,
    ip: str | None,
) -> CargoCategoryAdminOut:
    row = await session.get(CargoCategory, category_id, with_for_update=True)
    if row is None:
        raise AppError(404, "NOT_FOUND", "Cargo category not found")
    changes = body.model_dump(exclude_unset=True, exclude={"reason"})
    _no_nulls(changes, nullable={"description_en", "description_am"})
    before = _snapshot(row, CARGO_FIELDS)
    for key, value in changes.items():
        setattr(row, key, value)
    await _audit(
        session, admin_id, "catalog.cargo_category_updated", "cargo_category", row.id, before,
        _snapshot(row, CARGO_FIELDS), body.reason, ip,
    )  # fmt: skip
    await session.commit()
    return cargo_out(row)


def _no_nulls(changes: dict[str, Any], *, nullable: set[str]) -> None:
    for key, value in changes.items():
        if value is None and key not in nullable:
            raise _validation(key, "required", "This field cannot be empty.")


# ----------------------------------------------------------------------- service types
async def _service_cities(session: AsyncSession, service_id: uuid.UUID) -> dict[uuid.UUID, bool]:
    rows = await session.execute(
        select(CityServiceType.city_id, CityServiceType.is_active).where(
            CityServiceType.service_type_id == service_id
        )
    )
    return {city: active for city, active in rows.all()}


async def service_out(session: AsyncSession, s: ServiceType) -> ServiceTypeAdminOut:
    return ServiceTypeAdminOut(
        id=s.id, cities=await _service_cities(session, s.id), **_snapshot(s, SERVICE_FIELDS)
    )


async def list_service_types(session: AsyncSession) -> ServiceTypesAdminOut:
    rows = await session.scalars(select(ServiceType).order_by(ServiceType.sort_order))
    return ServiceTypesAdminOut(items=[await service_out(session, s) for s in rows])


async def _check_cargo_codes(session: AsyncSession, codes: list[str] | None) -> None:
    if not codes:
        return
    known = set(
        await session.scalars(
            select(CargoCategory.code).where(
                CargoCategory.code.in_(codes), CargoCategory.is_prohibited.is_(False)
            )
        )
    )
    unknown = sorted(set(codes) - known)
    if unknown:
        raise _validation(
            "default_cargo_category_codes", "unknown", f"Not bookable: {', '.join(unknown)}"
        )


async def check_cities(session: AsyncSession, cities: dict[uuid.UUID, bool]) -> None:
    """Per-city activation may name existing cities only."""
    if cities:
        found = set(await session.scalars(select(City.id).where(City.id.in_(list(cities)))))
        if found != set(cities):
            raise _validation("cities", "unknown_city", "Unknown city.")


async def _set_cities(
    session: AsyncSession, service_id: uuid.UUID, cities: dict[uuid.UUID, bool]
) -> None:
    for city_id, active in cities.items():
        link = await session.get(CityServiceType, (city_id, service_id), with_for_update=True)
        if link is None:
            session.add(
                CityServiceType(city_id=city_id, service_type_id=service_id, is_active=active)
            )
        else:
            link.is_active = active


async def create_service_type(
    session: AsyncSession, admin_id: uuid.UUID, body: ServiceTypeIn, ip: str | None
) -> ServiceTypeAdminOut:
    await _check_cargo_codes(session, body.default_cargo_category_codes)
    await check_cities(session, body.cities)
    row = ServiceType(**body.model_dump(exclude={"reason", "cities"}))
    session.add(row)
    await session.flush()
    await _set_cities(session, row.id, body.cities)
    await _audit(
        session, admin_id, "catalog.service_type_created", "service_type", row.id, None,
        _snapshot(row, SERVICE_FIELDS) | {"cities": {str(k): v for k, v in body.cities.items()}},
        body.reason, ip,
    )  # fmt: skip
    await _commit_unique(session)
    return await service_out(session, row)


async def update_service_type(
    session: AsyncSession,
    admin_id: uuid.UUID,
    service_id: uuid.UUID,
    body: ServiceTypePatch,
    ip: str | None,
) -> ServiceTypeAdminOut:
    row = await session.get(ServiceType, service_id, with_for_update=True)
    if row is None:
        raise AppError(404, "NOT_FOUND", "Service type not found")
    changes = body.model_dump(exclude_unset=True, exclude={"reason", "cities"})
    _no_nulls(changes, nullable={"description_en", "description_am"})
    await _check_cargo_codes(session, changes.get("default_cargo_category_codes"))
    cities = body.cities or {}
    await check_cities(session, cities)
    before = _snapshot(row, SERVICE_FIELDS) | {
        "cities": {str(k): v for k, v in (await _service_cities(session, row.id)).items()}
    }
    for key, value in changes.items():
        setattr(row, key, value)
    await _set_cities(session, row.id, cities)
    await session.flush()
    after = _snapshot(row, SERVICE_FIELDS) | {
        "cities": {str(k): v for k, v in (await _service_cities(session, row.id)).items()}
    }
    await _audit(
        session, admin_id, "catalog.service_type_updated", "service_type", row.id, before, after,
        body.reason, ip,
    )  # fmt: skip
    await session.commit()
    return await service_out(session, row)


async def cargo_categories_by_code(session: AsyncSession) -> dict[str, CargoCategory]:
    """All cargo categories (for the fit matrix)."""
    return {c.code: c for c in await session.scalars(select(CargoCategory))}
