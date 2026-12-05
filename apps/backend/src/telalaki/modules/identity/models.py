"""Customer/driver identity: one users row per phone number (FR-AUTH-04), app devices,
refresh-token sessions and OTP challenges (DOC-09 §3, DOC-18 §3)."""

import datetime as dt
import uuid

from sqlalchemy import (
    CHAR,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    SmallInteger,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import CITEXT, INET, UUID
from sqlalchemy.orm import Mapped, mapped_column

from telalaki.core.db import Base
from telalaki.core.models_base import CreatedAt, UpdatedAt, UuidPk, one_of

APPS = ("CUSTOMER", "DRIVER")
USER_STATUSES = ("ACTIVE", "SUSPENDED", "DELETION_REQUESTED", "ANONYMISED")
OTP_PURPOSES = ("LOGIN", "PHONE_CHANGE", "PAYOUT_METHOD_CHANGE", "ACCOUNT_DELETION")
CONSENT_DOCUMENTS = ("TERMS", "PRIVACY")


class User(Base):
    __tablename__ = "users"
    __table_args__ = (
        CheckConstraint(r"phone_e164 ~ '^\+[1-9][0-9]{7,14}$'", name="phone_e164"),
        CheckConstraint("char_length(full_name) BETWEEN 2 AND 100", name="full_name"),
        CheckConstraint(one_of("status", USER_STATUSES), name="status"),
        Index("ux_users_email", "email", unique=True, postgresql_where=text("email IS NOT NULL")),
    )
    id: Mapped[UuidPk]
    phone_e164: Mapped[str] = mapped_column(Text, unique=True)
    country_code: Mapped[str] = mapped_column(CHAR(2), ForeignKey("countries.code"))
    full_name: Mapped[str | None] = mapped_column(Text)
    email: Mapped[str | None] = mapped_column(CITEXT)
    language_code: Mapped[str] = mapped_column(
        ForeignKey("languages.code"), server_default=text("'am'")
    )
    profile_photo_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("files.id"))
    status: Mapped[str] = mapped_column(Text, server_default=text("'ACTIVE'"))
    phone_verified_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    last_login_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


class OtpChallenge(Base):
    __tablename__ = "otp_challenges"
    __table_args__ = (
        CheckConstraint(one_of("purpose", OTP_PURPOSES), name="purpose"),
        CheckConstraint(one_of("app", APPS), name="app"),
        Index("ix_otp_phone_created", "phone_e164", text("created_at DESC")),
    )
    id: Mapped[UuidPk]
    phone_e164: Mapped[str] = mapped_column(Text)
    purpose: Mapped[str] = mapped_column(Text)
    app: Mapped[str] = mapped_column(Text)
    code_hash: Mapped[str] = mapped_column(Text)
    attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    max_attempts: Mapped[int] = mapped_column(SmallInteger, server_default=text("5"))
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    consumed_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    ip_address: Mapped[str | None] = mapped_column(INET)
    device_id: Mapped[str | None] = mapped_column(Text)
    provider_message_id: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class Device(Base):
    __tablename__ = "devices"
    __table_args__ = (
        CheckConstraint(one_of("app", APPS), name="app"),
        CheckConstraint(one_of("platform", ("ANDROID", "IOS")), name="platform"),
        UniqueConstraint("user_id", "app", "device_install_id"),
    )
    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    app: Mapped[str] = mapped_column(Text)
    platform: Mapped[str] = mapped_column(Text)
    device_install_id: Mapped[str] = mapped_column(Text)
    model: Mapped[str | None] = mapped_column(Text)
    os_version: Mapped[str | None] = mapped_column(Text)
    app_version: Mapped[str | None] = mapped_column(Text)
    push_token: Mapped[str | None] = mapped_column(Text)
    push_token_updated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    last_seen_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[CreatedAt]


class Session(Base):
    __tablename__ = "sessions"
    __table_args__ = (
        CheckConstraint(one_of("app", APPS), name="app"),
        Index("ix_sessions_user", "user_id", postgresql_where=text("revoked_at IS NULL")),
        Index("ix_sessions_family", "family_id"),
    )
    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    device_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("devices.id"))
    app: Mapped[str] = mapped_column(Text)
    family_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True))
    refresh_token_hash: Mapped[str] = mapped_column(Text, unique=True)
    expires_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True))
    rotated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True))
    revoke_reason: Mapped[str | None] = mapped_column(Text)
    ip_address: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[CreatedAt]


class UserConsent(Base):
    """Accepted version of the Terms of Service / Privacy Notice per app (DOC-11 CS-05).
    Addition to the reference schema, recorded in DOC-09 §10."""

    __tablename__ = "user_consents"
    __table_args__ = (
        CheckConstraint(one_of("app", APPS), name="app"),
        CheckConstraint(one_of("document", CONSENT_DOCUMENTS), name="document"),
        CheckConstraint("char_length(version) BETWEEN 1 AND 32", name="version"),
        UniqueConstraint("user_id", "app", "document", "version"),
    )
    id: Mapped[UuidPk]
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    app: Mapped[str] = mapped_column(Text)
    document: Mapped[str] = mapped_column(Text)
    version: Mapped[str] = mapped_column(Text)
    accepted_at: Mapped[dt.datetime] = mapped_column(
        DateTime(timezone=True), server_default=text("now()")
    )
    ip_address: Mapped[str | None] = mapped_column(INET)
