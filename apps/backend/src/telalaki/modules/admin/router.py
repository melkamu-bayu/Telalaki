"""Admin API under /v1/admin (API-200…206, API-290, API-291). Called by the admin web
BFF, never directly by browsers (DOC-10 §3)."""

import uuid

from fastapi import APIRouter, Header, Request, Response, status
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from telalaki.core.deps import DbSession, client_ip
from telalaki.modules.admin.deps import (
    AdminPrincipalDep,
    AdminServiceDep,
    BearerToken,
    ManageAdmins,
    StepUp,
)
from telalaki.modules.admin.models import AdminUser, Role, RolePermission
from telalaki.modules.admin.schemas import (
    AdminInviteIn,
    AdminMeOut,
    AdminUpdateIn,
    AdminUserOut,
    ForgotIn,
    LoginIn,
    LoginOut,
    MfaVerifyIn,
    RecoveryCodesOut,
    ResetIn,
    RoleGrantOut,
    RoleOut,
    SessionOut,
    SetupFinishIn,
    SetupStartIn,
    SetupStartOut,
    StepUpIn,
)
from telalaki.modules.admin.service import SESSION_IDLE, AdminAuthService, Grant

router = APIRouter(prefix="/v1/admin", tags=["admin"])
NO_STORE = {"Cache-Control": "no-store", "Pragma": "no-cache"}
UserAgent = Header(default=None, alias="User-Agent", max_length=1000)


class MfaResetIn(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    reason: str = Field(min_length=5, max_length=500)


def _grants(grants: list[Grant] | tuple[Grant, ...]) -> list[RoleGrantOut]:
    return [RoleGrantOut(role=c, name=n, city_id=city) for c, n, city in grants]


async def _admin_out(
    session: DbSession, service: AdminAuthService, admin: AdminUser
) -> AdminUserOut:
    return AdminUserOut(
        id=admin.id,
        email=admin.email,
        full_name=admin.full_name,
        status=admin.status,
        mfa_enabled=admin.mfa_enabled_at is not None,
        roles=_grants(await service.role_grants(session, admin.id)),
        last_login_at=admin.last_login_at,
        created_at=admin.created_at,
    )


# ------------------------------------------------------------------ authentication
@router.post("/auth/login")
async def login(
    body: LoginIn,
    request: Request,
    response: Response,
    session: DbSession,
    service: AdminServiceDep,
    user_agent: str | None = UserAgent,
) -> LoginOut:
    token, expires_in = await service.login(
        session,
        email=body.email,
        password=body.password,
        ip=client_ip(request),
        user_agent=user_agent,
    )
    response.headers.update(NO_STORE)
    return LoginOut(mfa_token=token, expires_in=expires_in)


@router.post("/auth/mfa/verify")
async def verify_mfa(
    body: MfaVerifyIn,
    token: BearerToken,
    request: Request,
    response: Response,
    session: DbSession,
    service: AdminServiceDep,
    user_agent: str | None = UserAgent,
) -> SessionOut:
    session_token, row = await service.verify_mfa(
        session,
        mfa_token=token,
        code=body.code,
        recovery_code=body.recovery_code,
        ip=client_ip(request),
        user_agent=user_agent,
    )
    response.headers.update(NO_STORE)
    return SessionOut(
        session_token=session_token,
        expires_at=row.expires_at,
        idle_timeout_s=int(SESSION_IDLE.total_seconds()),
    )


@router.post("/auth/mfa/setup/start")
async def mfa_setup_start(
    body: SetupStartIn,
    request: Request,
    response: Response,
    session: DbSession,
    service: AdminServiceDep,
) -> SetupStartOut:
    uri, secret = await service.setup_start(
        session, invite_token=body.invite_token, password=body.password, ip=client_ip(request)
    )
    response.headers.update(NO_STORE)
    return SetupStartOut(otpauth_uri=uri, secret=secret)


@router.post("/auth/mfa/setup")
async def mfa_setup_finish(
    body: SetupFinishIn,
    request: Request,
    response: Response,
    session: DbSession,
    service: AdminServiceDep,
) -> RecoveryCodesOut:
    codes = await service.setup_finish(
        session, invite_token=body.invite_token, code=body.code, ip=client_ip(request)
    )
    response.headers.update(NO_STORE)
    return RecoveryCodesOut(recovery_codes=codes)


@router.post("/auth/mfa/step-up", status_code=status.HTTP_204_NO_CONTENT)
async def step_up(
    body: StepUpIn,
    principal: AdminPrincipalDep,
    request: Request,
    session: DbSession,
    service: AdminServiceDep,
) -> None:
    await service.step_up(session, principal, body.code, client_ip(request))


@router.post("/auth/logout", status_code=status.HTTP_204_NO_CONTENT)
async def logout(
    principal: AdminPrincipalDep, session: DbSession, service: AdminServiceDep
) -> None:
    await service.logout(session, principal)


@router.post("/auth/password/forgot", status_code=status.HTTP_202_ACCEPTED)
async def forgot_password(
    body: ForgotIn, request: Request, session: DbSession, service: AdminServiceDep
) -> dict[str, str]:
    await service.forgot_password(session, email=body.email, ip=client_ip(request))
    return {"status": "If the account exists, a reset link has been sent."}


@router.post("/auth/password/reset", status_code=status.HTTP_204_NO_CONTENT)
async def reset_password(
    body: ResetIn, request: Request, session: DbSession, service: AdminServiceDep
) -> None:
    await service.reset_password(
        session, token=body.token, password=body.password, ip=client_ip(request)
    )


@router.get("/me")
async def me(principal: AdminPrincipalDep) -> AdminMeOut:
    return AdminMeOut(
        id=principal.admin_id,
        email=principal.email,
        full_name=principal.full_name,
        roles=_grants(principal.roles),
        permissions=sorted(principal.permissions),
        session_expires_at=principal.session_expires_at,
        idle_timeout_s=int(SESSION_IDLE.total_seconds()),
    )


# ------------------------------------------------------------------ admin users and roles
@router.get("/admin-users")
async def list_admins(
    _: ManageAdmins, session: DbSession, service: AdminServiceDep
) -> list[AdminUserOut]:
    admins = (await session.scalars(select(AdminUser).order_by(AdminUser.created_at))).all()
    return [await _admin_out(session, service, a) for a in admins]


@router.post("/admin-users", status_code=status.HTTP_201_CREATED)
async def invite_admin(
    body: AdminInviteIn,
    actor: ManageAdmins,
    _step_up: StepUp,
    request: Request,
    session: DbSession,
    service: AdminServiceDep,
) -> AdminUserOut:
    admin, _ = await service.invite(
        session,
        actor,
        email=body.email,
        full_name=body.full_name,
        phone_e164=body.phone_e164,
        grants=body.roles,
        ip=client_ip(request),
    )
    return await _admin_out(session, service, admin)


@router.patch("/admin-users/{admin_id}")
async def update_admin(
    admin_id: uuid.UUID,
    body: AdminUpdateIn,
    actor: ManageAdmins,
    _step_up: StepUp,
    request: Request,
    session: DbSession,
    service: AdminServiceDep,
) -> AdminUserOut:
    admin = await service.update_admin(
        session,
        actor,
        admin_id,
        full_name=body.full_name,
        status=body.status,
        grants=body.roles,
        ip=client_ip(request),
    )
    return await _admin_out(session, service, admin)


@router.post("/admin-users/{admin_id}/mfa-reset", status_code=status.HTTP_202_ACCEPTED)
async def reset_admin_mfa(
    admin_id: uuid.UUID,
    body: MfaResetIn,
    actor: ManageAdmins,
    _step_up: StepUp,
    request: Request,
    session: DbSession,
    service: AdminServiceDep,
) -> dict[str, str]:
    await service.reset_mfa(session, actor, admin_id, reason=body.reason, ip=client_ip(request))
    return {"status": "MFA reset; a new invite link was sent."}


@router.get("/roles")
async def list_roles(_: ManageAdmins, session: DbSession) -> list[RoleOut]:
    roles = (await session.scalars(select(Role).order_by(Role.code))).all()
    grants = (
        await session.execute(select(RolePermission.role_id, RolePermission.permission_code))
    ).all()
    by_role: dict[uuid.UUID, list[str]] = {}
    for role_id, permission in grants:
        by_role.setdefault(role_id, []).append(permission)
    return [
        RoleOut(
            code=r.code,
            name=r.name,
            is_system=r.is_system,
            permissions=sorted(by_role.get(r.id, [])),
        )
        for r in roles
    ]
