"""Public interface of the fleet module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.fleet.onboarding import (
    DriverContext,
    add_vehicle_document,
    current_documents,
    list_vehicles,
    onboarding_vehicle,
    photos,
    put_vehicle_photo,
    register_vehicle,
    required_documents,
    update_vehicle,
    vehicle_category,
)
from telalaki.modules.fleet.onboarding_schemas import (
    PhotoAngle,
    VehicleDocumentIn,
    VehicleIn,
    VehicleOut,
    VehiclePatch,
    VehiclePhotoIn,
    VehiclesOut,
)
from telalaki.modules.fleet.router import router

__all__ = [
    "DriverContext",
    "PhotoAngle",
    "VehicleDocumentIn",
    "VehicleIn",
    "VehicleOut",
    "VehiclePatch",
    "VehiclePhotoIn",
    "VehiclesOut",
    "add_vehicle_document",
    "current_documents",
    "list_vehicles",
    "onboarding_vehicle",
    "photos",
    "put_vehicle_photo",
    "register_vehicle",
    "required_documents",
    "router",
    "update_vehicle",
    "vehicle_category",
]
