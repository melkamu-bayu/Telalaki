"""Identity, admin/RBAC, audit and outbox foundation for Milestone 2 (DOC-09 §3).

Generated from the models and reviewed against docs/05-database-design/schema.sql.
Additions to the reference schema (recorded in DOC-09): ``admin_auth_tokens`` and
``admin_recovery_codes``. ``audit_logs`` is append-only for the application role
(``telalaki.core.db_grants``). Seeds the reference rows from DOC-09 §12 that identity
needs: languages en/am, country ET and the city Addis Ababa.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

from telalaki.core.config import get_settings
from telalaki.core.db_grants import APPEND_ONLY_TABLES, app_table_grants_sql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# Fixed id so every environment refers to the same city row.
ADDIS_ABABA_CITY_ID = "01a24767-e9ef-72dd-8284-95d23f8c37f2"


def _seed_reference_data() -> None:
    op.execute(
        "INSERT INTO languages (code, name, native_name) VALUES "
        "('en', 'English', 'English'), ('am', 'Amharic', 'አማርኛ')"
    )
    op.execute(
        sa.text(
            "INSERT INTO countries (code, name, currency, phone_prefix, phone_regex, "
            "default_language, timezone) VALUES ('ET', 'Ethiopia', 'ETB', '+251', "
            ":phone_regex, 'am', 'Africa/Addis_Ababa')"
        ).bindparams(phone_regex=r"^\+251[79]\d{8}$")
    )
    op.execute(
        sa.text(
            "INSERT INTO cities (id, country_code, name_en, name_am, center) VALUES "
            "(CAST(:id AS uuid), 'ET', 'Addis Ababa', 'አዲስ አበባ', "
            "ST_GeogFromText('SRID=4326;POINT(38.7400 9.0300)'))"
        ).bindparams(id=ADDIS_ABABA_CITY_ID)
    )


def upgrade() -> None:
    op.create_table(
        "admin_users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("email", postgresql.CITEXT(), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=False),
        sa.Column("phone_e164", sa.Text(), nullable=True),
        sa.Column("password_hash", sa.Text(), nullable=False),
        sa.Column("mfa_secret_enc", sa.LargeBinary(), nullable=True),
        sa.Column("mfa_enabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'ACTIVE'"), nullable=False),
        sa.Column(
            "failed_login_count", sa.SmallInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("locked_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("password_changed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "status IN ('INVITED','ACTIVE','LOCKED','DEACTIVATED')",
            name=op.f("ck_admin_users_status"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_users")),
        sa.UniqueConstraint("email", name=op.f("uq_admin_users_email")),
    )
    op.create_table(
        "audit_logs",
        sa.Column("id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column(
            "occurred_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("action", sa.Text(), nullable=False),
        sa.Column("entity_type", sa.Text(), nullable=False),
        sa.Column("entity_id", sa.Text(), nullable=False),
        sa.Column("before_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("after_state", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("request_id", sa.Text(), nullable=True),
        sa.Column("prev_hash", sa.CHAR(length=64), nullable=True),
        sa.Column("row_hash", sa.CHAR(length=64), nullable=False),
        sa.CheckConstraint(
            "actor_type IN ('ADMIN','CUSTOMER','DRIVER','SYSTEM')",
            name=op.f("ck_audit_logs_actor_type"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_audit_logs")),
    )
    op.create_index(
        "ix_audit_actor",
        "audit_logs",
        ["actor_id", sa.literal_column("occurred_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_audit_entity",
        "audit_logs",
        ["entity_type", "entity_id", sa.literal_column("occurred_at DESC")],
        unique=False,
    )
    op.create_table(
        "files",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("owner_user_id", sa.UUID(), nullable=True),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("storage_key", sa.Text(), nullable=False),
        sa.Column("content_type", sa.Text(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column("sha256", sa.CHAR(length=64), nullable=True),
        sa.Column("scan_status", sa.Text(), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'PENDING_UPLOAD'"), nullable=False),
        sa.Column("captured_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "captured_location",
            Geography(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
            ),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose IN ('PROFILE_PHOTO','DRIVER_SELFIE','DRIVER_DOCUMENT','VEHICLE_DOCUMENT',"
            "'VEHICLE_PHOTO','CARGO_PHOTO','PICKUP_PHOTO','DELIVERY_PHOTO','SIGNATURE',"
            "'TICKET_ATTACHMENT','RECEIPT','REPORT_EXPORT')",
            name=op.f("ck_files_purpose"),
        ),
        sa.CheckConstraint(
            "scan_status IN ('PENDING','CLEAN','INFECTED','FAILED')",
            name=op.f("ck_files_scan_status"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING_UPLOAD','UPLOADED','ATTACHED','DELETED')",
            name=op.f("ck_files_status"),
        ),
        sa.CheckConstraint(
            "size_bytes > 0 AND size_bytes <= 10485760", name=op.f("ck_files_size_bytes")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_files")),
        sa.UniqueConstraint("storage_key", name=op.f("uq_files_storage_key")),
    )
    op.create_index("ix_files_owner", "files", ["owner_user_id"], unique=False)
    op.create_table(
        "languages",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("native_name", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_languages")),
    )
    op.create_table(
        "otp_challenges",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("phone_e164", sa.Text(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("app", sa.Text(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("max_attempts", sa.SmallInteger(), server_default=sa.text("5"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("device_id", sa.Text(), nullable=True),
        sa.Column("provider_message_id", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("app IN ('CUSTOMER','DRIVER')", name=op.f("ck_otp_challenges_app")),
        sa.CheckConstraint(
            "purpose IN ('LOGIN','PHONE_CHANGE','PAYOUT_METHOD_CHANGE')",
            name=op.f("ck_otp_challenges_purpose"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_otp_challenges")),
    )
    op.create_index(
        "ix_otp_phone_created",
        "otp_challenges",
        ["phone_e164", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "outbox_events",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("aggregate_type", sa.Text(), nullable=False),
        sa.Column("aggregate_id", sa.UUID(), nullable=False),
        sa.Column("event_type", sa.Text(), nullable=False),
        sa.Column("payload", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_outbox_events")),
    )
    op.create_index(
        "ix_outbox_unprocessed",
        "outbox_events",
        ["created_at"],
        unique=False,
        postgresql_where=sa.text("processed_at IS NULL"),
    )
    op.create_table(
        "permissions",
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("module", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_permissions")),
    )
    op.create_table(
        "roles",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("is_system", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("code", name=op.f("uq_roles_code")),
    )
    op.create_table(
        "admin_auth_tokens",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("admin_user_id", sa.UUID(), nullable=False),
        sa.Column("purpose", sa.Text(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "purpose IN ('INVITE','PASSWORD_RESET')", name=op.f("ck_admin_auth_tokens_purpose")
        ),
        sa.CheckConstraint(
            "expires_at > created_at", name=op.f("ck_admin_auth_tokens_expiry_after_creation")
        ),
        sa.ForeignKeyConstraint(
            ["admin_user_id"], ["admin_users.id"], name=op.f("fk_admin_auth_tokens_admin_user_id")
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["admin_users.id"], name=op.f("fk_admin_auth_tokens_created_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_auth_tokens")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_admin_auth_tokens_token_hash")),
    )
    op.create_index(
        "ix_admin_auth_tokens_open",
        "admin_auth_tokens",
        ["admin_user_id", "purpose"],
        unique=False,
        postgresql_where=sa.text("consumed_at IS NULL"),
    )
    op.create_table(
        "admin_recovery_codes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("admin_user_id", sa.UUID(), nullable=False),
        sa.Column("code_hash", sa.Text(), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["admin_user_id"],
            ["admin_users.id"],
            name=op.f("fk_admin_recovery_codes_admin_user_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_recovery_codes")),
        sa.UniqueConstraint(
            "admin_user_id",
            "code_hash",
            name=op.f("uq_admin_recovery_codes_admin_user_id_code_hash"),
        ),
    )
    op.create_table(
        "admin_sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("admin_user_id", sa.UUID(), nullable=False),
        sa.Column("token_hash", sa.Text(), nullable=False),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("user_agent", sa.Text(), nullable=True),
        sa.Column("mfa_verified", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "last_activity_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["admin_user_id"], ["admin_users.id"], name=op.f("fk_admin_sessions_admin_user_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_admin_sessions")),
        sa.UniqueConstraint("token_hash", name=op.f("uq_admin_sessions_token_hash")),
    )
    op.create_table(
        "countries",
        sa.Column("code", sa.CHAR(length=2), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("currency", sa.CHAR(length=3), nullable=False),
        sa.Column("phone_prefix", sa.Text(), nullable=False),
        sa.Column("phone_regex", sa.Text(), nullable=False),
        sa.Column("default_language", sa.Text(), nullable=False),
        sa.Column("timezone", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.ForeignKeyConstraint(
            ["default_language"], ["languages.code"], name=op.f("fk_countries_default_language")
        ),
        sa.PrimaryKeyConstraint("code", name=op.f("pk_countries")),
    )
    op.create_table(
        "role_permissions",
        sa.Column("role_id", sa.UUID(), nullable=False),
        sa.Column("permission_code", sa.Text(), nullable=False),
        sa.ForeignKeyConstraint(
            ["permission_code"],
            ["permissions.code"],
            name=op.f("fk_role_permissions_permission_code"),
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_role_permissions_role_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("role_id", "permission_code", name=op.f("pk_role_permissions")),
    )
    op.create_table(
        "cities",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("country_code", sa.CHAR(length=2), nullable=False),
        sa.Column("name_en", sa.Text(), nullable=False),
        sa.Column("name_am", sa.Text(), nullable=False),
        sa.Column(
            "center",
            Geography(
                geometry_type="POINT",
                srid=4326,
                dimension=2,
                spatial_index=False,
                from_text="ST_GeogFromText",
                name="geography",
                nullable=False,
            ),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.ForeignKeyConstraint(
            ["country_code"], ["countries.code"], name=op.f("fk_cities_country_code")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cities")),
        sa.UniqueConstraint("country_code", "name_en", name=op.f("uq_cities_country_code_name_en")),
    )
    op.create_table(
        "users",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("phone_e164", sa.Text(), nullable=False),
        sa.Column("country_code", sa.CHAR(length=2), nullable=False),
        sa.Column("full_name", sa.Text(), nullable=True),
        sa.Column("email", postgresql.CITEXT(), nullable=True),
        sa.Column("language_code", sa.Text(), server_default=sa.text("'am'"), nullable=False),
        sa.Column("profile_photo_id", sa.UUID(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'ACTIVE'"), nullable=False),
        sa.Column("phone_verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_login_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "phone_e164 ~ '^\\+[1-9][0-9]{7,14}$'", name=op.f("ck_users_phone_e164")
        ),
        sa.CheckConstraint(
            "status IN ('ACTIVE','SUSPENDED','DELETION_REQUESTED','ANONYMISED')",
            name=op.f("ck_users_status"),
        ),
        sa.CheckConstraint(
            "char_length(full_name) BETWEEN 2 AND 100", name=op.f("ck_users_full_name")
        ),
        sa.ForeignKeyConstraint(
            ["country_code"], ["countries.code"], name=op.f("fk_users_country_code")
        ),
        sa.ForeignKeyConstraint(
            ["language_code"], ["languages.code"], name=op.f("fk_users_language_code")
        ),
        sa.ForeignKeyConstraint(
            ["profile_photo_id"], ["files.id"], name=op.f("fk_users_profile_photo_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_users")),
        sa.UniqueConstraint("phone_e164", name=op.f("uq_users_phone_e164")),
    )
    op.create_index(
        "ux_users_email",
        "users",
        ["email"],
        unique=True,
        postgresql_where=sa.text("email IS NOT NULL"),
    )
    op.create_table(
        "admin_user_roles",
        sa.Column("admin_user_id", sa.UUID(), nullable=False),
        sa.Column("role_id", sa.UUID(), nullable=False),
        sa.Column("city_id", sa.UUID(), nullable=True),
        sa.Column("granted_by", sa.UUID(), nullable=True),
        sa.Column(
            "granted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["admin_user_id"],
            ["admin_users.id"],
            name=op.f("fk_admin_user_roles_admin_user_id"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_admin_user_roles_city_id")
        ),
        sa.ForeignKeyConstraint(
            ["granted_by"], ["admin_users.id"], name=op.f("fk_admin_user_roles_granted_by")
        ),
        sa.ForeignKeyConstraint(
            ["role_id"], ["roles.id"], name=op.f("fk_admin_user_roles_role_id")
        ),
        sa.PrimaryKeyConstraint("admin_user_id", "role_id", name=op.f("pk_admin_user_roles")),
    )
    op.create_table(
        "customers",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column(
            "customer_type", sa.Text(), server_default=sa.text("'INDIVIDUAL'"), nullable=False
        ),
        sa.Column("business_name", sa.Text(), nullable=True),
        sa.Column("tin", sa.Text(), nullable=True),
        sa.Column("rating_avg", sa.Numeric(precision=3, scale=2), nullable=True),
        sa.Column("rating_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("completed_trips", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'ACTIVE'"), nullable=False),
        sa.Column("suspended_reason", sa.Text(), nullable=True),
        sa.Column("referral_code", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "customer_type IN ('INDIVIDUAL','BUSINESS')", name=op.f("ck_customers_customer_type")
        ),
        sa.CheckConstraint("status IN ('ACTIVE','SUSPENDED')", name=op.f("ck_customers_status")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_customers_user_id")),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_customers")),
        sa.UniqueConstraint("referral_code", name=op.f("uq_customers_referral_code")),
    )
    op.create_table(
        "devices",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("app", sa.Text(), nullable=False),
        sa.Column("platform", sa.Text(), nullable=False),
        sa.Column("device_install_id", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=True),
        sa.Column("os_version", sa.Text(), nullable=True),
        sa.Column("app_version", sa.Text(), nullable=True),
        sa.Column("push_token", sa.Text(), nullable=True),
        sa.Column("push_token_updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("app IN ('CUSTOMER','DRIVER')", name=op.f("ck_devices_app")),
        sa.CheckConstraint("platform IN ('ANDROID','IOS')", name=op.f("ck_devices_platform")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_devices_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_devices")),
        sa.UniqueConstraint(
            "user_id",
            "app",
            "device_install_id",
            name=op.f("uq_devices_user_id_app_device_install_id"),
        ),
    )
    op.create_table(
        "drivers",
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("date_of_birth", sa.Date(), nullable=False),
        sa.Column("gender", sa.Text(), nullable=True),
        sa.Column("selfie_file_id", sa.UUID(), nullable=True),
        sa.Column("emergency_contact_name", sa.Text(), nullable=True),
        sa.Column("emergency_contact_phone", sa.Text(), nullable=True),
        sa.Column("licence_number", sa.Text(), nullable=True),
        sa.Column("licence_class", sa.Text(), nullable=True),
        sa.Column("licence_expiry", sa.Date(), nullable=True),
        sa.Column("national_id_number_enc", sa.LargeBinary(), nullable=True),
        sa.Column("tin", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'REGISTERED'"), nullable=False),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.Column("suspended_until", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("approved_by", sa.UUID(), nullable=True),
        sa.Column("active_vehicle_id", sa.UUID(), nullable=True),
        sa.Column("is_online", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("current_trip_id", sa.UUID(), nullable=True),
        sa.Column("rating_avg", sa.Numeric(precision=3, scale=2), nullable=True),
        sa.Column("rating_count", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("acceptance_rate", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("cancellation_rate", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.Column("completed_trips", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "gender IN ('FEMALE','MALE','UNDISCLOSED')", name=op.f("ck_drivers_gender")
        ),
        sa.CheckConstraint(
            "status IN ('REGISTERED','PENDING_REVIEW','CHANGES_REQUESTED','ACTIVE','SUSPENDED',"
            "'REJECTED','DEACTIVATED')",
            name=op.f("ck_drivers_status"),
        ),
        sa.ForeignKeyConstraint(
            ["approved_by"], ["admin_users.id"], name=op.f("fk_drivers_approved_by")
        ),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name=op.f("fk_drivers_city_id")),
        sa.ForeignKeyConstraint(
            ["selfie_file_id"], ["files.id"], name=op.f("fk_drivers_selfie_file_id")
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_drivers_user_id")),
        sa.PrimaryKeyConstraint("user_id", name=op.f("pk_drivers")),
    )
    op.create_index("ix_drivers_status", "drivers", ["status"], unique=False)
    op.create_index(
        "ux_drivers_current_trip",
        "drivers",
        ["current_trip_id"],
        unique=True,
        postgresql_where=sa.text("current_trip_id IS NOT NULL"),
    )
    op.create_table(
        "sessions",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("device_id", sa.UUID(), nullable=True),
        sa.Column("app", sa.Text(), nullable=False),
        sa.Column("family_id", sa.UUID(), nullable=False),
        sa.Column("refresh_token_hash", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rotated_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revoke_reason", sa.Text(), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("app IN ('CUSTOMER','DRIVER')", name=op.f("ck_sessions_app")),
        sa.ForeignKeyConstraint(["device_id"], ["devices.id"], name=op.f("fk_sessions_device_id")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_sessions_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_sessions")),
        sa.UniqueConstraint("refresh_token_hash", name=op.f("uq_sessions_refresh_token_hash")),
    )
    op.create_index("ix_sessions_family", "sessions", ["family_id"], unique=False)
    op.create_index(
        "ix_sessions_user",
        "sessions",
        ["user_id"],
        unique=False,
        postgresql_where=sa.text("revoked_at IS NULL"),
    )

    app_role = get_settings().database_app_role
    assert "audit_logs" in APPEND_ONLY_TABLES
    for statement in app_table_grants_sql("audit_logs", app_role):
        op.execute(statement)
    _seed_reference_data()


def downgrade() -> None:
    op.drop_index(
        "ix_sessions_user", table_name="sessions", postgresql_where=sa.text("revoked_at IS NULL")
    )
    op.drop_index("ix_sessions_family", table_name="sessions")
    op.drop_table("sessions")
    op.drop_index(
        "ux_drivers_current_trip",
        table_name="drivers",
        postgresql_where=sa.text("current_trip_id IS NOT NULL"),
    )
    op.drop_index("ix_drivers_status", table_name="drivers")
    op.drop_table("drivers")
    op.drop_table("devices")
    op.drop_table("customers")
    op.drop_table("admin_user_roles")
    op.drop_index(
        "ux_users_email", table_name="users", postgresql_where=sa.text("email IS NOT NULL")
    )
    op.drop_table("users")
    op.drop_table("cities")
    op.drop_table("role_permissions")
    op.drop_table("countries")
    op.drop_table("admin_sessions")
    op.drop_table("admin_recovery_codes")
    op.drop_index(
        "ix_admin_auth_tokens_open",
        table_name="admin_auth_tokens",
        postgresql_where=sa.text("consumed_at IS NULL"),
    )
    op.drop_table("admin_auth_tokens")
    op.drop_table("roles")
    op.drop_table("permissions")
    op.drop_index(
        "ix_outbox_unprocessed",
        table_name="outbox_events",
        postgresql_where=sa.text("processed_at IS NULL"),
    )
    op.drop_table("outbox_events")
    op.drop_index("ix_otp_phone_created", table_name="otp_challenges")
    op.drop_table("otp_challenges")
    op.drop_table("languages")
    op.drop_index("ix_files_owner", table_name="files")
    op.drop_table("files")
    op.drop_index("ix_audit_entity", table_name="audit_logs")
    op.drop_index("ix_audit_actor", table_name="audit_logs")
    op.drop_table("audit_logs")
    op.drop_table("admin_users")
