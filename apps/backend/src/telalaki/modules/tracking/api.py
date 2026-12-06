"""Public interface of the tracking module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.tracking.ops import Fix, last_fixes
from telalaki.modules.tracking.router import admin_router, router
from telalaki.modules.tracking.schemas import LocationPointIn
from telalaki.modules.tracking.service import (
    Nearby,
    ensure_partitions,
    is_present,
    nearby_present,
)
from telalaki.modules.tracking.stream import current_position, record_locations

__all__ = [
    "Fix",
    "LocationPointIn",
    "Nearby",
    "admin_router",
    "current_position",
    "ensure_partitions",
    "is_present",
    "last_fixes",
    "nearby_present",
    "record_locations",
    "router",
]
