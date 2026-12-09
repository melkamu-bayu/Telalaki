"""Catalog settings owned by fleet: vehicle categories with class attributes and per-city
activation (FR-ADM-CFG-02, API-292) and the fit matrix (FR-ADM-CFG-08, API-299).

Every change is audited. Matrix changes apply to new quotes at once (quotes read the table).
"""

import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.catalog.api import cargo_categories_by_code, check_cities
from telalaki.modules.fleet.admin_schemas import (
    FitMatrixIn,
    FitMatrixOut,
    VehicleCategoriesAdminOut,
    VehicleCategoryAdminOut,
    VehicleCategoryIn,
    VehicleCategoryPatch,
)
from telalaki.modules.fleet.models import (
    CityVehicleCategory,
    VehicleCategory,
    VehicleCategoryCargoRule,
)

FIELDS = tuple(sorted(VehicleCategoryAdminOut.model_fields.keys() - {"id", "cities"}))


def _validation(field: str, code: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": code, "message": message}],
    )


def _snapshot(row: VehicleCategory) -> dict[str, Any]:
    data = {f: getattr(row, f) for f in FIELDS}
    data["max_volume_m3"] = str(data["max_volume_m3"])  # JSON for the audit
    return data


async def _cities(session: AsyncSession, category_id: uuid.UUID) -> dict[uuid.UUID, bool]:
    rows = await session.execute(
        select(CityVehicleCategory.city_id, CityVehicleCategory.is_active).where(
            CityVehicleCategory.vehicle_category_id == category_id
        )
    )
    return {city: active for city, active in rows.all()}


async def category_out(session: AsyncSession, row: VehicleCategory) -> VehicleCategoryAdminOut:
    return VehicleCategoryAdminOut(
        id=row.id,
        cities=await _cities(session, row.id),
        **{f: getattr(row, f) for f in FIELDS},
    )


async def list_categories(session: AsyncSession) -> VehicleCategoriesAdminOut:
    rows = await session.scalars(select(VehicleCategory).order_by(VehicleCategory.sort_order))
    return VehicleCategoriesAdminOut(items=[await category_out(session, r) for r in rows])


def _check_shape(row: VehicleCategory) -> None:
    if row.max_load_height_cm is not None and row.max_load_height_cm < row.max_height_cm:
        raise _validation(
            "max_load_height_cm", "below_height", "The safe load height cannot be below the height."
        )
    if (
        row.max_single_item_weight_kg is not None
        and row.max_single_item_weight_kg > row.max_weight_kg
    ):
        raise _validation(
            "max_single_item_weight_kg", "above_capacity", "Cannot exceed the capacity."
        )


async def _set_cities(
    session: AsyncSession, category_id: uuid.UUID, cities: dict[uuid.UUID, bool]
) -> None:
    await check_cities(session, cities)
    for city_id, active in cities.items():
        link = await session.get(CityVehicleCategory, (city_id, category_id), with_for_update=True)
        if link is None:
            session.add(
                CityVehicleCategory(
                    city_id=city_id, vehicle_category_id=category_id, is_active=active
                )
            )
        else:
            link.is_active = active


async def _audit(
    session: AsyncSession,
    admin_id: uuid.UUID,
    action: str,
    entity_id: uuid.UUID | str,
    before: dict[str, Any] | None,
    after: dict[str, Any],
    reason: str | None,
    ip: str | None,
    entity_type: str = "vehicle_category",
) -> None:
    await record(
        session,
        AuditEntry(
            actor_type="ADMIN",
            actor_id=admin_id,
            action=action,
            entity_type=entity_type,
            entity_id=str(entity_id),
            before_state=before,
            after_state=after,
            reason=reason,
            ip_address=ip,
        ),
    )


def _with_cities(data: dict[str, Any], cities: dict[uuid.UUID, bool]) -> dict[str, Any]:
    return data | {"cities": {str(k): v for k, v in cities.items()}}


async def create_category(
    session: AsyncSession, admin_id: uuid.UUID, body: VehicleCategoryIn, ip: str | None
) -> VehicleCategoryAdminOut:
    """TC-ADM-045. A new category carries no cargo until the fit matrix allows it."""
    row = VehicleCategory(**body.model_dump(exclude={"reason", "cities"}))
    _check_shape(row)
    session.add(row)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise _validation("code", "taken", "This code is already used.") from exc
    await _set_cities(session, row.id, body.cities)
    await _audit(
        session, admin_id, "catalog.vehicle_category_created", row.id, None,
        _with_cities(_snapshot(row), body.cities), body.reason, ip,
    )  # fmt: skip
    await session.commit()
    return await category_out(session, row)


async def update_category(
    session: AsyncSession,
    admin_id: uuid.UUID,
    category_id: uuid.UUID,
    body: VehicleCategoryPatch,
    ip: str | None,
) -> VehicleCategoryAdminOut:
    row = await session.get(VehicleCategory, category_id, with_for_update=True)
    if row is None:
        raise AppError(404, "NOT_FOUND", "Vehicle category not found")
    changes = body.model_dump(exclude_unset=True, exclude={"reason", "cities"})
    nullable = {
        "description_en", "description_am", "max_load_height_cm", "max_pieces",
        "max_single_item_weight_kg",
    }  # fmt: skip
    for key, value in changes.items():
        if value is None and key not in nullable:
            raise _validation(key, "required", "This field cannot be empty.")
        if isinstance(value, list) and len(set(value)) != len(value):
            raise _validation(key, "repeated", "Values repeat.")
    before = _with_cities(_snapshot(row), await _cities(session, row.id))
    for key, value in changes.items():
        setattr(row, key, value)
    _check_shape(row)
    await _set_cities(session, row.id, body.cities or {})
    await session.flush()
    after = _with_cities(_snapshot(row), await _cities(session, row.id))
    await _audit(
        session, admin_id, "catalog.vehicle_category_updated", row.id, before, after,
        body.reason, ip,
    )  # fmt: skip
    await session.commit()
    return await category_out(session, row)


# ----------------------------------------------------------------------- fit matrix
async def fit_matrix(session: AsyncSession) -> FitMatrixOut:
    vehicles = list(
        await session.scalars(select(VehicleCategory).order_by(VehicleCategory.sort_order))
    )
    cargo = await cargo_categories_by_code(session)
    bookable = {c.id: code for code, c in cargo.items() if not c.is_prohibited}
    rows = await session.execute(
        select(
            VehicleCategoryCargoRule.vehicle_category_id, VehicleCategoryCargoRule.cargo_category_id
        ).where(VehicleCategoryCargoRule.is_allowed)
    )
    allowed: dict[str, list[str]] = {v.code: [] for v in vehicles}
    code_of = {v.id: v.code for v in vehicles}
    for vehicle_id, cargo_id in rows.all():
        if cargo_id in bookable:
            allowed[code_of[vehicle_id]].append(bookable[cargo_id])
    ordered = sorted(bookable.values(), key=lambda c: (cargo[c].sort_order, c))
    return FitMatrixOut(
        vehicle_categories=[v.code for v in vehicles],
        cargo_categories=ordered,
        allowed={k: sorted(v, key=ordered.index) for k, v in allowed.items()},
    )


async def put_fit_matrix(
    session: AsyncSession, admin_id: uuid.UUID, body: FitMatrixIn, ip: str | None
) -> FitMatrixOut:
    """API-299: the whole matrix. Vehicle categories left out allow nothing (rule F1 denies
    by default); prohibited cargo can never be allowed."""
    vehicles = {
        v.code: v.id for v in await session.scalars(select(VehicleCategory).with_for_update())
    }
    cargo = await cargo_categories_by_code(session)
    unknown_vehicles = sorted(set(body.allowed) - set(vehicles))
    if unknown_vehicles:
        raise _validation("allowed", "unknown_vehicle_category", ", ".join(unknown_vehicles))
    wanted: set[tuple[uuid.UUID, uuid.UUID]] = set()
    for vehicle_code, cargo_codes in body.allowed.items():
        for code in cargo_codes:
            category = cargo.get(code)
            if category is None or category.is_prohibited:
                raise _validation(
                    f"allowed.{vehicle_code}", "not_bookable", f"{code} cannot be allowed."
                )
            wanted.add((vehicles[vehicle_code], category.id))
    before = await fit_matrix(session)
    rules = {
        (r.vehicle_category_id, r.cargo_category_id): r
        for r in await session.scalars(select(VehicleCategoryCargoRule).with_for_update())
    }
    for key, rule in rules.items():
        rule.is_allowed = key in wanted
    for vehicle_id, cargo_id in wanted - set(rules):
        session.add(
            VehicleCategoryCargoRule(
                vehicle_category_id=vehicle_id, cargo_category_id=cargo_id, is_allowed=True
            )
        )
    await session.flush()
    after = await fit_matrix(session)
    changed = {
        code: {
            "added": sorted(set(after.allowed[code]) - set(before.allowed[code])),
            "removed": sorted(set(before.allowed[code]) - set(after.allowed[code])),
        }
        for code in after.allowed
        if set(after.allowed[code]) != set(before.allowed[code])
    }
    if changed:
        await _audit(
            session, admin_id, "catalog.fit_matrix_updated", "fit_matrix", before.allowed,
            {"allowed": after.allowed, "changed": changed}, body.reason, ip, "fit_matrix",
        )  # fmt: skip
    await session.commit()
    return after
