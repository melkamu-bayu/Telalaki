"""Authentication dependencies for customer/driver endpoints (DOC-10 §3).

``customer_principal`` / ``driver_principal`` enforce app separation: a customer token on
a driver endpoint (or the reverse) is 403. ``active_*`` additionally refuse suspended
accounts (FR-AUTH-10) for actions such as creating bookings or profiles.
"""

from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from telalaki.core.config import Settings
from telalaki.core.deps import DbSession, RedisDep, SettingsDep
from telalaki.core.rate_limit import RateLimiter
from telalaki.core.security.jwt import AccessTokenService, App, TokenError, TokenExpiredError
from telalaki.core.security.otp import OtpHasher
from telalaki.integrations.sms import SmsSender, sms_sender_from_settings
from telalaki.modules.identity import errors
from telalaki.modules.identity.service import IdentityService, Principal


class IdentityConfigError(RuntimeError):
    pass


@dataclass(frozen=True)
class IdentityStatic:
    """Long-lived, secret-bearing objects built once at startup."""

    hasher: OtpHasher
    tokens: AccessTokenService
    sms: SmsSender


def build_identity_static(settings: Settings) -> IdentityStatic:
    if settings.otp_pepper is None or settings.jwt_signing_keys is None:
        raise IdentityConfigError("OTP_PEPPER and JWT_SIGNING_KEYS are required (run `make env`)")
    return IdentityStatic(
        hasher=OtpHasher(settings.otp_pepper.get_secret_value().encode("utf-8")),
        tokens=AccessTokenService(settings.jwt_signing_keys.get_secret_value()),
        sms=sms_sender_from_settings(settings),
    )


def identity_service(request: Request, redis: RedisDep, settings: SettingsDep) -> IdentityService:
    state = request.app.state
    static: IdentityStatic | None = getattr(state, "identity_static", None)
    directory = getattr(state, "profile_directory", None)
    if static is None or directory is None:
        raise errors.service_unavailable()
    return IdentityService(
        hasher=static.hasher,
        sms=static.sms,
        limiter=RateLimiter(redis),
        tokens=static.tokens,
        profiles=directory,
        sms_global_hourly_cap=settings.sms_global_hourly_cap,
    )


IdentityServiceDep = Annotated[IdentityService, Depends(identity_service)]
_bearer = HTTPBearer(auto_error=False)


async def principal(
    session: DbSession,
    service: IdentityServiceDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> Principal:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise errors.unauthenticated()
    try:
        return await service.authenticate(session, credentials.credentials)
    except TokenExpiredError as exc:
        raise errors.token_expired() from exc
    except TokenError as exc:
        raise errors.unauthenticated() from exc


PrincipalDep = Annotated[Principal, Depends(principal)]


def _for_app(app: App):  # type: ignore[no-untyped-def]
    def dependency(p: PrincipalDep) -> Principal:
        if p.app is not app:
            raise errors.forbidden()
        return p

    return dependency


def _ensure_active(p: Principal) -> Principal:
    if p.user_status != "ACTIVE":
        raise errors.account_suspended()
    return p


customer_principal = _for_app(App.CUSTOMER)
driver_principal = _for_app(App.DRIVER)


def active_customer(p: Annotated[Principal, Depends(customer_principal)]) -> Principal:
    return _ensure_active(p)


def active_driver(p: Annotated[Principal, Depends(driver_principal)]) -> Principal:
    return _ensure_active(p)


CustomerPrincipal = Annotated[Principal, Depends(customer_principal)]
DriverPrincipal = Annotated[Principal, Depends(driver_principal)]
ActiveCustomer = Annotated[Principal, Depends(active_customer)]
ActiveDriver = Annotated[Principal, Depends(active_driver)]
