"""Quotes (M4.3, API-037).

Table as in the reference schema (DOC-09 §3) with additions recorded in CHANGELOG 1.2.16:

- ``pickup_address`` / ``dropoff_address`` (JSONB: address text, landmark note, place id):
  a booking is created from ``quote_id`` alone (DOC-10 §10.3), so the quote keeps them.
- ``distance_source`` (ROUTES | ESTIMATED, DOC-16 §2) and ``fill_factor`` (the F5 value used),
  so every quote can be explained later.

``promotion_id`` and ``used_by_trip_id`` get their foreign keys when promotions and trips
exist. Quotes hold addresses (personal data) and are purged by the retention job.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _fk(column: str, target: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint([column], [target], name=op.f(f"fk_quotes_{column}"))


def upgrade() -> None:
    small = sa.SmallInteger()
    op.create_table(
        "quotes",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("vehicle_category_id", sa.UUID(), nullable=False),
        sa.Column("rule_set_id", sa.UUID(), nullable=False),
        sa.Column("commission_rule_id", sa.UUID(), nullable=False),
        sa.Column(
            "pickup_location",
            Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column(
            "dropoff_location",
            Geography(geometry_type="POINT", srid=4326, spatial_index=False),
            nullable=False,
        ),
        sa.Column("pickup_address", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("dropoff_address", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("route_distance_m", sa.Integer(), nullable=False),
        sa.Column("route_duration_s", sa.Integer(), nullable=False),
        sa.Column("route_polyline", sa.Text(), nullable=True),
        sa.Column("distance_source", sa.Text(), nullable=False),
        sa.Column("service_type_id", sa.UUID(), nullable=False),
        sa.Column("items", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("total_weight_g", sa.BigInteger(), nullable=False),
        sa.Column("total_pieces", sa.Integer(), nullable=False),
        sa.Column("helpers_count", small, server_default=sa.text("0"), nullable=False),
        sa.Column("floors_pickup", small, server_default=sa.text("0"), nullable=False),
        sa.Column("floors_dropoff", small, server_default=sa.text("0"), nullable=False),
        sa.Column("fill_factor", sa.Numeric(3, 2), nullable=False),
        sa.Column("promotion_id", sa.UUID(), nullable=True),
        sa.Column("breakdown", postgresql.JSONB(astext_type=sa.Text()), nullable=False),
        sa.Column("subtotal_santim", sa.BigInteger(), nullable=False),
        sa.Column("discount_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column(
            "service_fee_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("total_santim", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.CHAR(3), server_default=sa.text("'ETB'"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_by_trip_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("total_weight_g > 0", name=op.f("ck_quotes_total_weight_g")),
        sa.CheckConstraint("total_pieces > 0", name=op.f("ck_quotes_total_pieces")),
        sa.CheckConstraint("helpers_count >= 0", name=op.f("ck_quotes_helpers_count")),
        sa.CheckConstraint("floors_pickup BETWEEN 0 AND 50", name=op.f("ck_quotes_floors_pickup")),
        sa.CheckConstraint(
            "floors_dropoff BETWEEN 0 AND 50", name=op.f("ck_quotes_floors_dropoff")
        ),
        sa.CheckConstraint("total_santim >= 0", name=op.f("ck_quotes_total_santim")),
        sa.CheckConstraint(
            "distance_source IN ('ROUTES','ESTIMATED')", name=op.f("ck_quotes_distance_source")
        ),
        _fk("customer_id", "customers.user_id"),
        _fk("city_id", "cities.id"),
        _fk("vehicle_category_id", "vehicle_categories.id"),
        _fk("rule_set_id", "price_rule_sets.id"),
        _fk("commission_rule_id", "commission_rules.id"),
        _fk("service_type_id", "service_types.id"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_quotes")),
    )
    op.create_index("ix_quotes_customer", "quotes", ["customer_id", "created_at"])


def downgrade() -> None:
    op.drop_index("ix_quotes_customer", table_name="quotes")
    op.drop_table("quotes")
