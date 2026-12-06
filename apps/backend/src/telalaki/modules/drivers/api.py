"""Public interface of the drivers module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.drivers.admin_router import router as admin_router
from telalaki.modules.drivers.availability import (
    AvailableDriver,
    active_vehicle_of,
    available_drivers,
    claim_for_trip,
    current_trip_of,
    ineligibility,
    release_from_trip,
    set_online,
    take_offline,
)
from telalaki.modules.drivers.onboarding import name_locked
from telalaki.modules.drivers.ops import (
    DriverCounts,
    ExpiringDocument,
    OnlineDriver,
    driver_counts,
    expiring_documents,
    online_drivers,
)
from telalaki.modules.drivers.review import end_due_suspensions
from telalaki.modules.drivers.router import router
from telalaki.modules.drivers.service import (
    driver_city,
    driver_profile_state,
    driver_rating,
    set_driver_rating,
)

__all__ = [
    "AvailableDriver",
    "DriverCounts",
    "ExpiringDocument",
    "OnlineDriver",
    "active_vehicle_of",
    "admin_router",
    "available_drivers",
    "claim_for_trip",
    "current_trip_of",
    "driver_city",
    "driver_counts",
    "driver_profile_state",
    "driver_rating",
    "end_due_suspensions",
    "expiring_documents",
    "ineligibility",
    "name_locked",
    "online_drivers",
    "release_from_trip",
    "router",
    "set_driver_rating",
    "set_online",
    "take_offline",
]
