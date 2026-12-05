"""Public interface of the catalog module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.catalog.router import router
from telalaki.modules.catalog.service import check_accepted_legal_versions, is_active_city

__all__ = ["check_accepted_legal_versions", "is_active_city", "router"]
