"""One-time codes that confirm a sensitive action by a signed-in user (e.g. changing a
payout method, FR-DRV-19). The code goes to the account's own phone."""

import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.modules.identity import errors
from telalaki.modules.identity.models import OTP_PURPOSES
from telalaki.modules.identity.schemas import OtpChallengeOut
from telalaki.modules.identity.service import (
    OTP_TTL,
    RESEND_AFTER_S,
    IdentityService,
    Principal,
    get_user,
)


async def send_action_code(
    service: IdentityService,
    session: AsyncSession,
    principal: Principal,
    purpose: str,
    ip: str | None,
    device_id: str | None,
) -> OtpChallengeOut:
    if purpose not in OTP_PURPOSES:
        raise ValueError(f"unknown OTP purpose {purpose!r}")
    user = await get_user(session, principal.user_id)
    if user is None:
        raise errors.unauthenticated()
    challenge = await service.send_code(
        session, phone=user.phone_e164, app=principal.app, purpose=purpose,
        language=user.language_code, ip=ip, device_id=device_id,
    )  # fmt: skip
    return OtpChallengeOut(
        challenge_id=challenge.id,
        expires_in=int(OTP_TTL.total_seconds()),
        resend_after=RESEND_AFTER_S,
    )


async def confirm_action_code(
    service: IdentityService,
    session: AsyncSession,
    principal: Principal,
    purpose: str,
    challenge_id: uuid.UUID,
    code: str,
    ip: str | None,
) -> None:
    """Consumes the challenge (within the caller's transaction) or raises OTP_INVALID /
    OTP_EXPIRED; a wrong code is counted even though the caller's work is not done."""
    user = await get_user(session, principal.user_id)
    if user is None:
        raise errors.unauthenticated()
    await service.check_code(
        session, challenge_id=challenge_id, code=code, purpose=purpose, ip=ip,
        app=principal.app, phone=user.phone_e164,
    )  # fmt: skip
