"""Drivers' vehicles during onboarding (FR-DRV-03, DOC-15 §2 and §4; API-066…070).

The drivers module owns the application and calls these functions with the driver's
context; fleet never imports drivers (no import cycle).

Edits are allowed while a vehicle is not yet approved (``PENDING`` or ``REJECTED``; an edit
of a rejected vehicle sends it back to review). Changing an approved vehicle (FR-DRV-23,
re-approval while the old record stays active) comes with vehicle review (M3.4). Documents of
an approved vehicle can be renewed (FR-DRV-21).
"""

import datetime as dt
import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.modules.fleet.models import (
    CityVehicleCategory,
    Vehicle,
    VehicleCategory,
    VehicleDocument,
    VehiclePhoto,
)
from telalaki.modules.fleet.onboarding_schemas import (
    PLATE_CODE,
    PLATE_NUMBER,
    PLATE_REGION,
    DocumentOut,
    PhotoOut,
    VehicleDocumentIn,
    VehicleIn,
    VehicleOut,
    VehiclePatch,
    VehiclePhotoIn,
)
from telalaki.modules.media.api import attach_file, release_file

ACTIVE_VEHICLE = ("PENDING", "APPROVED", "SUSPENDED")
EDITABLE_VEHICLE = ("PENDING", "REJECTED")
EXPIRY_REQUIRED = frozenset({"INSURANCE", "INSPECTION"})  # DS-09


@dataclass(frozen=True)
class DriverContext:
    user_id: uuid.UUID
    city_id: uuid.UUID
    full_name: str
    # The application may be edited (REGISTERED, CHANGES_REQUESTED) ...
    can_edit_application: bool
    # ... or only renewed (ACTIVE, SUSPENDED: expiring documents, FR-DRV-21).
    can_renew: bool


def _validation(field: str, code: str, message: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_ERROR",
        "Validation error",
        errors=[{"field": field, "code": code, "message": message}],
    )


def _locked() -> AppError:
    return AppError(409, "APPLICATION_LOCKED", "The application cannot be changed now")


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Vehicle not found")


# ------------------------------------------------------------------------------ reads
async def _category(session: AsyncSession, category_id: uuid.UUID) -> VehicleCategory:
    category = await session.get(VehicleCategory, category_id)
    assert category is not None  # foreign key
    return category


def required_documents(category: VehicleCategory, vehicle: Vehicle) -> list[str]:
    docs = list(category.required_documents)
    if not vehicle.owner_is_driver:
        docs.append("OWNER_AUTHORISATION")  # DOC-15 §2: owner authorisation if owner ≠ driver
    return docs


async def current_documents(session: AsyncSession, vehicle_id: uuid.UUID) -> list[VehicleDocument]:
    rows = await session.scalars(
        select(VehicleDocument)
        .where(VehicleDocument.vehicle_id == vehicle_id, VehicleDocument.status != "SUPERSEDED")
        .order_by(VehicleDocument.created_at.desc(), VehicleDocument.id.desc())
    )
    return list(rows)


async def photos(session: AsyncSession, vehicle_id: uuid.UUID) -> list[VehiclePhoto]:
    rows = await session.scalars(
        select(VehiclePhoto)
        .where(VehiclePhoto.vehicle_id == vehicle_id)
        .order_by(VehiclePhoto.angle)
    )
    return list(rows)


async def vehicle_out(session: AsyncSession, vehicle: Vehicle) -> VehicleOut:
    category = await _category(session, vehicle.category_id)
    return VehicleOut(
        id=vehicle.id,
        category_code=category.code,
        make=vehicle.make,
        model=vehicle.model,
        year=vehicle.year,
        colour=vehicle.colour,
        plate_region=vehicle.plate_region,
        plate_code=vehicle.plate_code,
        plate_number=vehicle.plate_number,
        owner_is_driver=vehicle.owner_is_driver,
        owner_name=vehicle.owner_name,
        capacity_kg=vehicle.capacity_kg,
        cargo_length_cm=vehicle.cargo_length_cm,
        cargo_width_cm=vehicle.cargo_width_cm,
        cargo_height_cm=vehicle.cargo_height_cm,
        has_weather_cover=vehicle.has_weather_cover,
        status=vehicle.status,
        status_reason=vehicle.status_reason,
        required_documents=required_documents(category, vehicle),
        required_photos=list(category.required_photos),
        documents=[
            DocumentOut(
                id=d.id,
                doc_type=d.doc_type,
                status=d.status,
                expires_on=d.expires_on,
                rejection_code=d.rejection_code,
                rejection_note=d.rejection_note,
                created_at=d.created_at,
            )
            for d in await current_documents(session, vehicle.id)
        ],
        photos=[
            PhotoOut(angle=p.angle, file_id=p.file_id) for p in await photos(session, vehicle.id)
        ],
    )


async def list_vehicles(session: AsyncSession, driver_id: uuid.UUID) -> list[VehicleOut]:
    rows = await session.scalars(
        select(Vehicle)
        .where(Vehicle.driver_id == driver_id, Vehicle.status != "RETIRED")
        .order_by(Vehicle.created_at.desc())
    )
    return [await vehicle_out(session, v) for v in rows]


async def onboarding_vehicle(session: AsyncSession, driver_id: uuid.UUID) -> Vehicle | None:
    """The vehicle the application is about: the newest one that is not retired."""
    return await session.scalar(
        select(Vehicle)
        .where(Vehicle.driver_id == driver_id, Vehicle.status != "RETIRED")
        .order_by(Vehicle.created_at.desc())
        .limit(1)
    )


async def vehicle_category(session: AsyncSession, vehicle: Vehicle) -> VehicleCategory:
    return await _category(session, vehicle.category_id)


# ----------------------------------------------------------------------------- writes
async def _category_for_city(
    session: AsyncSession, code: str, city_id: uuid.UUID
) -> VehicleCategory:
    category = await session.scalar(
        select(VehicleCategory)
        .join(CityVehicleCategory, CityVehicleCategory.vehicle_category_id == VehicleCategory.id)
        .where(
            VehicleCategory.code == code,
            VehicleCategory.is_active,
            CityVehicleCategory.city_id == city_id,
            CityVehicleCategory.is_active,
        )
    )
    if category is None:
        raise _validation("category_code", "not_available", "This vehicle type is not available.")
    return category


def _check_limits(vehicle: Vehicle, category: VehicleCategory) -> None:
    """FR-DRV-03: capacity and measured cargo space must not exceed the category maximums.
    Open beds use the safe load height (fit rule F4)."""
    height_limit = category.max_load_height_cm or category.max_height_cm
    for field, value, limit in (
        ("capacity_kg", vehicle.capacity_kg, category.max_weight_kg),
        ("cargo_length_cm", vehicle.cargo_length_cm, category.max_length_cm),
        ("cargo_width_cm", vehicle.cargo_width_cm, category.max_width_cm),
        ("cargo_height_cm", vehicle.cargo_height_cm, height_limit),
    ):
        if value > limit:
            raise _validation(field, "above_category_maximum", f"At most {limit} for this type.")


async def _check_plate(session: AsyncSession, vehicle: Vehicle) -> None:
    taken = await session.scalar(
        select(Vehicle.id).where(
            Vehicle.plate_region == vehicle.plate_region,
            Vehicle.plate_code == vehicle.plate_code,
            Vehicle.plate_number == vehicle.plate_number,
            Vehicle.status.in_(ACTIVE_VEHICLE),
            Vehicle.id != vehicle.id,
        )
    )
    if taken is not None:
        raise _plate_taken()


def _plate_taken() -> AppError:
    # TC-DRV-005. The answer does not say whose vehicle it is.
    return AppError(409, "PLATE_ALREADY_REGISTERED", "This plate is already registered")


def _check_plate_shape(vehicle: Vehicle) -> None:
    for field, value, pattern in (
        ("plate_region", vehicle.plate_region, PLATE_REGION),
        ("plate_code", vehicle.plate_code, PLATE_CODE),
        ("plate_number", vehicle.plate_number, PLATE_NUMBER),
    ):
        if not pattern.fullmatch(value):
            raise _validation(field, "invalid_plate", "Check the plate as written on the libre.")


async def _flush_plate(session: AsyncSession) -> None:
    try:
        await session.flush()
    except IntegrityError as exc:  # concurrent registration of the same plate
        await session.rollback()
        if "ux_vehicles_plate_active" in str(exc.orig):
            raise _plate_taken() from exc
        raise


async def register_vehicle(
    session: AsyncSession, ctx: DriverContext, body: VehicleIn
) -> VehicleOut:
    if not ctx.can_edit_application:
        raise _locked()
    existing = await session.scalar(
        select(Vehicle.id).where(
            Vehicle.driver_id == ctx.user_id, Vehicle.status.in_(ACTIVE_VEHICLE)
        )
    )
    if existing is not None:
        # One vehicle per driver at MVP; more vehicles per driver come later (D-17 phasing).
        raise AppError(409, "VEHICLE_ALREADY_REGISTERED", "A vehicle is already registered")
    category = await _category_for_city(session, body.category_code, ctx.city_id)
    if not body.owner_is_driver and not body.owner_name:
        raise _validation("owner_name", "required", "Enter the owner's name as on the libre.")
    vehicle = Vehicle(
        driver_id=ctx.user_id,
        category_id=category.id,
        make=body.make,
        model=body.model,
        year=body.year,
        colour=body.colour,
        plate_region=body.plate_region,
        plate_code=body.plate_code,
        plate_number=body.plate_number,
        owner_is_driver=body.owner_is_driver,
        owner_name=ctx.full_name if body.owner_is_driver else body.owner_name,
        capacity_kg=body.capacity_kg,
        cargo_length_cm=body.cargo_length_cm,
        cargo_width_cm=body.cargo_width_cm,
        cargo_height_cm=body.cargo_height_cm,
        has_weather_cover=body.has_weather_cover,
    )
    _check_plate_shape(vehicle)
    _check_limits(vehicle, category)
    await _check_plate(session, vehicle)
    session.add(vehicle)
    await _flush_plate(session)
    await session.commit()
    return await vehicle_out(session, vehicle)


async def _own_vehicle(session: AsyncSession, ctx: DriverContext, vehicle_id: uuid.UUID) -> Vehicle:
    vehicle = await session.scalar(
        select(Vehicle)
        .where(Vehicle.id == vehicle_id, Vehicle.driver_id == ctx.user_id)
        .with_for_update()
    )
    if vehicle is None or vehicle.status == "RETIRED":
        raise _not_found()
    return vehicle


def _require_editable(ctx: DriverContext, vehicle: Vehicle) -> None:
    if not ctx.can_edit_application:
        raise _locked()
    if vehicle.status not in EDITABLE_VEHICLE:
        raise AppError(
            409,
            "VEHICLE_CHANGE_NOT_AVAILABLE",
            "Approved vehicles cannot be changed here yet; contact support",
        )


def _back_to_review(vehicle: Vehicle) -> None:
    if vehicle.status == "REJECTED":
        vehicle.status = "PENDING"
        vehicle.status_reason = None


async def update_vehicle(
    session: AsyncSession, ctx: DriverContext, vehicle_id: uuid.UUID, body: VehiclePatch
) -> VehicleOut:
    vehicle = await _own_vehicle(session, ctx, vehicle_id)
    _require_editable(ctx, vehicle)
    changes = body.model_dump(exclude_unset=True)
    nullable = {"year", "owner_name"}
    empty = [k for k, v in changes.items() if v is None and k not in nullable]
    if empty:
        raise _validation(empty[0], "required", "This field cannot be empty.")
    category = (
        await _category_for_city(session, changes.pop("category_code"), ctx.city_id)
        if "category_code" in changes
        else await _category(session, vehicle.category_id)
    )
    vehicle.category_id = category.id
    owner_name = changes.pop("owner_name", None)
    for key, value in changes.items():
        setattr(vehicle, key, value)
    if vehicle.owner_is_driver:
        vehicle.owner_name = ctx.full_name
    elif owner_name:
        vehicle.owner_name = owner_name
    elif "owner_is_driver" in changes:
        raise _validation("owner_name", "required", "Enter the owner's name as on the libre.")
    _check_plate_shape(vehicle)
    _check_limits(vehicle, category)
    await _check_plate(session, vehicle)
    _back_to_review(vehicle)
    await _flush_plate(session)
    await session.commit()
    return await vehicle_out(session, vehicle)


async def add_vehicle_document(
    session: AsyncSession,
    ctx: DriverContext,
    vehicle_id: uuid.UUID,
    body: VehicleDocumentIn,
    today: dt.date,
) -> VehicleOut:
    vehicle = await _own_vehicle(session, ctx, vehicle_id)
    renewal = vehicle.status in ("APPROVED", "SUSPENDED")
    if not (ctx.can_edit_application or (ctx.can_renew and renewal)):
        raise _locked()
    category = await _category(session, vehicle.category_id)
    allowed = {*required_documents(category, vehicle), "OTHER"}
    if body.doc_type not in allowed:
        raise _validation(
            "doc_type", "not_required", "This document is not needed for the vehicle."
        )
    if body.doc_type in EXPIRY_REQUIRED and body.expires_on is None:
        raise _validation("expires_on", "required", "Enter the expiry date.")
    if body.expires_on is not None and body.expires_on <= today:
        raise _validation("expires_on", "expired", "The document has expired.")
    await attach_file(
        session,
        file_id=body.file_id,
        owner_id=ctx.user_id,
        purposes=frozenset({"VEHICLE_DOCUMENT"}),
        field="file_id",
    )
    # Earlier uploads of this type that are not approved are replaced; an approved one stays
    # valid until the new one is reviewed (renewal, FR-DRV-21).
    for old in await current_documents(session, vehicle.id):
        if old.doc_type == body.doc_type and old.status in ("PENDING", "REJECTED"):
            old.status = "SUPERSEDED"
    session.add(
        VehicleDocument(
            vehicle_id=vehicle.id,
            doc_type=body.doc_type,
            file_id=body.file_id,
            document_number=body.document_number,
            expires_on=body.expires_on,
        )
    )
    if not renewal:
        _back_to_review(vehicle)
    await session.commit()
    return await vehicle_out(session, vehicle)


async def put_vehicle_photo(
    session: AsyncSession,
    ctx: DriverContext,
    vehicle_id: uuid.UUID,
    angle: str,
    body: VehiclePhotoIn,
) -> VehicleOut:
    vehicle = await _own_vehicle(session, ctx, vehicle_id)
    _require_editable(ctx, vehicle)
    category = await _category(session, vehicle.category_id)
    if angle not in category.required_photos:
        raise _validation("angle", "not_required", "This photo is not needed for the vehicle.")
    await attach_file(
        session,
        file_id=body.file_id,
        owner_id=ctx.user_id,
        purposes=frozenset({"VEHICLE_PHOTO"}),
        field="file_id",
    )
    photo = await session.scalar(
        select(VehiclePhoto).where(
            VehiclePhoto.vehicle_id == vehicle.id, VehiclePhoto.angle == angle
        )
    )
    if photo is None:
        session.add(VehiclePhoto(vehicle_id=vehicle.id, angle=angle, file_id=body.file_id))
    else:
        await release_file(session, photo.file_id)
        photo.file_id = body.file_id
    _back_to_review(vehicle)
    await session.commit()
    return await vehicle_out(session, vehicle)
