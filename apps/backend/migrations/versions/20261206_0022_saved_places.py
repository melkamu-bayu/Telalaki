"""Saved places (M6.9, FR-CUS-02): as in the reference schema, plus ``updated_at`` and
a 300-character limit on the address text (as on trip stops).

Revision ID: 0022
Revises: 0021
Create Date: 2026-12-06 06:13:25.408180
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography

revision: str = "0022"
down_revision: str | None = "0021"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "saved_places",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("label", sa.Text(), nullable=False),
        sa.Column("place_type", sa.Text(), server_default=sa.text("'OTHER'"), nullable=False),
        sa.Column(
            "location",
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
        sa.Column("address_text", sa.Text(), nullable=False),
        sa.Column("landmark_note", sa.Text(), nullable=True),
        sa.Column("contact_name", sa.Text(), nullable=True),
        sa.Column("contact_phone", sa.Text(), nullable=True),
        sa.Column("google_place_id", sa.Text(), nullable=True),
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
            "place_type IN ('HOME','WORK','SHOP','WAREHOUSE','OTHER')",
            name=op.f("ck_saved_places_place_type"),
        ),
        sa.CheckConstraint(
            "char_length(address_text) BETWEEN 1 AND 300", name=op.f("ck_saved_places_address_text")
        ),
        sa.CheckConstraint(
            "char_length(label) BETWEEN 1 AND 40", name=op.f("ck_saved_places_label")
        ),
        sa.CheckConstraint(
            "char_length(landmark_note) <= 200", name=op.f("ck_saved_places_landmark_note")
        ),
        sa.ForeignKeyConstraint(
            ["customer_id"],
            ["customers.user_id"],
            name=op.f("fk_saved_places_customer_id"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_saved_places")),
    )
    op.create_index(
        "ix_saved_places_customer", "saved_places", ["customer_id", "created_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_saved_places_customer", table_name="saved_places")
    op.drop_table("saved_places")
