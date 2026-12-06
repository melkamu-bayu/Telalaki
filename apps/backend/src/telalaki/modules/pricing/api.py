"""Public interface of the pricing module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.pricing.admin_router import router as admin_router
from telalaki.modules.pricing.router import router

__all__ = ["admin_router", "router"]
