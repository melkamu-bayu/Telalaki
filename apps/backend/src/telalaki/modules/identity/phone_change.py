"""Phone number change (API-010/011, FR-AUTH-08, DOC-18 §8).

A code goes to the current number and one to the new number; both must be confirmed.
Whether the new number belongs to another account is only told after both codes are right,
so the endpoint cannot be used to probe which numbers are registered. On success every
other session is signed out and the change is audited. A user who has lost the old SIM
changes the number through support (not here).
"""

import uuid

from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.phone import InvalidPhoneError, mask_phone, normalize_et_mobile
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.identity import errors
from telalaki.modules.identity.models import Session, User
from telalaki.modules.identity.service import (
    OTP_TTL,
    RESEND_AFTER_S,
    IdentityService,
    Principal,
    _now,
)

PURPOSE = "PHONE_CHANGE"
CODE = r"^[0-9]{6}$"


def _normalize(value: str) -> str:
    try:
        return normalize_et_mobile(value)
    except InvalidPhoneError as exc:
        raise ValueError("enter an Ethiopian mobile number") from exc


class PhoneChangeRequestIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    new_phone: str = Field(max_length=20)

    @field_validator("new_phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        return _normalize(value)


class PhoneChangeRequestOut(BaseModel):
    old_challenge_id: uuid.UUID
    new_challenge_id: uuid.UUID
    expires_in: int
    resend_after: int


class PhoneChangeConfirmIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    new_phone: str = Field(max_length=20)
    old_challenge_id: uuid.UUID
    old_code: str = Field(pattern=CODE)
    new_challenge_id: uuid.UUID
    new_code: str = Field(pattern=CODE)

    @field_validator("new_phone")
    @classmethod
    def _phone(cls, value: str) -> str:
        return _normalize(value)


def _same_number() -> AppError:
    return AppError(
        422, "VALIDATION_ERROR", "Validation error",
        errors=[{"field": "new_phone", "code": "same_number",
                 "message": "This is already your number."}],
    )  # fmt: skip


async def _user(session: AsyncSession, principal: Principal) -> User:
    user = await session.get(User, principal.user_id)
    if user is None:
        raise errors.unauthenticated()
    return user


async def request_change(
    service: IdentityService,
    session: AsyncSession,
    principal: Principal,
    new_phone: str,
    ip: str | None,
    device_id: str | None,
) -> PhoneChangeRequestOut:
    user = await _user(session, principal)
    if new_phone == user.phone_e164:
        raise _same_number()
    old = await service.send_code(
        session, phone=user.phone_e164, app=principal.app, purpose=PURPOSE,
        language=user.language_code, ip=ip, device_id=device_id,
    )  # fmt: skip
    new = await service.send_code(
        session, phone=new_phone, app=principal.app, purpose=PURPOSE,
        language=user.language_code, ip=ip, device_id=device_id,
    )  # fmt: skip
    return PhoneChangeRequestOut(
        old_challenge_id=old.id, new_challenge_id=new.id,
        expires_in=int(OTP_TTL.total_seconds()), resend_after=RESEND_AFTER_S,
    )  # fmt: skip


async def confirm_change(
    service: IdentityService,
    session: AsyncSession,
    principal: Principal,
    body: PhoneChangeConfirmIn,
    ip: str | None,
    request_id: str | None,
) -> User:
    user = await _user(session, principal)
    old_phone = user.phone_e164
    if body.new_phone == old_phone:
        raise _same_number()
    await service.check_code(
        session, challenge_id=body.old_challenge_id, code=body.old_code, purpose=PURPOSE,
        ip=ip, app=principal.app, phone=old_phone,
    )  # fmt: skip
    await service.check_code(
        session, challenge_id=body.new_challenge_id, code=body.new_code, purpose=PURPOSE,
        ip=ip, app=principal.app, phone=body.new_phone,
    )  # fmt: skip
    taken = await session.scalar(
        select(User.id).where(User.phone_e164 == body.new_phone, User.id != user.id)
    )
    if taken is not None:
        await session.commit()  # both codes stay used
        raise AppError(
            409, "PHONE_IN_USE", "This number has an account",
            detail="Sign in with that number, or contact support.",
        )  # fmt: skip
    user = await session.get(User, principal.user_id, with_for_update=True) or user
    now = _now()
    user.phone_e164, user.phone_verified_at = body.new_phone, now
    await session.execute(
        update(Session)
        .where(
            Session.user_id == user.id,
            Session.family_id != principal.family_id,
            Session.revoked_at.is_(None),
        )
        .values(revoked_at=now, revoke_reason="PHONE_CHANGED")
    )
    await record(
        session,
        AuditEntry(
            actor_type=principal.app.value, actor_id=user.id, action="user.phone_changed",
            entity_type="user", entity_id=str(user.id),
            before_state={"phone": mask_phone(old_phone)},
            after_state={"phone": mask_phone(body.new_phone)},
            ip_address=ip, request_id=request_id,
        ),
    )  # fmt: skip
    await session.commit()
    return user
