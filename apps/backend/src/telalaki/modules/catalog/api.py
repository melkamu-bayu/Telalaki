"""Public interface of the catalog module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.catalog.admin import (
    cargo_categories_by_code,
    check_cities,
    create_cargo,
    create_service_type,
    list_cargo,
    list_service_types,
    update_cargo,
    update_service_type,
)
from telalaki.modules.catalog.admin_schemas import (
    CargoCategoriesAdminOut,
    CargoCategoryAdminOut,
    CargoCategoryIn,
    CargoCategoryPatch,
    ServiceTypeAdminOut,
    ServiceTypeIn,
    ServiceTypePatch,
    ServiceTypesAdminOut,
)
from telalaki.modules.catalog.router import router
from telalaki.modules.catalog.service import (
    bookable_cargo_codes,
    check_accepted_legal_versions,
    is_active_city,
    require_active_city,
)

__all__ = [
    "CargoCategoriesAdminOut",
    "CargoCategoryAdminOut",
    "CargoCategoryIn",
    "CargoCategoryPatch",
    "ServiceTypeAdminOut",
    "ServiceTypeIn",
    "ServiceTypePatch",
    "ServiceTypesAdminOut",
    "bookable_cargo_codes",
    "cargo_categories_by_code",
    "check_accepted_legal_versions",
    "check_cities",
    "create_cargo",
    "create_service_type",
    "is_active_city",
    "list_cargo",
    "list_service_types",
    "require_active_city",
    "router",
    "update_cargo",
    "update_service_type",
]
