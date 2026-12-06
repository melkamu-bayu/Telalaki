"""Public interface of the customers module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.customers.admin import (
    CustomerRow,
    customer_counts,
    customer_page,
    customer_row,
    ensure_can_book,
    set_status,
)
from telalaki.modules.customers.router import router
from telalaki.modules.customers.service import customer_profile_state, set_customer_rating

__all__ = [
    "CustomerRow",
    "customer_counts",
    "customer_page",
    "customer_profile_state",
    "customer_row",
    "ensure_can_book",
    "router",
    "set_customer_rating",
    "set_status",
]
