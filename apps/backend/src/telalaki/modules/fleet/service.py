"""Vehicle category reads (API-015, FR-CUS-07, FR-DRV-03)."""

import uuid
from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.catalog.api import bookable_cargo_codes, require_active_city
from telalaki.modules.fleet.fit import Capacity
from telalaki.modules.fleet.models import (
    CityVehicleCategory,
    Vehicle,
    VehicleCategory,
    VehicleCategoryCargoRule,
)
from telalaki.modules.fleet.schemas import VehicleCategoriesOut, VehicleCategoryOut


async def allowed_cargo(session: AsyncSession) -> dict[uuid.UUID, list[str]]:
    """Fit matrix (rule F1): vehicle category id -> bookable cargo category codes allowed."""
    codes = await bookable_cargo_codes(session)
    rows = await session.execute(
        select(
            VehicleCategoryCargoRule.vehicle_category_id, VehicleCategoryCargoRule.cargo_category_id
        ).where(VehicleCategoryCargoRule.is_allowed)
    )
    allowed: dict[uuid.UUID, list[str]] = defaultdict(list)
    for vehicle_id, cargo_id in rows.all():
        if cargo_id in codes:
            allowed[vehicle_id].append(codes[cargo_id])
    return allowed


async def vehicle_categories(session: AsyncSession, city_id: uuid.UUID) -> VehicleCategoriesOut:
    """Vehicle categories active in the city, with capacity guide and onboarding requirements."""
    await require_active_city(session, city_id)
    rows = await session.scalars(
        select(VehicleCategory)
        .join(CityVehicleCategory, CityVehicleCategory.vehicle_category_id == VehicleCategory.id)
        .where(
            VehicleCategory.is_active,
            CityVehicleCategory.is_active,
            CityVehicleCategory.city_id == city_id,
        )
        .order_by(VehicleCategory.sort_order, VehicleCategory.code)
    )
    allowed = await allowed_cargo(session)
    return VehicleCategoriesOut(
        city_id=city_id,
        items=[
            VehicleCategoryOut(
                code=v.code,
                vehicle_class=v.vehicle_class,
                cargo_space_type=v.cargo_space_type,
                name_en=v.name_en,
                name_am=v.name_am,
                description_en=v.description_en,
                description_am=v.description_am,
                max_weight_kg=v.max_weight_kg,
                max_volume_m3=float(v.max_volume_m3),
                max_length_cm=v.max_length_cm,
                max_width_cm=v.max_width_cm,
                max_height_cm=v.max_height_cm,
                max_load_height_cm=v.max_load_height_cm,
                max_pieces=v.max_pieces,
                max_single_item_weight_kg=v.max_single_item_weight_kg,
                is_weather_protected=v.is_weather_protected,
                max_helpers=v.max_helpers,
                required_documents=list(v.required_documents),
                required_photos=list(v.required_photos),
                required_licence_classes=list(v.required_licence_classes),
                allowed_cargo_categories=sorted(allowed.get(v.id, [])),
            )
            for v in rows
        ],
    )


@dataclass(frozen=True)
class QuotableCategory:
    """An active vehicle category of the city with its capacity for the fit engine."""

    id: uuid.UUID
    code: str
    name_en: str
    name_am: str
    max_helpers: int
    capacity: Capacity


async def quotable_categories(session: AsyncSession, city_id: uuid.UUID) -> list[QuotableCategory]:
    rows = await session.scalars(
        select(VehicleCategory)
        .join(CityVehicleCategory, CityVehicleCategory.vehicle_category_id == VehicleCategory.id)
        .where(
            VehicleCategory.is_active,
            CityVehicleCategory.is_active,
            CityVehicleCategory.city_id == city_id,
        )
        .order_by(VehicleCategory.sort_order, VehicleCategory.code)
    )
    allowed = await allowed_cargo(session)
    return [
        QuotableCategory(
            id=v.id,
            code=v.code,
            name_en=v.name_en,
            name_am=v.name_am,
            max_helpers=v.max_helpers,
            capacity=Capacity(
                allowed_cargo=frozenset(allowed.get(v.id, [])),
                max_weight_kg=v.max_weight_kg,
                length_cm=v.max_length_cm,
                width_cm=v.max_width_cm,
                height_cm=v.max_height_cm,
                volume_m3=v.max_volume_m3,
                weather_protected=v.is_weather_protected,
                max_single_item_weight_kg=v.max_single_item_weight_kg,
                max_load_height_cm=v.max_load_height_cm,
                max_pieces=v.max_pieces,
            ),
        )
        for v in rows
    ]


async def vehicle_category_ids(session: AsyncSession) -> dict[str, uuid.UUID]:
    """Every vehicle category (active or not) by code; prices may be prepared in advance."""
    rows = await session.execute(select(VehicleCategory.code, VehicleCategory.id))
    return {code: vid for code, vid in rows.all()}


async def vehicle_category_names(session: AsyncSession) -> dict[uuid.UUID, tuple[str, str, str]]:
    """Every vehicle category by id: (code, English name, Amharic name)."""
    rows = await session.execute(
        select(
            VehicleCategory.id,
            VehicleCategory.code,
            VehicleCategory.name_en,
            VehicleCategory.name_am,
        )
    )
    return {i: (c, en, am) for i, c, en, am in rows.all()}


@dataclass(frozen=True)
class VehicleCard:
    make: str
    model: str
    colour: str
    plate: str


async def vehicle_card(session: AsyncSession, vehicle_id: uuid.UUID) -> VehicleCard | None:
    """What a customer sees of the assigned vehicle (FR-CUS-16)."""
    v = await session.get(Vehicle, vehicle_id)
    if v is None:
        return None
    return VehicleCard(
        v.make, v.model, v.colour, f"{v.plate_region} {v.plate_code}-{v.plate_number}"
    )
