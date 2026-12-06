"""Public interface of the support module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.support.admin_router import router as admin_router
from telalaki.modules.support.ops import (
    TicketRow,
    open_incident_trip_ids,
    open_sos,
    open_ticket_counts,
    tickets_of,
)
from telalaki.modules.support.router import router
from telalaki.modules.support.service import auto_close, open_ticket

__all__ = [
    "TicketRow",
    "admin_router",
    "auto_close",
    "open_incident_trip_ids",
    "open_sos",
    "open_ticket",
    "open_ticket_counts",
    "router",
    "tickets_of",
]
