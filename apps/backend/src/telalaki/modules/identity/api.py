"""Public interface of the identity module (DOC-07 §6.2 rule 1).

Other modules import only from this file.
"""

from telalaki.modules.identity.actions import confirm_action_code, send_action_code
from telalaki.modules.identity.deps import (
    ActiveCustomer,
    ActiveDriver,
    CustomerPrincipal,
    DriverPrincipal,
    IdentityServiceDep,
    PrincipalDep,
    build_identity_static,
)
from telalaki.modules.identity.directory import user_search, users_by_id
from telalaki.modules.identity.profiles import PROFILE_REQUIRED, ProfileDirectory, ProfileState
from telalaki.modules.identity.router import router
from telalaki.modules.identity.schemas import Language, OtpChallengeOut
from telalaki.modules.identity.service import (
    Principal,
    get_user,
    record_consents,
    session_principal,
    update_user_details,
)

__all__ = [
    "PROFILE_REQUIRED",
    "ActiveCustomer",
    "ActiveDriver",
    "CustomerPrincipal",
    "DriverPrincipal",
    "IdentityServiceDep",
    "Language",
    "OtpChallengeOut",
    "Principal",
    "PrincipalDep",
    "ProfileDirectory",
    "ProfileState",
    "build_identity_static",
    "confirm_action_code",
    "get_user",
    "record_consents",
    "router",
    "send_action_code",
    "session_principal",
    "update_user_details",
    "user_search",
    "users_by_id",
]
