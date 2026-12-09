"""Admin authentication, sessions and admin-user management (FR-AUTH-06/07,
FR-ADM-CFG-01, DOC-18 §3-4).

Login is two steps: email + password returns a short-lived *pre-MFA* token that can only
complete the TOTP step; the TOTP step returns a new full session token (the token changes
when privilege changes). Admin sessions are opaque tokens held by the admin web BFF;
only their SHA-256 is stored. Idle timeout 30 min, absolute 12 h.
"""

import contextlib
import datetime as dt
import hashlib
import uuid
from collections.abc import Mapping
from dataclasses import dataclass, field

import structlog
from redis.asyncio import Redis
from sqlalchemy import delete, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from telalaki.core.errors import AppError
from telalaki.core.ids import uuid7
from telalaki.core.rate_limit import Limit, RateLimiter, RateLimitUnavailableError
from telalaki.core.security import recovery_codes, totp
from telalaki.core.security.breached_passwords import BreachedPasswordChecker
from telalaki.core.security.field_encryption import FieldEncryptor, aad_for
from telalaki.core.security.passwords import (
    UNUSABLE_PASSWORD,
    hash_password,
    password_problems,
    verify_password,
)
from telalaki.core.security.tokens import hash_token, new_token
from telalaki.integrations.email import EmailDeliveryError, EmailSender
from telalaki.modules.admin import errors
from telalaki.modules.admin.models import (
    AdminAuthToken,
    AdminRecoveryCode,
    AdminSession,
    AdminUser,
    AdminUserRole,
    Role,
    RolePermission,
)
from telalaki.modules.admin.rbac import SUPER_ADMIN
from telalaki.modules.admin.schemas import RoleGrantIn
from telalaki.modules.audit.api import AuditEntry, record
from telalaki.modules.catalog.api import is_active_city

log = structlog.get_logger(__name__)

PRE_MFA_TTL = dt.timedelta(minutes=5)
SESSION_ABSOLUTE = dt.timedelta(hours=12)
SESSION_IDLE = dt.timedelta(minutes=30)
ACTIVITY_TOUCH = dt.timedelta(seconds=60)
INVITE_TTL = dt.timedelta(hours=72)  # [BASELINE]
RESET_TTL = dt.timedelta(minutes=30)  # FR-AUTH-07
LOCKOUT_FAILURES = 5
LOCKOUT_WINDOW_S = 15 * 60
MFA_ATTEMPTS = 5
STEP_UP_TTL_S = 5 * 60
LOGIN_IP_15M = Limit("admin.login.ip.15m", 30, 15 * 60)
FORGOT_IP_1H = Limit("admin.forgot.ip.1h", 10, 3600)
FORGOT_EMAIL_1H = Limit("admin.forgot.email.1h", 3, 3600)
SETUP_IP_15M = Limit("admin.setup.ip.15m", 20, 15 * 60)


def _now() -> dt.datetime:
    return dt.datetime.now(dt.UTC)


def email_key(email: str) -> str:
    return hashlib.sha256(email.lower().encode()).hexdigest()[:32]


def _field_error(
    field_name: str, code: str, message: str, *, status: int = 422, top: str = "VALIDATION_ERROR"
) -> AppError:
    title = "Validation error" if status == 422 else "Conflict"
    return AppError(
        status, top, title, errors=[{"field": field_name, "code": code, "message": message}]
    )


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "Not found")


Grant = tuple[str, str, uuid.UUID | None]  # role code, role name, city id (None = all)


@dataclass(frozen=True)
class AdminPrincipal:
    admin_id: uuid.UUID
    session_id: uuid.UUID
    email: str
    full_name: str
    session_expires_at: dt.datetime
    # permission -> allowed city ids; None means all cities.
    permissions: dict[str, frozenset[uuid.UUID] | None] = field(default_factory=dict)
    roles: tuple[Grant, ...] = ()

    def allows(self, permission: str, city_id: uuid.UUID | None = None) -> bool:
        """Object-level check: city-scoped grants allow only their cities."""
        if permission not in self.permissions:
            return False
        cities = self.permissions[permission]
        return cities is None or (city_id is not None and city_id in cities)


class AdminAuthService:
    def __init__(
        self,
        redis: Redis,
        encryptor: FieldEncryptor,
        email: EmailSender,
        breached: BreachedPasswordChecker,
        recovery_pepper: bytes,
        admin_web_base_url: str,
    ) -> None:
        self._redis = redis
        self._limiter = RateLimiter(redis)
        self._encryptor = encryptor
        self._email = email
        self._breached = breached
        self._pepper = recovery_pepper
        self._base_url = admin_web_base_url.rstrip("/")

    # ----------------------------------------------------------------- helpers
    async def _limit(self, checks: list[tuple[Limit, str]]) -> None:
        try:
            decision = await self._limiter.hit(checks)
        except RateLimitUnavailableError as exc:
            raise errors.service_unavailable() from exc
        if not decision.allowed:
            raise errors.rate_limited(decision.retry_after_s)

    def _encrypt_secret(self, admin_id: uuid.UUID, secret: str) -> bytes:
        aad = aad_for("admin_users", "mfa_secret_enc", str(admin_id))
        return self._encryptor.encrypt(secret.encode(), aad)

    def _decrypt_secret(self, admin: AdminUser) -> str | None:
        if admin.mfa_secret_enc is None:
            return None
        aad = aad_for("admin_users", "mfa_secret_enc", str(admin.id))
        return self._encryptor.decrypt(admin.mfa_secret_enc, aad).decode()

    async def _totp_ok(self, admin: AdminUser, code: str) -> bool:
        secret = self._decrypt_secret(admin)
        if secret is None:
            return False
        step = totp.matching_step(secret, code)
        if step is None:
            return False
        # Each code works once (RFC 6238 §5.2): remember used steps past the tolerance window.
        fresh = await self._redis.set(f"admin:totp:used:{admin.id}:{step}", "1", nx=True, ex=150)
        return bool(fresh)

    async def _audit(
        self,
        session: AsyncSession,
        action: str,
        *,
        actor_id: uuid.UUID | None,
        entity_id: uuid.UUID,
        ip: str | None,
        before: Mapping[str, object] | None = None,
        after: Mapping[str, object] | None = None,
        reason: str | None = None,
        user_agent: str | None = None,
    ) -> None:
        await record(
            session,
            AuditEntry(
                actor_type="ADMIN" if actor_id else "SYSTEM",
                actor_id=actor_id,
                action=action,
                entity_type="admin_user",
                entity_id=str(entity_id),
                before_state=dict(before) if before is not None else None,
                after_state=dict(after) if after is not None else None,
                reason=reason,
                ip_address=ip,
                user_agent=user_agent[:500] if user_agent else None,
            ),
        )

    async def _new_session(
        self,
        session: AsyncSession,
        admin_id: uuid.UUID,
        *,
        mfa_verified: bool,
        ip: str | None,
        user_agent: str | None,
    ) -> tuple[str, AdminSession]:
        token = new_token()
        now = _now()
        row = AdminSession(
            id=uuid7(),
            admin_user_id=admin_id,
            token_hash=hash_token(token),
            ip_address=ip,
            user_agent=user_agent[:500] if user_agent else None,
            mfa_verified=mfa_verified,
            last_activity_at=now,
            expires_at=now + (SESSION_ABSOLUTE if mfa_verified else PRE_MFA_TTL),
        )
        session.add(row)
        await session.flush()
        return token, row

    async def _revoke_all_sessions(self, session: AsyncSession, admin_id: uuid.UUID) -> None:
        await session.execute(
            update(AdminSession)
            .where(AdminSession.admin_user_id == admin_id, AdminSession.revoked_at.is_(None))
            .values(revoked_at=_now())
        )

    async def _issue_link_token(
        self,
        session: AsyncSession,
        admin_id: uuid.UUID,
        purpose: str,
        ttl: dt.timedelta,
        created_by: uuid.UUID | None,
    ) -> str:
        now = _now()
        # Only the newest link of a purpose stays valid.
        await session.execute(
            update(AdminAuthToken)
            .where(
                AdminAuthToken.admin_user_id == admin_id,
                AdminAuthToken.purpose == purpose,
                AdminAuthToken.consumed_at.is_(None),
            )
            .values(consumed_at=now)
        )
        token = new_token()
        session.add(
            AdminAuthToken(
                id=uuid7(),
                admin_user_id=admin_id,
                purpose=purpose,
                token_hash=hash_token(token),
                expires_at=now + ttl,
                created_by=created_by,
                created_at=now,
            )
        )
        await session.flush()
        return token

    async def _valid_link(
        self, session: AsyncSession, token: str, purpose: str
    ) -> tuple[AdminAuthToken, AdminUser]:
        link = await session.scalar(
            select(AdminAuthToken)
            .where(
                AdminAuthToken.token_hash == hash_token(token), AdminAuthToken.purpose == purpose
            )
            .with_for_update()
        )
        if link is None or link.consumed_at is not None or link.expires_at <= _now():
            raise errors.link_invalid()
        admin = await session.get(AdminUser, link.admin_user_id, with_for_update=True)
        if admin is None or admin.status == "DEACTIVATED":
            raise errors.link_invalid()
        return link, admin

    async def _send_link(self, to: str, subject: str, intro: str, path: str, token: str) -> None:
        # The token goes in the URL fragment, which browsers do not send to servers or logs.
        text = (
            f"{intro}\n\n{self._base_url}{path}#token={token}\n\n"
            "If you did not expect this email, contact your Telalaki administrator."
        )
        try:
            await self._email.send(to, subject, text)
        except EmailDeliveryError:
            log.error("admin_email_failed", subject=subject)
            raise

    async def _check_password(self, password: str, email: str) -> None:
        problems = password_problems(password, email, self._breached)
        if problems:
            raise errors.weak_password(problems)

    # ----------------------------------------------------------------- login
    async def login(
        self,
        session: AsyncSession,
        *,
        email: str,
        password: str,
        ip: str | None,
        user_agent: str | None,
    ) -> tuple[str, int]:
        if ip:
            await self._limit([(LOGIN_IP_15M, ip)])
        # Failure counter per email, also for unknown emails: lockout behaves the same
        # whether or not the account exists (no enumeration).
        fail_key = f"admin:login:fail:{email_key(email)}"
        failures = int(await self._redis.get(fail_key) or 0)
        if failures >= LOCKOUT_FAILURES:
            ttl = await self._redis.ttl(fail_key)
            raise errors.rate_limited(max(int(ttl), 1))

        admin = await session.scalar(
            select(AdminUser).where(AdminUser.email == email).with_for_update()
        )
        matches, needs_rehash = await verify_password(
            admin.password_hash if admin else None, password
        )
        now = _now()
        locked = admin is not None and admin.locked_until is not None and admin.locked_until > now
        usable = (
            admin is not None
            and matches
            and not locked
            and admin.status == "ACTIVE"
            and admin.mfa_enabled_at is not None
        )
        if not usable:
            count = await self._redis.incr(fail_key)
            if count == 1:
                await self._redis.expire(fail_key, LOCKOUT_WINDOW_S)
            if admin is not None:
                admin.failed_login_count = min(admin.failed_login_count + 1, 32767)
                await self._audit(
                    session,
                    "admin.login_failed",
                    actor_id=None,
                    entity_id=admin.id,
                    ip=ip,
                    user_agent=user_agent,
                )
                if count >= LOCKOUT_FAILURES and not locked:
                    admin.locked_until = now + dt.timedelta(seconds=LOCKOUT_WINDOW_S)
                    await self._audit(
                        session,
                        "admin.locked",
                        actor_id=None,
                        entity_id=admin.id,
                        ip=ip,
                        after={"locked_until": admin.locked_until.isoformat()},
                    )
                await session.commit()
            raise errors.invalid_credentials()

        assert admin is not None
        await self._redis.delete(fail_key)
        admin.failed_login_count = 0
        admin.locked_until = None
        if needs_rehash:
            admin.password_hash = await hash_password(password)
        token, _ = await self._new_session(
            session, admin.id, mfa_verified=False, ip=ip, user_agent=user_agent
        )
        await session.commit()
        return token, int(PRE_MFA_TTL.total_seconds())

    async def verify_mfa(
        self,
        session: AsyncSession,
        *,
        mfa_token: str,
        code: str | None,
        recovery_code: str | None,
        ip: str | None,
        user_agent: str | None,
    ) -> tuple[str, AdminSession]:
        if (code is None) == (recovery_code is None):
            raise errors.mfa_invalid()
        pre = await session.scalar(
            select(AdminSession)
            .where(AdminSession.token_hash == hash_token(mfa_token))
            .with_for_update()
        )
        now = _now()
        if pre is None or pre.mfa_verified or pre.revoked_at is not None or pre.expires_at <= now:
            raise errors.unauthenticated()
        attempts_key = f"admin:mfa:attempts:{pre.id}"
        attempts = await self._redis.incr(attempts_key)
        await self._redis.expire(attempts_key, int(PRE_MFA_TTL.total_seconds()))
        admin = await session.get(AdminUser, pre.admin_user_id, with_for_update=True)
        if admin is None or admin.status != "ACTIVE" or attempts > MFA_ATTEMPTS:
            pre.revoked_at = now
            await session.commit()
            raise errors.unauthenticated()

        method = "totp"
        if code is not None:
            ok = await self._totp_ok(admin, code)
        else:
            method = "recovery_code"
            digest = recovery_codes.code_hash(self._pepper, admin.id, recovery_code or "")
            row = await session.scalar(
                select(AdminRecoveryCode)
                .where(
                    AdminRecoveryCode.admin_user_id == admin.id,
                    AdminRecoveryCode.code_hash == digest,
                    AdminRecoveryCode.used_at.is_(None),
                )
                .with_for_update()
            )
            ok = row is not None
            if row is not None:
                row.used_at = now
        if not ok:
            if attempts >= MFA_ATTEMPTS:
                pre.revoked_at = now
            await self._audit(
                session,
                "admin.mfa_failed",
                actor_id=None,
                entity_id=admin.id,
                ip=ip,
                user_agent=user_agent,
            )
            await session.commit()
            raise errors.mfa_invalid()

        pre.revoked_at = now
        token, full = await self._new_session(
            session, admin.id, mfa_verified=True, ip=ip, user_agent=user_agent
        )
        admin.last_login_at = now
        await self._audit(
            session,
            "admin.login",
            actor_id=admin.id,
            entity_id=admin.id,
            ip=ip,
            after={"method": method},
            user_agent=user_agent,
        )
        await session.commit()
        return token, full

    async def authenticate(self, session: AsyncSession, token: str) -> AdminPrincipal:
        row = (
            await session.execute(
                select(AdminSession, AdminUser)
                .join(AdminUser, AdminUser.id == AdminSession.admin_user_id)
                .where(AdminSession.token_hash == hash_token(token))
            )
        ).one_or_none()
        if row is None:
            raise errors.unauthenticated()
        admin_session, admin = row
        now = _now()
        if (
            admin_session.revoked_at is not None
            or not admin_session.mfa_verified
            or admin_session.expires_at <= now
            or admin.status != "ACTIVE"
        ):
            raise errors.unauthenticated()
        if admin_session.last_activity_at <= now - SESSION_IDLE:
            admin_session.revoked_at = now
            await session.commit()
            raise errors.unauthenticated()
        if admin_session.last_activity_at <= now - ACTIVITY_TOUCH:
            admin_session.last_activity_at = now
            await session.commit()

        rows = (
            await session.execute(
                select(Role.code, Role.name, AdminUserRole.city_id, RolePermission.permission_code)
                .join(AdminUserRole, AdminUserRole.role_id == Role.id)
                .outerjoin(RolePermission, RolePermission.role_id == Role.id)
                .where(AdminUserRole.admin_user_id == admin.id)
            )
        ).all()
        unrestricted: set[str] = set()
        scoped: dict[str, set[uuid.UUID]] = {}
        roles: dict[str, Grant] = {}
        for role_code, role_name, city_id, permission in rows:
            roles[role_code] = (role_code, role_name, city_id)
            if permission is None:
                continue
            if city_id is None:
                unrestricted.add(permission)
            else:
                scoped.setdefault(permission, set()).add(city_id)
        permissions: dict[str, frozenset[uuid.UUID] | None] = {p: None for p in unrestricted}
        for permission, cities in scoped.items():
            permissions.setdefault(permission, frozenset(cities))
        return AdminPrincipal(
            admin_id=admin.id,
            session_id=admin_session.id,
            email=admin.email,
            full_name=admin.full_name,
            session_expires_at=admin_session.expires_at,
            permissions=permissions,
            roles=tuple(sorted(roles.values(), key=lambda g: g[0])),
        )

    async def logout(self, session: AsyncSession, principal: AdminPrincipal) -> None:
        await session.execute(
            update(AdminSession)
            .where(AdminSession.id == principal.session_id)
            .values(revoked_at=_now())
        )
        await self._redis.delete(f"admin:stepup:{principal.session_id}")
        await session.commit()

    async def step_up(
        self, session: AsyncSession, principal: AdminPrincipal, code: str, ip: str | None
    ) -> None:
        """Re-authentication for highly sensitive actions (DOC-18 §3), valid 5 minutes."""
        admin = await session.get(AdminUser, principal.admin_id)
        if admin is None or not await self._totp_ok(admin, code):
            await self._audit(
                session,
                "admin.step_up_failed",
                actor_id=principal.admin_id,
                entity_id=principal.admin_id,
                ip=ip,
            )
            await session.commit()
            raise errors.mfa_invalid()
        await self._redis.set(f"admin:stepup:{principal.session_id}", "1", ex=STEP_UP_TTL_S)

    async def has_recent_step_up(self, principal: AdminPrincipal) -> bool:
        return bool(await self._redis.exists(f"admin:stepup:{principal.session_id}"))

    # ----------------------------------------------------------------- enrolment
    async def setup_start(
        self, session: AsyncSession, *, invite_token: str, password: str, ip: str | None
    ) -> tuple[str, str]:
        if ip:
            await self._limit([(SETUP_IP_15M, ip)])
        _, admin = await self._valid_link(session, invite_token, "INVITE")
        if admin.status != "INVITED":
            raise errors.link_invalid()
        await self._check_password(password, admin.email)
        secret = totp.new_secret()
        admin.password_hash = await hash_password(password)
        admin.mfa_secret_enc = self._encrypt_secret(admin.id, secret)
        admin.mfa_enabled_at = None
        await session.commit()
        return totp.provisioning_uri(secret, admin.email), secret

    async def setup_finish(
        self, session: AsyncSession, *, invite_token: str, code: str, ip: str | None
    ) -> list[str]:
        if ip:
            await self._limit([(SETUP_IP_15M, ip)])
        link, admin = await self._valid_link(session, invite_token, "INVITE")
        if admin.status != "INVITED" or admin.password_hash == UNUSABLE_PASSWORD:
            raise errors.link_invalid()
        if not await self._totp_ok(admin, code):
            raise errors.mfa_invalid()
        now = _now()
        link.consumed_at = now
        admin.status = "ACTIVE"
        admin.mfa_enabled_at = now
        admin.password_changed_at = now
        admin.failed_login_count = 0
        admin.locked_until = None
        codes = recovery_codes.generate()
        await session.execute(
            delete(AdminRecoveryCode).where(AdminRecoveryCode.admin_user_id == admin.id)
        )
        for c in codes:
            session.add(
                AdminRecoveryCode(
                    id=uuid7(),
                    admin_user_id=admin.id,
                    code_hash=recovery_codes.code_hash(self._pepper, admin.id, c),
                )
            )
        await self._audit(
            session, "admin.mfa_enrolled", actor_id=admin.id, entity_id=admin.id, ip=ip
        )
        await session.commit()
        return codes

    # ----------------------------------------------------------------- password reset
    async def forgot_password(self, session: AsyncSession, *, email: str, ip: str | None) -> None:
        checks = [(FORGOT_EMAIL_1H, email_key(email))]
        if ip:
            checks.append((FORGOT_IP_1H, ip))
        await self._limit(checks)
        admin = await session.scalar(select(AdminUser).where(AdminUser.email == email))
        if admin is None or admin.status != "ACTIVE" or admin.mfa_enabled_at is None:
            return  # same response either way (no account enumeration)
        token = await self._issue_link_token(session, admin.id, "PASSWORD_RESET", RESET_TTL, None)
        await self._audit(
            session, "admin.password_reset_requested", actor_id=None, entity_id=admin.id, ip=ip
        )
        await session.commit()
        # Logged by _send_link; the response must not reveal whether the account exists.
        with contextlib.suppress(EmailDeliveryError):
            await self._send_link(
                admin.email,
                "Reset your Telalaki admin password",
                "Use this link within 30 minutes to set a new password:",
                "/reset-password",
                token,
            )

    async def reset_password(
        self, session: AsyncSession, *, token: str, password: str, ip: str | None
    ) -> None:
        link, admin = await self._valid_link(session, token, "PASSWORD_RESET")
        if admin.status != "ACTIVE":
            raise errors.link_invalid()
        await self._check_password(password, admin.email)
        now = _now()
        link.consumed_at = now
        admin.password_hash = await hash_password(password)
        admin.password_changed_at = now
        admin.failed_login_count = 0
        admin.locked_until = None
        await self._redis.delete(f"admin:login:fail:{email_key(admin.email)}")
        await self._revoke_all_sessions(session, admin.id)
        await self._audit(session, "admin.password_reset", actor_id=None, entity_id=admin.id, ip=ip)
        await session.commit()

    # ----------------------------------------------------------------- admin management
    async def _resolve_grants(
        self, session: AsyncSession, grants: list[RoleGrantIn]
    ) -> list[tuple[Role, uuid.UUID | None]]:
        codes = {g.role for g in grants}
        if len(codes) != len(grants):
            raise _field_error("roles", "duplicate_role", "Each role can be granted once.")
        found = {
            r.code: r for r in (await session.scalars(select(Role).where(Role.code.in_(codes))))
        }
        resolved = []
        for g in grants:
            role = found.get(g.role)
            if role is None:
                raise _field_error("roles", "unknown_role", f"Unknown role {g.role}.")
            if role.code == SUPER_ADMIN and g.city_id is not None:
                raise _field_error(
                    "roles", "super_admin_city", "Super Admin cannot be limited to a city."
                )
            if g.city_id is not None and not await is_active_city(session, g.city_id):
                raise _field_error("roles", "unknown_city", "Unknown or inactive city.")
            resolved.append((role, g.city_id))
        return resolved

    async def _active_super_admins(self, session: AsyncSession) -> int:
        query = (
            select(func.count(func.distinct(AdminUser.id)))
            .join(AdminUserRole, AdminUserRole.admin_user_id == AdminUser.id)
            .join(Role, Role.id == AdminUserRole.role_id)
            .where(Role.code == SUPER_ADMIN, AdminUser.status == "ACTIVE")
        )
        return int(await session.scalar(query) or 0)

    async def _set_roles(
        self,
        session: AsyncSession,
        admin_id: uuid.UUID,
        grants: list[tuple[Role, uuid.UUID | None]],
        granted_by: uuid.UUID | None,
    ) -> None:
        await session.execute(delete(AdminUserRole).where(AdminUserRole.admin_user_id == admin_id))
        for role, city_id in grants:
            session.add(
                AdminUserRole(
                    admin_user_id=admin_id, role_id=role.id, city_id=city_id, granted_by=granted_by
                )
            )
        await session.flush()

    async def role_grants(self, session: AsyncSession, admin_id: uuid.UUID) -> list[Grant]:
        rows = (
            await session.execute(
                select(Role.code, Role.name, AdminUserRole.city_id)
                .join(AdminUserRole, AdminUserRole.role_id == Role.id)
                .where(AdminUserRole.admin_user_id == admin_id)
                .order_by(Role.code)
            )
        ).all()
        return [(r.code, r.name, r.city_id) for r in rows]

    @staticmethod
    def _grants_state(grants: list[Grant]) -> list[list[str | None]]:
        return [[code, str(city) if city else None] for code, _, city in grants]

    async def invite(
        self,
        session: AsyncSession,
        actor: AdminPrincipal | None,
        *,
        email: str,
        full_name: str,
        phone_e164: str | None,
        grants: list[RoleGrantIn],
        ip: str | None,
        send_email: bool = True,
    ) -> tuple[AdminUser, str]:
        """Create an INVITED admin with roles and a 72 h invite link. ``actor`` is None only
        for the first-admin bootstrap command."""
        resolved = await self._resolve_grants(session, grants)
        admin = AdminUser(
            id=uuid7(),
            email=email,
            full_name=full_name,
            phone_e164=phone_e164,
            password_hash=UNUSABLE_PASSWORD,
            status="INVITED",
        )
        session.add(admin)
        try:
            await session.flush()
        except IntegrityError as exc:
            await session.rollback()
            raise _field_error(
                "email",
                "in_use",
                "An admin with this email exists.",
                status=409,
                top="EMAIL_IN_USE",
            ) from exc
        actor_id = actor.admin_id if actor else None
        await self._set_roles(session, admin.id, resolved, actor_id)
        token = await self._issue_link_token(session, admin.id, "INVITE", INVITE_TTL, actor_id)
        await self._audit(
            session,
            "admin.invited",
            actor_id=actor_id,
            entity_id=admin.id,
            ip=ip,
            after={
                "email": email,
                "roles": self._grants_state([(r.code, r.name, c) for r, c in resolved]),
            },
        )
        await session.commit()
        if send_email:
            await self._send_invite(admin.email, token)
        return admin, token

    async def _send_invite(self, to: str, token: str) -> None:
        await self._send_link(
            to,
            "Your Telalaki admin account",
            "You have been invited to the Telalaki admin portal. Set your password and "
            "authenticator app within 72 hours:",
            "/invite",
            token,
        )

    async def update_admin(
        self,
        session: AsyncSession,
        actor: AdminPrincipal,
        admin_id: uuid.UUID,
        *,
        full_name: str | None,
        status: str | None,
        grants: list[RoleGrantIn] | None,
        ip: str | None,
    ) -> AdminUser:
        admin = await session.get(AdminUser, admin_id, with_for_update=True)
        if admin is None:
            raise _not_found()
        if admin_id == actor.admin_id and (status == "DEACTIVATED" or grants is not None):
            raise _field_error(
                "id",
                "self_change",
                "You cannot deactivate yourself or change your own roles.",
                status=409,
                top="SELF_CHANGE_NOT_ALLOWED",
            )
        before = {
            "full_name": admin.full_name,
            "status": admin.status,
            "roles": self._grants_state(await self.role_grants(session, admin_id)),
        }
        if full_name is not None:
            admin.full_name = full_name
        if grants is not None:
            resolved = await self._resolve_grants(session, grants)
            await self._set_roles(session, admin_id, resolved, actor.admin_id)
        if status is not None and status != admin.status:
            if status == "ACTIVE" and admin.mfa_enabled_at is None:
                raise _field_error(
                    "status",
                    "not_enrolled",
                    "This admin has not completed enrolment.",
                    status=409,
                    top="INVALID_STATE_TRANSITION",
                )
            admin.status = status
            if status == "DEACTIVATED":
                await self._revoke_all_sessions(session, admin_id)
        await session.flush()
        if await self._active_super_admins(session) == 0:
            await session.rollback()
            raise _field_error(
                "roles",
                "last_super_admin",
                "At least one active Super Admin must remain.",
                status=409,
                top="LAST_SUPER_ADMIN",
            )
        after = {
            "full_name": admin.full_name,
            "status": admin.status,
            "roles": self._grants_state(await self.role_grants(session, admin_id)),
        }
        await self._audit(
            session,
            "admin.updated",
            actor_id=actor.admin_id,
            entity_id=admin_id,
            ip=ip,
            before=before,
            after=after,
        )
        await session.commit()
        return admin

    async def reset_mfa(
        self,
        session: AsyncSession,
        actor: AdminPrincipal,
        admin_id: uuid.UUID,
        *,
        reason: str,
        ip: str | None,
    ) -> None:
        """FR-AUTH-07: Super Admin only, audited with a reason. The admin re-enrols through a
        new invite link (new password and authenticator)."""
        if admin_id == actor.admin_id:
            raise _field_error(
                "id",
                "self_change",
                "Another Super Admin must reset your MFA.",
                status=409,
                top="SELF_CHANGE_NOT_ALLOWED",
            )
        admin = await session.get(AdminUser, admin_id, with_for_update=True)
        if admin is None or admin.status == "DEACTIVATED":
            raise _not_found()
        before = admin.status
        admin.mfa_secret_enc = None
        admin.mfa_enabled_at = None
        admin.password_hash = UNUSABLE_PASSWORD
        admin.status = "INVITED"
        await session.execute(
            delete(AdminRecoveryCode).where(AdminRecoveryCode.admin_user_id == admin_id)
        )
        await self._revoke_all_sessions(session, admin_id)
        await session.flush()
        if await self._active_super_admins(session) == 0:
            await session.rollback()
            raise _field_error(
                "id",
                "last_super_admin",
                "At least one active Super Admin must remain.",
                status=409,
                top="LAST_SUPER_ADMIN",
            )
        token = await self._issue_link_token(
            session, admin_id, "INVITE", INVITE_TTL, actor.admin_id
        )
        await self._audit(
            session,
            "admin.mfa_reset",
            actor_id=actor.admin_id,
            entity_id=admin_id,
            ip=ip,
            before={"status": before},
            after={"status": "INVITED"},
            reason=reason,
        )
        await session.commit()
        await self._send_invite(admin.email, token)

    async def audit_denial(
        self,
        session: AsyncSession,
        principal: AdminPrincipal,
        permission: str,
        path: str,
        ip: str | None,
    ) -> None:
        """TC-ADM-005: a refused permission is recorded."""
        await record(
            session,
            AuditEntry(
                actor_type="ADMIN",
                actor_id=principal.admin_id,
                action="admin.permission_denied",
                entity_type="permission",
                entity_id=permission,
                after_state={"path": path},
                ip_address=ip,
            ),
        )
        await session.commit()
