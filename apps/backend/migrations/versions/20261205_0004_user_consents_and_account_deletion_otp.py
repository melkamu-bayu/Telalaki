"""User consents and the ACCOUNT_DELETION OTP purpose (M2.2; recorded in DOC-09 §10).

- ``user_consents``: accepted Terms/Privacy version per user and app (DOC-11 CS-05).
- ``otp_challenges.purpose`` gains ACCOUNT_DELETION: deletion requests are confirmed with
  an SMS code (TC-CUS-041, FR-AUTH-09).

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

OLD_PURPOSES = "purpose IN ('LOGIN','PHONE_CHANGE','PAYOUT_METHOD_CHANGE')"
NEW_PURPOSES = "purpose IN ('LOGIN','PHONE_CHANGE','PAYOUT_METHOD_CHANGE','ACCOUNT_DELETION')"


def _set_purpose_check(condition: str) -> None:
    op.drop_constraint(op.f("ck_otp_challenges_purpose"), "otp_challenges", type_="check")
    op.create_check_constraint(op.f("ck_otp_challenges_purpose"), "otp_challenges", condition)


def upgrade() -> None:
    _set_purpose_check(NEW_PURPOSES)
    op.create_table(
        "user_consents",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("app", sa.Text(), nullable=False),
        sa.Column("document", sa.Text(), nullable=False),
        sa.Column("version", sa.Text(), nullable=False),
        sa.Column(
            "accepted_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.CheckConstraint("app IN ('CUSTOMER','DRIVER')", name=op.f("ck_user_consents_app")),
        sa.CheckConstraint(
            "document IN ('TERMS','PRIVACY')", name=op.f("ck_user_consents_document")
        ),
        sa.CheckConstraint(
            "char_length(version) BETWEEN 1 AND 32", name=op.f("ck_user_consents_version")
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_user_consents_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_user_consents")),
        sa.UniqueConstraint(
            "user_id",
            "app",
            "document",
            "version",
            name=op.f("uq_user_consents_user_id_app_document_version"),
        ),
    )


def downgrade() -> None:
    # OTP challenges are short-lived; deletion challenges cannot exist under the old check.
    op.execute("DELETE FROM otp_challenges WHERE purpose = 'ACCOUNT_DELETION'")
    _set_purpose_check(OLD_PURPOSES)
    op.drop_table("user_consents")
