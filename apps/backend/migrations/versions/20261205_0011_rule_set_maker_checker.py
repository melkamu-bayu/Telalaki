"""Maker-checker and optimistic concurrency for rule sets (M4.4, FR-ADM-PRC-01, DOC-16 §17).

Additive only. ``editors`` lists every admin who created or changed the draft: none of them
may publish it. ``lock_version`` backs the ETag / If-Match of admin edits (DOC-10 §7).
``published_by``, ``published_at`` and ``approval_reason`` record the checker's decision.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "price_rule_sets",
        sa.Column(
            "editors",
            postgresql.ARRAY(sa.UUID()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column(
        "price_rule_sets",
        sa.Column("lock_version", sa.Integer(), server_default=sa.text("1"), nullable=False),
    )
    op.add_column("price_rule_sets", sa.Column("published_by", sa.UUID(), nullable=True))
    op.add_column(
        "price_rule_sets",
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column("price_rule_sets", sa.Column("approval_reason", sa.Text(), nullable=True))
    op.create_foreign_key(
        op.f("fk_price_rule_sets_published_by"),
        "price_rule_sets",
        "admin_users",
        ["published_by"],
        ["id"],
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("fk_price_rule_sets_published_by"), "price_rule_sets", type_="foreignkey"
    )
    for column in ("approval_reason", "published_at", "published_by", "lock_version", "editors"):
        op.drop_column("price_rule_sets", column)
