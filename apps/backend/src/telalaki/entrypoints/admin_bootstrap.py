"""Create the first Super Admin (operator command; there are no default credentials).

    python -m telalaki.entrypoints.admin_bootstrap --email ops@example.et --name "Full Name"

Refuses if any Super Admin already exists. Prints a single-use invite link (valid 72 h)
to standard output for the operator to hand over securely; the admin then sets a password
and enrols TOTP. The invite is recorded in the audit log with the SYSTEM actor.
"""

import argparse
import asyncio
import sys

from redis.asyncio import Redis
from sqlalchemy import func, select

from telalaki.core import db
from telalaki.core.config import get_settings
from telalaki.entrypoints import schema
from telalaki.modules.admin.deps import build_admin_static
from telalaki.modules.admin.models import AdminUser, AdminUserRole, Role
from telalaki.modules.admin.rbac import SUPER_ADMIN
from telalaki.modules.admin.schemas import AdminInviteIn, RoleGrantIn
from telalaki.modules.admin.service import AdminAuthService


async def bootstrap(email: str, name: str) -> str:
    assert schema.MODEL_MODULES
    settings = get_settings()
    if settings.redis_url is None:
        raise SystemExit("REDIS_URL is required")
    body = AdminInviteIn(email=email, full_name=name, roles=[RoleGrantIn(role=SUPER_ADMIN)])
    static = build_admin_static(settings)
    engine = db.create_engine(settings.database_url.get_secret_value())
    redis = Redis.from_url(settings.redis_url.get_secret_value(), decode_responses=True)
    try:
        async with db.create_session_factory(engine)() as session:
            existing = await session.scalar(
                select(func.count())
                .select_from(AdminUser)
                .join(AdminUserRole, AdminUserRole.admin_user_id == AdminUser.id)
                .join(Role, Role.id == AdminUserRole.role_id)
                .where(Role.code == SUPER_ADMIN, AdminUser.status != "DEACTIVATED")
            )
            if existing:
                raise SystemExit("A Super Admin already exists; use the admin portal to invite.")
            service = AdminAuthService(
                redis,
                static.encryptor,
                static.email,
                static.breached,
                static.recovery_pepper,
                static.admin_web_base_url,
            )
            _, token = await service.invite(
                session,
                None,
                email=body.email,
                full_name=body.full_name,
                phone_e164=None,
                grants=body.roles,
                ip=None,
                send_email=False,
            )
    finally:
        await redis.aclose()
        await engine.dispose()
    return f"{static.admin_web_base_url.rstrip('/')}/invite#token={token}"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--email", required=True)
    parser.add_argument("--name", required=True)
    args = parser.parse_args()
    link = asyncio.run(bootstrap(args.email, args.name))
    sys.stdout.write(f"Invite link (single use, valid 72 h):\n{link}\n")


if __name__ == "__main__":
    main()
