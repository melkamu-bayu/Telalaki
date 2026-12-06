"""Customer/driver authentication (FR-AUTH-01…05, 09, 10; DOC-18 §3).

- One ``users`` row per phone number; customer and driver are separate apps on it.
- SMS codes: see ``telalaki.core.security.otp``; limits from DOC-10 §9.
- Access tokens: 15 min ES256 JWT per app. Refresh tokens: 256-bit opaque, SHA-256 in
  ``sessions``, single use. Each login starts a family; using a rotated or revoked
  refresh token again revokes the whole family (reuse detection).
- Requests authenticate against the session row, so logout and revocation take effect
  immediately, not only when the access token expires.
"""

import datetime as dt
import uuid
from dataclasses import dataclass

import structlog
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.ids import uuid7
from telalaki.core.outbox import OutboxEvent
from telalaki.core.phone import mask_phone
from telalaki.core.rate_limit import Limit, RateLimiter, RateLimitUnavailableError
from telalaki.core.security.jwt import ACCESS_TOKEN_TTL_S, AccessTokenService, App
from telalaki.core.security.otp import OtpHasher
from telalaki.core.security.tokens import hash_token, new_token
from telalaki.integrations.sms import SmsDeliveryError, SmsSender
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.identity import errors
from telalaki.modules.identity.models import Device, OtpChallenge, Session, User, UserConsent
from telalaki.modules.identity.profiles import ProfileDirectory, ProfileState
from telalaki.modules.identity.schemas import DeviceIn

log = structlog.get_logger(__name__)

OTP_TTL = dt.timedelta(minutes=5)
RESEND_AFTER_S = 60
REFRESH_TTL = dt.timedelta(days=30)

# DOC-10 §9 [BASELINE limits; tune after load tests].
OTP_PHONE_RESEND = Limit("otp.request.phone.60s", 1, RESEND_AFTER_S)
OTP_PHONE_15M = Limit("otp.request.phone.15m", 3, 15 * 60)
OTP_PHONE_24H = Limit("otp.request.phone.24h", 10, 24 * 3600)
OTP_IP_1H = Limit("otp.request.ip.1h", 20, 3600)
OTP_DEVICE_1H = Limit("otp.request.device.1h", 5, 3600)
OTP_VERIFY_IP_15M = Limit("otp.verify.ip.15m", 10, 15 * 60)
REFRESH_IP_1M = Limit("token.refresh.ip.1m", 30, 60)

# [DRAFT] Amharic wording to be reviewed by translators (ACT-04).
SMS_TEXT = {
    "en": "Your Telalaki code is {code}. It expires in 5 minutes. Never share it.",
    "am": "የተላላኪ ማረጋገጫ ኮድዎ {code} ነው። በ5 ደቂቃ ውስጥ ያበቃል። ለማንም አያጋሩ።",
}


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


@dataclass(frozen=True)
class IssuedTokens:
    access_token: str
    refresh_token: str
    expires_in: int
    user: User
    profile: ProfileState


@dataclass(frozen=True)
class Principal:
    user_id: uuid.UUID
    app: App
    session_id: uuid.UUID
    family_id: uuid.UUID
    device_id: uuid.UUID | None
    user_status: str


async def session_principal(
    session: AsyncSession, user_id: uuid.UUID, session_id: uuid.UUID
) -> Principal | None:
    """The principal of a sign-in session that is still valid (WebSocket tickets: the
    session may have been revoked since the ticket was issued)."""
    row = (
        await session.execute(
            select(
                Session.revoked_at, Session.family_id, Session.device_id, Session.app, User.status
            )
            .join(User, User.id == Session.user_id)
            .where(Session.id == session_id, Session.user_id == user_id)
        )
    ).one_or_none()
    if row is None or row.revoked_at is not None or row.status == "ANONYMISED":
        return None
    return Principal(
        user_id=user_id,
        app=App(row.app),
        session_id=session_id,
        family_id=row.family_id,
        device_id=row.device_id,
        user_status=row.status,
    )


class IdentityService:
    def __init__(
        self,
        hasher: OtpHasher,
        sms: SmsSender,
        limiter: RateLimiter,
        tokens: AccessTokenService,
        profiles: ProfileDirectory,
        sms_global_hourly_cap: int,
    ) -> None:
        self._hasher = hasher
        self._sms = sms
        self._limiter = limiter
        self._tokens = tokens
        self._profiles = profiles
        self._sms_global = Limit("sms.global.1h", sms_global_hourly_cap, 3600)

    # ---------------------------------------------------------------- rate limits
    async def _enforce(self, checks: list[tuple[Limit, str]]) -> None:
        try:
            decision = await self._limiter.hit(checks)
        except RateLimitUnavailableError as exc:
            log.error("rate_limiter_unavailable")
            raise errors.service_unavailable() from exc
        if not decision.allowed:
            raise errors.rate_limited(decision.retry_after_s)

    # ---------------------------------------------------------------- SMS codes
    async def send_code(
        self,
        session: AsyncSession,
        *,
        phone: str,
        app: App,
        purpose: str,
        language: str,
        ip: str | None,
        device_id: str | None,
    ) -> OtpChallenge:
        checks: list[tuple[Limit, str]] = [
            (OTP_PHONE_RESEND, phone),
            (OTP_PHONE_15M, phone),
            (OTP_PHONE_24H, phone),
            (self._sms_global, "all"),
        ]
        if ip:
            checks.append((OTP_IP_1H, ip))
        if device_id:
            checks.append((OTP_DEVICE_1H, device_id[:64]))
        await self._enforce(checks)

        code = OtpHasher.generate_code()
        challenge = OtpChallenge(
            phone_e164=phone,
            purpose=purpose,
            app=app.value,
            code_hash="",
            expires_at=_now() + OTP_TTL,
            ip_address=ip,
            device_id=device_id[:64] if device_id else None,
        )
        challenge.id = uuid7()
        challenge.code_hash = self._hasher.hash(challenge.id, code)
        session.add(challenge)
        await session.commit()  # the challenge exists before the SMS leaves
        try:
            text = SMS_TEXT.get(language, SMS_TEXT["am"]).format(code=code)
            challenge.provider_message_id = await self._sms.send(phone, text)
        except SmsDeliveryError as exc:
            challenge.consumed_at = _now()  # unusable: the user never received it
            await session.commit()
            log.warning("otp_sms_failed", phone=mask_phone(phone), purpose=purpose)
            raise errors.provider_unavailable() from exc
        await session.commit()
        log.info("otp_sent", phone=mask_phone(phone), app=app.value, purpose=purpose)
        return challenge

    async def check_code(
        self,
        session: AsyncSession,
        *,
        challenge_id: uuid.UUID,
        code: str,
        purpose: str,
        ip: str | None,
        app: App | None = None,
        phone: str | None = None,
    ) -> OtpChallenge:
        """Consume the challenge if ``code`` is right; count the attempt otherwise.
        Commits either way, so failed attempts are never rolled back."""
        if ip:
            await self._enforce([(OTP_VERIFY_IP_15M, ip)])
        challenge = await session.scalar(
            select(OtpChallenge)
            .where(OtpChallenge.id == challenge_id, OtpChallenge.purpose == purpose)
            .with_for_update()
        )
        if challenge is None or (app is not None and challenge.app != app.value):
            await session.rollback()
            raise errors.otp_expired()
        if phone is not None and challenge.phone_e164 != phone:
            await session.rollback()
            raise errors.otp_expired()
        if (
            challenge.consumed_at is not None
            or challenge.expires_at <= _now()
            or challenge.attempts >= challenge.max_attempts
        ):
            await session.rollback()
            raise errors.otp_expired()
        challenge.attempts += 1
        if not self._hasher.verify(challenge.id, code, challenge.code_hash):
            remaining = challenge.max_attempts - challenge.attempts
            await session.commit()
            raise errors.otp_invalid(remaining)
        challenge.consumed_at = _now()
        await session.flush()
        return challenge

    # ---------------------------------------------------------------- login
    async def login(
        self,
        session: AsyncSession,
        *,
        challenge_id: uuid.UUID,
        code: str,
        device: DeviceIn,
        ip: str | None,
        language: str | None,
    ) -> IssuedTokens:
        challenge = await self.check_code(
            session, challenge_id=challenge_id, code=code, purpose="LOGIN", ip=ip
        )
        app = App(challenge.app)
        now = _now()

        await session.execute(
            insert(User)
            .values(
                id=uuid7(),
                phone_e164=challenge.phone_e164,
                country_code="ET",
                language_code=language or "am",
            )
            .on_conflict_do_nothing(index_elements=[User.phone_e164])
        )
        user = await session.scalar(
            select(User).where(User.phone_e164 == challenge.phone_e164).with_for_update()
        )
        assert user is not None
        is_new_user = user.phone_verified_at is None
        user.phone_verified_at = user.phone_verified_at or now
        user.last_login_at = now

        device_row, new_device = await self._upsert_device(session, user.id, app, device, now)
        if new_device and not is_new_user:
            # New-device notice (DOC-18 §3): delivered by the notifications module (Phase 6).
            session.add(
                OutboxEvent(
                    aggregate_type="user",
                    aggregate_id=user.id,
                    event_type="identity.new_device_login",
                    payload={"app": app.value, "device_id": str(device_row.id)},
                )
            )
        issued = await self._start_session(
            session, user=user, app=app, device_id=device_row.id, ip=ip, family_id=None
        )
        await session.commit()
        log.info("login", user_id=str(user.id), app=app.value, new_user=is_new_user)
        return issued

    async def _upsert_device(
        self,
        session: AsyncSession,
        user_id: uuid.UUID,
        app: App,
        device: DeviceIn,
        now: dt.datetime,
    ) -> tuple[Device, bool]:
        existing = await session.scalar(
            select(Device).where(
                Device.user_id == user_id,
                Device.app == app.value,
                Device.device_install_id == device.install_id,
            )
        )
        row = existing or Device(
            id=uuid7(), user_id=user_id, app=app.value, device_install_id=device.install_id
        )
        row.platform = device.platform
        row.model = device.model
        row.os_version = device.os_version
        row.app_version = device.app_version
        if device.push_token is not None and device.push_token != row.push_token:
            row.push_token = device.push_token
            row.push_token_updated_at = now
        row.last_seen_at = now
        if existing is None:
            session.add(row)
        await session.flush()
        return row, existing is None

    async def _start_session(
        self,
        session: AsyncSession,
        *,
        user: User,
        app: App,
        device_id: uuid.UUID | None,
        ip: str | None,
        family_id: uuid.UUID | None,
    ) -> IssuedTokens:
        refresh = new_token()
        row = Session(
            id=uuid7(),
            user_id=user.id,
            device_id=device_id,
            app=app.value,
            family_id=family_id or uuid.uuid4(),
            refresh_token_hash=hash_token(refresh),
            expires_at=_now() + REFRESH_TTL,
            ip_address=ip,
        )
        session.add(row)
        await session.flush()
        profile = await self._profiles.state(session, user.id, app)
        access, _ = self._tokens.issue(user.id, row.id, app, roles=profile.roles)
        return IssuedTokens(access, refresh, ACCESS_TOKEN_TTL_S, user, profile)

    # ---------------------------------------------------------------- refresh
    async def refresh(
        self, session: AsyncSession, *, refresh_token: str, ip: str | None
    ) -> IssuedTokens:
        if ip:
            await self._enforce([(REFRESH_IP_1M, ip)])
        row = await session.scalar(
            select(Session)
            .where(Session.refresh_token_hash == hash_token(refresh_token))
            .with_for_update()
        )
        if row is None:
            raise errors.unauthenticated()
        now = _now()
        if row.rotated_at is not None:
            # A rotated token presented again: it was copied. Revoke the whole family.
            if row.revoke_reason != "REUSE_DETECTED":
                await self._revoke_family(session, row.family_id, "REUSE_DETECTED", now)
                await record(
                    session,
                    AuditEntry(
                        actor_type="SYSTEM",
                        actor_id=None,
                        action="session.refresh_reuse_detected",
                        entity_type="user",
                        entity_id=str(row.user_id),
                        after_state={"family_id": str(row.family_id), "app": row.app},
                        ip_address=ip,
                    ),
                )
                await session.commit()
                log.warning("refresh_reuse_detected", user_id=str(row.user_id), app=row.app)
            raise errors.unauthenticated()
        if row.revoked_at is not None or row.expires_at <= now:
            raise errors.unauthenticated()
        user = await session.get(User, row.user_id)
        if user is None or user.status == "ANONYMISED":
            raise errors.unauthenticated()
        row.rotated_at = now
        issued = await self._start_session(
            session,
            user=user,
            app=App(row.app),
            device_id=row.device_id,
            ip=ip,
            family_id=row.family_id,
        )
        await session.commit()
        return issued

    @staticmethod
    async def _revoke_family(
        session: AsyncSession, family_id: uuid.UUID, reason: str, now: dt.datetime
    ) -> None:
        await session.execute(
            update(Session)
            .where(Session.family_id == family_id, Session.revoked_at.is_(None))
            .values(revoked_at=now, revoke_reason=reason)
        )

    # ---------------------------------------------------------------- authenticated
    async def authenticate(self, session: AsyncSession, token: str) -> Principal:
        app = AccessTokenService.unverified_app(token)
        claims = self._tokens.verify(token, app)
        row = (
            await session.execute(
                select(
                    Session.revoked_at,
                    Session.family_id,
                    Session.device_id,
                    Session.app,
                    User.status,
                )
                .join(User, User.id == Session.user_id)
                .where(Session.id == claims.session_id, Session.user_id == claims.user_id)
            )
        ).one_or_none()
        if row is None or row.revoked_at is not None or row.app != app.value:
            raise errors.unauthenticated()
        if row.status == "ANONYMISED":
            raise errors.unauthenticated()
        return Principal(
            user_id=claims.user_id,
            app=app,
            session_id=claims.session_id,
            family_id=row.family_id,
            device_id=row.device_id,
            user_status=row.status,
        )

    async def logout(self, session: AsyncSession, principal: Principal) -> None:
        await self._revoke_family(session, principal.family_id, "LOGOUT", _now())
        await session.commit()

    async def list_sessions(
        self, session: AsyncSession, principal: Principal
    ) -> list[dict[str, object]]:
        started = (
            select(Session.family_id, func.min(Session.created_at).label("signed_in_at"))
            .where(Session.user_id == principal.user_id)
            .group_by(Session.family_id)
            .subquery()
        )
        rows = (
            await session.execute(
                select(
                    Session.family_id,
                    Session.app,
                    Session.created_at,
                    started.c.signed_in_at,
                    Device.platform,
                    Device.model,
                    Device.app_version,
                )
                .join(started, started.c.family_id == Session.family_id)
                .outerjoin(Device, Device.id == Session.device_id)
                .where(
                    Session.user_id == principal.user_id,
                    Session.revoked_at.is_(None),
                    Session.rotated_at.is_(None),
                    Session.expires_at > _now(),
                )
                .order_by(Session.created_at.desc())
            )
        ).all()
        return [
            {
                "id": r.family_id,
                "app": r.app,
                "platform": r.platform,
                "model": r.model,
                "app_version": r.app_version,
                "signed_in_at": r.signed_in_at,
                "last_refreshed_at": r.created_at,
                "current": r.family_id == principal.family_id,
            }
            for r in rows
        ]

    async def revoke_session(
        self, session: AsyncSession, principal: Principal, family_id: uuid.UUID
    ) -> bool:
        owned = await session.scalar(
            select(func.count())
            .select_from(Session)
            .where(Session.family_id == family_id, Session.user_id == principal.user_id)
        )
        if not owned:
            return False
        await self._revoke_family(session, family_id, "USER_REVOKED", _now())
        await session.commit()
        return True

    async def update_current_device(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        push_token: str | None,
        app_version: str | None,
        os_version: str | None,
        model: str | None,
    ) -> bool:
        if principal.device_id is None:
            return False
        device = await session.get(Device, principal.device_id)
        if device is None or device.user_id != principal.user_id:
            return False
        now = _now()
        if push_token is not None and push_token != device.push_token:
            device.push_token = push_token
            device.push_token_updated_at = now
        device.app_version = app_version or device.app_version
        device.os_version = os_version or device.os_version
        device.model = model or device.model
        device.last_seen_at = now
        await session.commit()
        return True

    # ---------------------------------------------------------------- account deletion
    async def request_deletion(
        self,
        session: AsyncSession,
        principal: Principal,
        *,
        challenge_id: uuid.UUID,
        code: str,
        ip: str | None,
        request_id: str | None,
    ) -> None:
        user = await session.get(User, principal.user_id)
        if user is None:
            raise errors.unauthenticated()
        await self.check_code(
            session,
            challenge_id=challenge_id,
            code=code,
            purpose="ACCOUNT_DELETION",
            ip=ip,
            app=principal.app,
            phone=user.phone_e164,
        )
        now = _now()
        before = user.status
        user.status = "DELETION_REQUESTED"
        await session.execute(
            update(Session)
            .where(Session.user_id == user.id, Session.revoked_at.is_(None))
            .values(revoked_at=now, revoke_reason="DELETION_REQUESTED")
        )
        session.add(
            OutboxEvent(
                aggregate_type="user",
                aggregate_id=user.id,
                event_type="identity.deletion_requested",
                payload={"app": principal.app.value},
            )
        )
        await record(
            session,
            AuditEntry(
                actor_type=principal.app.value,
                actor_id=user.id,
                action="user.deletion_requested",
                entity_type="user",
                entity_id=str(user.id),
                before_state={"status": before},
                after_state={"status": "DELETION_REQUESTED"},
                ip_address=ip,
                request_id=request_id,
            ),
        )
        await session.commit()


# ---------------------------------------------------------------- shared helpers (api)
async def get_user(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.get(User, user_id)


async def update_user_details(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    full_name: str | None = None,
    email: str | None = None,
    language: str | None = None,
) -> User:
    user = await session.get(User, user_id, with_for_update=True)
    if user is None:
        raise errors.unauthenticated()
    if full_name is not None:
        user.full_name = full_name
    if email is not None:
        user.email = email
    if language is not None:
        user.language_code = language
    await session.flush()
    return user


async def record_consents(
    session: AsyncSession,
    user_id: uuid.UUID,
    app: App,
    *,
    terms_version: str,
    privacy_version: str,
    ip: str | None,
) -> None:
    for document, version in (("TERMS", terms_version), ("PRIVACY", privacy_version)):
        await session.execute(
            insert(UserConsent)
            .values(
                id=uuid7(),
                user_id=user_id,
                app=app.value,
                document=document,
                version=version,
                ip_address=ip,
            )
            .on_conflict_do_nothing(
                index_elements=[
                    UserConsent.user_id,
                    UserConsent.app,
                    UserConsent.document,
                    UserConsent.version,
                ]
            )
        )
