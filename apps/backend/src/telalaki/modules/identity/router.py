"""Customer/driver authentication and account endpoints, mounted under /v1
(API-001…005, 007, 008, 009, 012; DOC-10 §10.1)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Header, Request, Response, status
from sqlalchemy.exc import IntegrityError

from telalaki.core.deps import DbSession, client_ip
from telalaki.core.errors import AppError
from telalaki.core.phone import InvalidPhoneError, normalize_et_mobile
from telalaki.core.security.jwt import App
from telalaki.modules.identity import errors, phone_change
from telalaki.modules.identity.deps import IdentityServiceDep, PrincipalDep
from telalaki.modules.identity.models import User
from telalaki.modules.identity.phone_change import (
    PhoneChangeConfirmIn,
    PhoneChangeRequestIn,
    PhoneChangeRequestOut,
)
from telalaki.modules.identity.schemas import (
    CodeConfirmIn,
    DeletionRequestOut,
    DeviceUpdateIn,
    MeOut,
    MePatch,
    OtpChallengeOut,
    OtpRequestIn,
    OtpVerifyIn,
    RefreshIn,
    SessionOut,
    TokensOut,
    UserOut,
)
from telalaki.modules.identity.service import OTP_TTL, RESEND_AFTER_S, IssuedTokens, get_user

router = APIRouter(tags=["auth"])
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}


def _user_out(user: User) -> UserOut:
    return UserOut(
        id=user.id,
        phone=user.phone_e164,
        full_name=user.full_name,
        email=user.email,
        language=user.language_code,
        status=user.status,
        profile_photo_id=user.profile_photo_id,
    )


def _tokens_out(issued: IssuedTokens, response: Response) -> TokensOut:
    response.headers.update(NO_STORE)
    return TokensOut(
        access_token=issued.access_token,
        refresh_token=issued.refresh_token,
        expires_in=issued.expires_in,
        user=_user_out(issued.user),
        profile_status=issued.profile.profile_status,
    )


def _language(accept_language: str | None) -> str | None:
    if not accept_language:
        return None
    first = accept_language.split(",")[0].split(";")[0].strip().lower()[:2]
    return first if first in ("am", "en") else None


def _challenge_out(challenge_id: uuid.UUID) -> OtpChallengeOut:
    return OtpChallengeOut(
        challenge_id=challenge_id,
        expires_in=int(OTP_TTL.total_seconds()),
        resend_after=RESEND_AFTER_S,
    )


@router.post("/auth/otp/request", status_code=status.HTTP_202_ACCEPTED)
async def request_otp(
    body: OtpRequestIn,
    request: Request,
    session: DbSession,
    service: IdentityServiceDep,
    x_device_id: str | None = Header(default=None, max_length=64),
) -> OtpChallengeOut:
    try:
        phone = normalize_et_mobile(body.phone)
    except InvalidPhoneError as exc:
        raise AppError(
            422,
            "VALIDATION_ERROR",
            "Validation error",
            errors=[
                {
                    "field": "phone",
                    "code": "invalid_phone",
                    "message": "Enter an Ethiopian mobile number (09… or 07…).",
                }
            ],
        ) from exc
    challenge = await service.send_code(
        session,
        phone=phone,
        app=body.app,
        purpose="LOGIN",
        language=body.language or "am",
        ip=client_ip(request),
        device_id=x_device_id,
    )
    return _challenge_out(challenge.id)


@router.post("/auth/otp/verify")
async def verify_otp(
    body: OtpVerifyIn,
    request: Request,
    response: Response,
    session: DbSession,
    service: IdentityServiceDep,
    accept_language: str | None = Header(default=None),
) -> TokensOut:
    issued = await service.login(
        session,
        challenge_id=body.challenge_id,
        code=body.code,
        device=body.device,
        ip=client_ip(request),
        language=_language(accept_language),
    )
    return _tokens_out(issued, response)


@router.post("/auth/token/refresh")
async def refresh_token(
    body: RefreshIn,
    request: Request,
    response: Response,
    session: DbSession,
    service: IdentityServiceDep,
) -> TokensOut:
    issued = await service.refresh(session, refresh_token=body.refresh_token, ip=client_ip(request))
    return _tokens_out(issued, response)


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(principal: PrincipalDep, session: DbSession, service: IdentityServiceDep) -> None:
    await service.logout(session, principal)


@router.get("/me")
async def me(principal: PrincipalDep, session: DbSession, request: Request) -> MeOut:
    user = await get_user(session, principal.user_id)
    if user is None:
        raise errors.unauthenticated()
    directory = request.app.state.profile_directory
    profile = await directory.state(session, user.id, principal.app)
    return MeOut(user=_user_out(user), app=principal.app, profile_status=profile.profile_status)


@router.patch("/me")
async def update_me(
    body: MePatch, principal: PrincipalDep, session: DbSession, request: Request
) -> MeOut:
    """API-006 (FR-CUS-01): name, email, language and profile photo. A driver's name is
    fixed once approved (409 ``NAME_LOCKED``); support changes it after re-verification."""
    directory = request.app.state.profile_directory
    changes = body.model_dump(exclude_unset=True)
    user = await get_user(session, principal.user_id)
    if user is None:
        raise errors.unauthenticated()
    renamed = "full_name" in changes and changes["full_name"] != user.full_name
    if renamed and principal.app is App.DRIVER and await directory.name_locked(session, user.id):
        raise AppError(
                409, "NAME_LOCKED", "Your name cannot be changed here",
                detail="Contact support to change the name on a verified account.",
            )  # fmt: skip
    if "profile_photo_id" in changes and changes["profile_photo_id"] != user.profile_photo_id:
        old = user.profile_photo_id
        if body.profile_photo_id is not None:
            await directory.attach_photo(session, user.id, body.profile_photo_id)
        if old is not None:
            await directory.release_photo(session, old)
        user.profile_photo_id = body.profile_photo_id
    if "email" in changes:
        user.email = body.email
    if body.full_name is not None:
        user.full_name = body.full_name
    if body.language is not None:
        user.language_code = body.language
    try:
        await session.commit()
    except IntegrityError as exc:
        await session.rollback()
        if "ux_users_email" in str(exc.orig):
            raise AppError(
                409, "EMAIL_IN_USE", "Email already in use",
                errors=[{"field": "email", "code": "in_use", "message": "Use another email."}],
            ) from exc  # fmt: skip
        raise
    return await me(principal, session, request)


@router.get("/me/sessions")
async def list_sessions(
    principal: PrincipalDep, session: DbSession, service: IdentityServiceDep
) -> list[SessionOut]:
    return [SessionOut.model_validate(s) for s in await service.list_sessions(session, principal)]


@router.delete("/me/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def revoke_session(
    session_id: uuid.UUID, principal: PrincipalDep, session: DbSession, service: IdentityServiceDep
) -> None:
    if not await service.revoke_session(session, principal, session_id):
        raise AppError(404, "NOT_FOUND", "Not found")


@router.put("/me/devices/current", status_code=status.HTTP_204_NO_CONTENT)
async def update_device(
    body: DeviceUpdateIn, principal: PrincipalDep, session: DbSession, service: IdentityServiceDep
) -> None:
    updated = await service.update_current_device(
        session,
        principal,
        push_token=body.push_token,
        app_version=body.app_version,
        os_version=body.os_version,
        model=body.model,
    )
    if not updated:
        raise AppError(404, "NOT_FOUND", "Not found")


@router.post("/me/deletion-request/otp", status_code=status.HTTP_202_ACCEPTED)
async def deletion_otp(
    principal: PrincipalDep,
    request: Request,
    session: DbSession,
    service: IdentityServiceDep,
    x_device_id: str | None = Header(default=None, max_length=64),
) -> OtpChallengeOut:
    user = await get_user(session, principal.user_id)
    if user is None:
        raise errors.unauthenticated()
    challenge = await service.send_code(
        session,
        phone=user.phone_e164,
        app=principal.app,
        purpose="ACCOUNT_DELETION",
        language=user.language_code,
        ip=client_ip(request),
        device_id=x_device_id,
    )
    return _challenge_out(challenge.id)


@router.post("/me/deletion-request", status_code=status.HTTP_202_ACCEPTED)
async def deletion_request(
    body: CodeConfirmIn,
    principal: PrincipalDep,
    request: Request,
    session: DbSession,
    service: IdentityServiceDep,
) -> DeletionRequestOut:
    await service.request_deletion(
        session,
        principal,
        challenge_id=body.challenge_id,
        code=body.code,
        ip=client_ip(request),
        request_id=getattr(request.state, "request_id", None),
    )
    return DeletionRequestOut()


@router.post("/me/phone-change/request", status_code=status.HTTP_202_ACCEPTED)
async def phone_change_request(
    body: PhoneChangeRequestIn,
    principal: PrincipalDep,
    request: Request,
    session: DbSession,
    service: IdentityServiceDep,
    x_device_id: Annotated[str | None, Header(max_length=64)] = None,
) -> PhoneChangeRequestOut:
    """API-010 (FR-AUTH-08): codes to the current and the new number."""
    return await phone_change.request_change(
        service, session, principal, body.new_phone, client_ip(request), x_device_id
    )


@router.post("/me/phone-change/confirm")
async def phone_change_confirm(
    body: PhoneChangeConfirmIn,
    principal: PrincipalDep,
    request: Request,
    session: DbSession,
    service: IdentityServiceDep,
) -> MeOut:
    """API-011: both codes; other sessions are signed out. 409 ``PHONE_IN_USE`` if the new
    number has its own account."""
    await phone_change.confirm_change(
        service, session, principal, body, client_ip(request),
        getattr(request.state, "request_id", None),
    )  # fmt: skip
    return await me(principal, session, request)
