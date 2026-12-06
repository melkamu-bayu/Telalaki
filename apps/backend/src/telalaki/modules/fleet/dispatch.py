"""What dispatch needs to know about drivers' vehicles (DOC-15 §6, FR-SYS-16).

The fit check at offer time uses the driver's **own** vehicle: its measured cargo space,
registered capacity and weather cover, within the limits of its category (TC-FIT-009).
"""

import datetime as dt
import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.fleet.fit import Capacity
from telalaki.modules.fleet.models import Vehicle, VehicleCategory, VehicleDocument
from telalaki.modules.fleet.service import allowed_cargo


@dataclass(frozen=True)
class DispatchVehicle:
    id: uuid.UUID
    driver_id: uuid.UUID
    category_id: uuid.UUID
    approved: bool
    has_expired_document: bool
    capacity: Capacity


def own_capacity(v: Vehicle, c: VehicleCategory, allowed: frozenset[str]) -> Capacity:
    length = min(v.cargo_length_cm, c.max_length_cm)
    width = min(v.cargo_width_cm, c.max_width_cm)
    height = min(v.cargo_height_cm, c.max_height_cm)
    measured_m3 = Decimal(length * width * height) / Decimal(1_000_000)
    return Capacity(
        allowed_cargo=allowed,
        max_weight_kg=min(v.capacity_kg, c.max_weight_kg),
        length_cm=length,
        width_cm=width,
        height_cm=height,
        volume_m3=min(measured_m3, c.max_volume_m3),
        weather_protected=c.is_weather_protected or v.has_weather_cover,
        max_single_item_weight_kg=c.max_single_item_weight_kg,
        # Open beds: the category's safe load height applies, whatever the side height.
        max_load_height_cm=c.max_load_height_cm,
        max_pieces=c.max_pieces,
    )


async def dispatch_vehicles(
    session: AsyncSession, vehicle_ids: list[uuid.UUID], today: dt.date
) -> dict[uuid.UUID, DispatchVehicle]:
    if not vehicle_ids:
        return {}
    rows = (
        await session.execute(
            select(Vehicle, VehicleCategory)
            .join(VehicleCategory, VehicleCategory.id == Vehicle.category_id)
            .where(Vehicle.id.in_(vehicle_ids))
        )
    ).all()
    expired = set(
        await session.scalars(
            select(VehicleDocument.vehicle_id).where(
                VehicleDocument.vehicle_id.in_(vehicle_ids),
                VehicleDocument.status.in_(("APPROVED", "EXPIRED")),
                VehicleDocument.expires_on < today,
            )
        )
    )
    allowed = await allowed_cargo(session)
    return {
        v.id: DispatchVehicle(
            id=v.id,
            driver_id=v.driver_id,
            category_id=v.category_id,
            approved=v.status == "APPROVED",
            has_expired_document=v.id in expired,
            capacity=own_capacity(v, c, frozenset(allowed.get(c.id, []))),
        )
        for v, c in rows
    }
