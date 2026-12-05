"""Admin authentication and authorization dependencies (DOC-10 §3, DOC-18 §4).

- ``admin_principal``: a full (MFA-verified) admin session from ``Authorization: Bearer``,
  sent by the admin web BFF.
- ``require(permission)``: refuses (403, audited) unless a role grants the permission.
  City-scoped grants pass here; endpoints then check objects with
  ``AdminPrincipal.allows(permission, city_id)``.
- ``require_step_up``: highly sensitive actions need a TOTP re-check in the last 5 minutes.
"""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from telalaki.core.config import Settings
from telalaki.core.deps import DbSession, RedisDep, client_ip
from telalaki.core.security.breached_passwords import (
    BreachedPasswordChecker,
    breached_checker_from_settings,
)
from telalaki.core.security.field_encryption import FieldEncryptor, field_encryptor_from_settings
from telalaki.integrations.email import EmailSender, email_sender_from_settings
from telalaki.modules.admin import errors
from telalaki.modules.admin.rbac import PERMISSIONS
from telalaki.modules.admin.service import AdminAuthService, AdminPrincipal


class AdminConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class AdminStatic:
    encryptor: FieldEncryptor
    email: EmailSender
    breached: BreachedPasswordChecker
    recovery_pepper: bytes
    admin_web_base_url: str


def build_admin_static(settings: Settings) -> AdminStatic:
    if settings.otp_pepper is None:
        raise AdminConfigError("OTP_PEPPER is required (run `make env`)")
    return AdminStatic(
        encryptor=field_encryptor_from_settings(settings),
        email=email_sender_from_settings(settings),
        breached=breached_checker_from_settings(settings),
        recovery_pepper=settings.otp_pepper.get_secret_value().encode("utf-8"),
        admin_web_base_url=settings.admin_web_base_url,
    )


def admin_service(request: Request, redis: RedisDep) -> AdminAuthService:
    static: AdminStatic | None = getattr(request.app.state, "admin_static", None)
    if static is None:
        raise errors.service_unavailable()
    return AdminAuthService(
        redis=redis,
        encryptor=static.encryptor,
        email=static.email,
        breached=static.breached,
        recovery_pepper=static.recovery_pepper,
        admin_web_base_url=static.admin_web_base_url,
    )


AdminServiceDep = Annotated[AdminAuthService, Depends(admin_service)]
_bearer = HTTPBearer(auto_error=False)
BearerDep = Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)]


def bearer_token(credentials: BearerDep) -> str:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise errors.unauthenticated()
    return credentials.credentials


BearerToken = Annotated[str, Depends(bearer_token)]


async def admin_principal(
    token: BearerToken, session: DbSession, service: AdminServiceDep
) -> AdminPrincipal:
    return await service.authenticate(session, token)


AdminPrincipalDep = Annotated[AdminPrincipal, Depends(admin_principal)]


def require(permission: str) -> Callable[..., Awaitable[AdminPrincipal]]:
    if permission not in PERMISSIONS:
        raise ValueError(f"unknown permission {permission!r}")  # fails at import time

    async def dependency(
        principal: AdminPrincipalDep,
        session: DbSession,
        service: AdminServiceDep,
        request: Request,
    ) -> AdminPrincipal:
        if permission not in principal.permissions:
            await service.audit_denial(
                session, principal, permission, request.url.path, client_ip(request)
            )
            raise errors.forbidden()
        return principal

    return dependency


async def require_step_up(principal: AdminPrincipalDep, service: AdminServiceDep) -> AdminPrincipal:
    if not await service.has_recent_step_up(principal):
        raise errors.reauth_required()
    return principal


ManageAdmins = Annotated[AdminPrincipal, Depends(require("admins.manage"))]
StepUp = Annotated[AdminPrincipal, Depends(require_step_up)]
