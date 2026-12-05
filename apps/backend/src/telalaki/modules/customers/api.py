"""Public interface of the customers module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.customers.router import router
from telalaki.modules.customers.service import customer_profile_state

__all__ = ["customer_profile_state", "router"]
