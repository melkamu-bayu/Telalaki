"""Admin identity and RBAC (DOC-09 §3, DOC-18 §3-4). Separate from customer/driver users.

``admin_auth_tokens`` and ``admin_recovery_codes`` are additions to the reference schema
(recorded in DOC-09): single-use invite/password-reset links (FR-AUTH-06/07) and hashed
TOTP recovery codes (DOC-18 §3).
"""

import datetime as dt
import uuid

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    LargeBinary,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT, INET
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

ADMIN_STATUSES = ("INVITED", "ACTIVE", "LOCKED", "DEACTIVATED")
ADMIN_TOKEN_PURPOSES = ("INVITE", "PASSWORD_RESET")


class AdminUser(Base):
    __tablename__ = "admin_users"
    __table_args__ = (CheckConstraint(one_of("status", ADMIN_STATUSES), name="status"),)
    id: Mapped[UuidPk]
    email: Mapped[str] = mapped_column(CITEXT, unique=True)
    full_name: Mapped[str] = mapped_column(Text)
    phone_e164: Mapped[str | None] = mapped_column(Text)
    password_hash: Mapped[str] = mapped_column(Text)
    mfa_secret_enc: Mapped[bytes | None] = mapped_column(LargeBinary)
    mfa_enabled_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text, server_default=text("'ACTIVE'"))
    failed_login_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    locked_until: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    password_changed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class Role(Base):
    __tablename__ = "roles"
    id: Mapped[UuidPk]
    code: Mapped[str] = mapped_column(Text, unique=True)
    name: Mapped[str] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)
    is_system: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))


class Permission(Base):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(Text, primary_key=True)
    module: Mapped[str] = mapped_column(Text)
    description: Mapped[str] = mapped_column(Text)


class RolePermission(Base):
    __tablename__ = "role_permissions"
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True
    )
    permission_code: Mapped[str] = mapped_column(ForeignKey("permissions.code"), primary_key=True)


class AdminUserRole(Base):
    __tablename__ = "admin_user_roles"
    admin_user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("admin_users.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"), primary_key=True)
    city_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("cities.id"))  # NULL = all
    granted_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    granted_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )


class AdminSession(Base):
    __tablename__ = "admin_sessions"
    id: Mapped[UuidPk]
    admin_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id"))
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    ip_address: Mapped[str | None] = mapped_column(INET)
    user_agent: Mapped[str | None] = mapped_column(Text)
    mfa_verified: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    last_activity_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class AdminAuthToken(Base):
    """Single-use invite or password-reset link; only the SHA-256 of the token is stored."""

    __tablename__ = "admin_auth_tokens"
    __table_args__ = (
        CheckConstraint(one_of("purpose", ADMIN_TOKEN_PURPOSES), name="purpose"),
        CheckConstraint("expires_at > created_at", name="expiry_after_creation"),
        Index(
            "ix_admin_auth_tokens_open",
            "admin_user_id",
            "purpose",
            postgresql_where=text("consumed_at IS NULL"),
        ),
    )
    id: Mapped[UuidPk]
    admin_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id"))
    purpose: Mapped[str] = mapped_column(Text)
    token_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("admin_users.id"))
    created_at: Mapped[CreatedAt]


class AdminRecoveryCode(Base):
    """One of an admin's TOTP recovery codes (10 per enrolment), stored hashed."""

    __tablename__ = "admin_recovery_codes"
    __table_args__ = (UniqueConstraint("admin_user_id", "code_hash"),)
    id: Mapped[UuidPk]
    admin_user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("admin_users.id"))
    code_hash: Mapped[str] = mapped_column(Text)
    used_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]
