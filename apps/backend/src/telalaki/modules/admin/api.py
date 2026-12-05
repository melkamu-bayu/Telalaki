"""Public interface of the admin module (DOC-07 §6.2 rule 1).

Other modules import only from this file. Admin endpoints in other modules protect
themselves with ``Depends(require("<permission>"))`` and check city scope with
``AdminPrincipal.allows(permission, city_id)``.
"""

from telalaki.modules.admin.deps import (
    AdminPrincipalDep,
    build_admin_static,
    require,
    require_step_up,
)
from telalaki.modules.admin.router import router
from telalaki.modules.admin.service import AdminPrincipal

__all__ = [
    "AdminPrincipal",
    "AdminPrincipalDep",
    "build_admin_static",
    "require",
    "require_step_up",
    "router",
]
