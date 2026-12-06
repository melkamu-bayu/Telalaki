"""Public interface of the fleet module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.fleet.admin_router import router as admin_router
from telalaki.modules.fleet.dispatch import DispatchVehicle, dispatch_vehicles, own_capacity
from telalaki.modules.fleet.fit import (
    DEFAULT_FILL_FACTOR,
    Capacity,
    FitResult,
    Handling,
    Item,
    LoadingHelp,
    Reason,
    evaluate_fit,
)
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
from telalaki.modules.fleet.review import (
    approved_vehicle,
    category_of,
    close_vehicles,
    review_vehicle,
    suspend_vehicle,
    vehicle_detail,
    vehicle_owner,
    vehicles_of,
)
from telalaki.modules.fleet.review import (
    list_vehicles as admin_list_vehicles,
)
from telalaki.modules.fleet.review import (
    review_document as review_vehicle_document,
)
from telalaki.modules.fleet.review_schemas import (
    AdminVehicleDetailOut,
    AdminVehicleOut,
    AdminVehiclesOut,
    DocumentReviewIn,
    ReasonCode,
    ReasonIn,
    ReviewDocumentOut,
    VehicleReviewIn,
    VehicleStatusFilter,
    format_reason,
    split_reason,
)
from telalaki.modules.fleet.router import router
from telalaki.modules.fleet.service import (
    QuotableCategory,
    VehicleCard,
    quotable_categories,
    vehicle_card,
    vehicle_category_ids,
    vehicle_category_names,
)

__all__ = [
    "DEFAULT_FILL_FACTOR",
    "AdminVehicleDetailOut",
    "AdminVehicleOut",
    "AdminVehiclesOut",
    "Capacity",
    "DispatchVehicle",
    "DocumentReviewIn",
    "DriverContext",
    "FitResult",
    "Handling",
    "Item",
    "LoadingHelp",
    "PhotoAngle",
    "QuotableCategory",
    "Reason",
    "ReasonCode",
    "ReasonIn",
    "ReviewDocumentOut",
    "VehicleCard",
    "VehicleDocumentIn",
    "VehicleIn",
    "VehicleOut",
    "VehiclePatch",
    "VehiclePhotoIn",
    "VehicleReviewIn",
    "VehicleStatusFilter",
    "VehiclesOut",
    "add_vehicle_document",
    "admin_list_vehicles",
    "admin_router",
    "approved_vehicle",
    "category_of",
    "close_vehicles",
    "current_documents",
    "dispatch_vehicles",
    "evaluate_fit",
    "format_reason",
    "list_vehicles",
    "onboarding_vehicle",
    "own_capacity",
    "photos",
    "put_vehicle_photo",
    "quotable_categories",
    "register_vehicle",
    "required_documents",
    "review_vehicle",
    "review_vehicle_document",
    "router",
    "split_reason",
    "suspend_vehicle",
    "update_vehicle",
    "vehicle_card",
    "vehicle_category",
    "vehicle_category_ids",
    "vehicle_category_names",
    "vehicle_detail",
    "vehicle_owner",
    "vehicles_of",
]
