"""System settings and the keys read by the app configuration (M2.4; DOC-09 §3, API-014).

Creates ``system_settings`` as in the reference schema and seeds only the keys that
``GET /v1/catalog/app-config`` reads. The legal versions are drafts until counsel
approves the Terms and Privacy Notice; drafts are refused in production.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# key, JSON value, type, description (DOC-13 §11; legal.* added in M2.4)
SEED = (
    (
        "app.min_supported_version.customer",
        '"1.0.0"',
        "string",
        "Lowest customer app version allowed (semver)",
    ),
    (
        "app.min_supported_version.driver",
        '"1.0.0"',
        "string",
        "Lowest driver app version allowed (semver)",
    ),
    ("support.phone", '""', "string", "Support phone shown in the apps [TBD]"),
    (
        "legal.terms_version",
        '"draft-2026-12"',
        "string",
        "Current Terms of Service version; draft values are refused in production",
    ),
    (
        "legal.privacy_version",
        '"draft-2026-12"',
        "string",
        "Current Privacy Notice version; draft values are refused in production",
    ),
)


def upgrade() -> None:
    op.create_table(
        "system_settings",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("value", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("value_type", sa.Text(), nullable=False),
        sa.Column("min_value", sa.Numeric(), nullable=True),
        sa.Column("max_value", sa.Numeric(), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("updated_by", sa.UUID(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "value_type IN ('int','decimal','bool','string','json','duration')",
            name=op.f("ck_system_settings_value_type"),
        ),
        sa.PrimaryKeyConstraint("key", name=op.f("pk_system_settings")),
    )
    insert = sa.text(
        "INSERT INTO system_settings (key, value, value_type, description) "
        "VALUES (:key, CAST(:value AS jsonb), :value_type, :description)"
    )
    for key, value, value_type, description in SEED:
        op.get_bind().execute(
            insert,
            {"key": key, "value": value, "value_type": value_type, "description": description},
        )


def downgrade() -> None:
    op.drop_table("system_settings")
