"""Pricing: versioned rule sets, price rules, service adjustments, fee items, commission (M4.2).

Tables as in the reference schema (DOC-09 §3), with one deviation: ``created_by`` of rule sets
and commission rules is nullable, and NULL means "seeded by this migration" (there is no admin
yet when it runs). Everything an admin creates later carries the admin.

Seed (DOC-16 §15, CR-001 §4) — **[PLACEHOLDER — NOT FOR PRODUCTION]** except the commission:

- Rule set v1 for Addis Ababa with ``is_placeholder = true``. It is ACTIVE outside production
  so development and tests can quote. In production it is seeded as DRAFT: the placeholder
  guard (ADR-017, DOC-16 §17) refuses to publish it, and quoting stays unavailable until an
  Owner-approved rule set is published through maker-checker.
- Commission 15 % and service fee 0 for Addis Ababa: approved (D-09).
- Setting ``fit.volume_fill_factor`` = 0.6 (rule F5) [PLACEHOLDER].

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-05
"""

import json
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from telalaki.core.config import get_settings
from telalaki.core.ids import uuid7

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ADDIS_ABABA = "01a24767-e9ef-72dd-8284-95d23f8c37f2"

# DOC-16 §15 in santim: base, per km, minimum, included kg, per extra kg, oversize threshold
# (cm, None = no size surcharge), oversize fee per piece, FRAGILE, KEEP_UPRIGHT, helper fee,
# floor fee, waiting per minute.
RULES = {
    "MOTORCYCLE": (6000, 1200, 8000, 5, 200, None, 0, 2000, 0, 0, 0, 200),
    "SEDAN": (12000, 2000, 15000, 30, 100, 80, 3000, 2000, 0, 0, 0, 300),
    "SUV_WAGON": (16000, 2500, 20000, 60, 100, 120, 4000, 2000, 0, 15000, 5000, 400),
    "CARGO_THREE_WHEELER": (15000, 2000, 20000, 200, 50, 150, 5000, 2000, 5000, 15000, 5000, 500),
    "PICKUP": (30000, 3500, 40000, 400, 50, 150, 7500, 2000, 5000, 15000, 5000, 500),
    "TRUCK_SMALL": (40000, 4500, 50000, 2000, 20, 300, 10000, 2000, 5000, 15000, 5000, 500),
    "TRUCK_MEDIUM": (80000, 7000, 100000, 4000, 20, 400, 15000, 2000, 5000, 15000, 5000, 500),
}

# CR-001 §4: free waiting minutes pickup / drop-off; price adjustment 0 for all.
FREE_WAIT = {
    "EXPRESS": (5, 5),
    "SHOPPING": (15, 5),
    "SHOP_TO_CUSTOMER": (10, 10),
    "FURNITURE": (30, 20),
    "APPLIANCE": (20, 20),
    "HOUSEHOLD_ITEMS": (30, 20),
    "BUSINESS": (20, 20),
    "GENERAL": (15, 15),
}

COMMISSION_BPS = 1500  # D-09, approved
FILL_FACTOR = "0.6"  # DOC-15 §6.1 [PLACEHOLDER]


def _created() -> sa.Column:  # type: ignore[type-arg]
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def _admin_fk(table: str, column: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        [column], ["admin_users.id"], name=op.f(f"fk_{table}_{column}_admin_users")
    )


def _create_tables() -> None:
    op.create_table(
        "price_rule_sets",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.Text(), server_default=sa.text("'DRAFT'"), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=True),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_placeholder", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("approved_by", sa.UUID(), nullable=True),
        _created(),
        sa.CheckConstraint(
            "status IN ('DRAFT','SCHEDULED','ACTIVE','RETIRED')",
            name=op.f("ck_price_rule_sets_status"),
        ),
        sa.CheckConstraint("version > 0", name=op.f("ck_price_rule_sets_version")),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_price_rule_sets_city_id_cities")
        ),
        _admin_fk("price_rule_sets", "created_by"),
        _admin_fk("price_rule_sets", "approved_by"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_rule_sets")),
        sa.UniqueConstraint("city_id", "version", name=op.f("uq_price_rule_sets_city_id_version")),
    )
    # At most one ACTIVE rule set per city.
    op.create_index(
        "uq_price_rule_sets_active_city",
        "price_rule_sets",
        ["city_id"],
        unique=True,
        postgresql_where=sa.text("status = 'ACTIVE'"),
    )

    def money(name: str, default: int | None = None) -> sa.Column:  # type: ignore[type-arg]
        return sa.Column(
            name,
            sa.BigInteger(),
            server_default=None if default is None else sa.text(str(default)),
            nullable=False,
        )

    op.create_table(
        "price_rules",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("rule_set_id", sa.UUID(), nullable=False),
        sa.Column("vehicle_category_id", sa.UUID(), nullable=False),
        money("base_fare_santim"),
        sa.Column("included_km", sa.Numeric(6, 2), server_default=sa.text("0"), nullable=False),
        money("per_km_santim"),
        money("per_minute_santim", 0),
        money("minimum_fare_santim"),
        sa.Column("included_weight_kg", sa.Integer(), server_default=sa.text("0"), nullable=False),
        money("per_extra_kg_santim", 0),
        sa.Column("oversize_threshold_cm", sa.Integer(), nullable=True),
        money("oversize_item_fee_santim", 0),
        sa.Column(
            "handling_fees",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'::jsonb"),
            nullable=False,
        ),
        money("waiting_per_minute_santim", 0),
        money("helper_fee_santim", 0),
        money("floor_fee_santim", 0),
        sa.Column("night_surcharge_bps", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("night_start", sa.Time(), nullable=True),
        sa.Column("night_end", sa.Time(), nullable=True),
        sa.Column("rounding_santim", sa.Integer(), server_default=sa.text("100"), nullable=False),
        *[
            sa.CheckConstraint(f"{c} >= 0", name=op.f(f"ck_price_rules_{c}"))
            for c in (
                "base_fare_santim",
                "per_km_santim",
                "per_minute_santim",
                "minimum_fare_santim",
                "included_weight_kg",
                "per_extra_kg_santim",
                "oversize_item_fee_santim",
                "waiting_per_minute_santim",
                "helper_fee_santim",
                "floor_fee_santim",
                "included_km",
            )
        ],
        sa.CheckConstraint(
            "oversize_threshold_cm IS NULL OR oversize_threshold_cm > 0",
            name=op.f("ck_price_rules_oversize_threshold_cm"),
        ),
        sa.CheckConstraint(
            "night_surcharge_bps BETWEEN 0 AND 10000", name=op.f("ck_price_rules_night_bps")
        ),
        sa.CheckConstraint("rounding_santim > 0", name=op.f("ck_price_rules_rounding_santim")),
        sa.CheckConstraint(
            "jsonb_typeof(handling_fees) = 'object'", name=op.f("ck_price_rules_handling_fees")
        ),
        sa.ForeignKeyConstraint(
            ["rule_set_id"],
            ["price_rule_sets.id"],
            name=op.f("fk_price_rules_rule_set_id_price_rule_sets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_category_id"],
            ["vehicle_categories.id"],
            name=op.f("fk_price_rules_vehicle_category_id_vehicle_categories"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_rules")),
        sa.UniqueConstraint(
            "rule_set_id",
            "vehicle_category_id",
            name=op.f("uq_price_rules_rule_set_id_vehicle_category_id"),
        ),
    )
    op.create_table(
        "price_service_adjustments",
        sa.Column("rule_set_id", sa.UUID(), nullable=False),
        sa.Column("service_type_id", sa.UUID(), nullable=False),
        sa.Column("adjustment_bps", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("free_wait_pickup_min", sa.SmallInteger(), nullable=False),
        sa.Column("free_wait_dropoff_min", sa.SmallInteger(), nullable=False),
        sa.CheckConstraint(
            "adjustment_bps BETWEEN -5000 AND 10000",
            name=op.f("ck_price_service_adjustments_adjustment_bps"),
        ),
        sa.CheckConstraint(
            "free_wait_pickup_min BETWEEN 0 AND 240",
            name=op.f("ck_price_service_adjustments_free_wait_pickup_min"),
        ),
        sa.CheckConstraint(
            "free_wait_dropoff_min BETWEEN 0 AND 240",
            name=op.f("ck_price_service_adjustments_free_wait_dropoff_min"),
        ),
        sa.ForeignKeyConstraint(
            ["rule_set_id"],
            ["price_rule_sets.id"],
            name=op.f("fk_price_service_adjustments_rule_set_id_price_rule_sets"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["service_type_id"],
            ["service_types.id"],
            name=op.f("fk_price_service_adjustments_service_type_id_service_types"),
        ),
        sa.PrimaryKeyConstraint(
            "rule_set_id", "service_type_id", name=op.f("pk_price_service_adjustments")
        ),
    )
    op.create_table(
        "price_fee_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("rule_set_id", sa.UUID(), nullable=False),
        sa.Column("code", sa.Text(), nullable=False),
        sa.Column("label_en", sa.Text(), nullable=False),
        sa.Column("label_am", sa.Text(), nullable=False),
        money("amount_santim"),
        sa.Column("vehicle_category_ids", postgresql.ARRAY(sa.UUID()), nullable=True),
        sa.Column("service_type_ids", postgresql.ARRAY(sa.UUID()), nullable=True),
        sa.Column(
            "commission_applicable", sa.Boolean(), server_default=sa.text("true"), nullable=False
        ),
        sa.Column("is_active", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.CheckConstraint("code ~ '^[A-Z][A-Z0-9_]{1,39}$'", name=op.f("ck_price_fee_items_code")),
        sa.CheckConstraint("amount_santim >= 0", name=op.f("ck_price_fee_items_amount_santim")),
        sa.ForeignKeyConstraint(
            ["rule_set_id"],
            ["price_rule_sets.id"],
            name=op.f("fk_price_fee_items_rule_set_id_price_rule_sets"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_price_fee_items")),
        sa.UniqueConstraint(
            "rule_set_id", "code", name=op.f("uq_price_fee_items_rule_set_id_code")
        ),
    )
    op.create_table(
        "commission_rules",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("vehicle_category_id", sa.UUID(), nullable=True),  # NULL = city default
        sa.Column("commission_bps", sa.Integer(), nullable=False),
        sa.Column(
            "service_fee_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.UUID(), nullable=True),
        sa.Column("approved_by", sa.UUID(), nullable=True),
        _created(),
        sa.CheckConstraint(
            "commission_bps BETWEEN 0 AND 10000", name=op.f("ck_commission_rules_commission_bps")
        ),
        sa.CheckConstraint(
            "service_fee_santim >= 0", name=op.f("ck_commission_rules_service_fee_santim")
        ),
        sa.CheckConstraint(
            "effective_to IS NULL OR effective_to > effective_from",
            name=op.f("ck_commission_rules_effective"),
        ),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_commission_rules_city_id_cities")
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_category_id"],
            ["vehicle_categories.id"],
            name=op.f("fk_commission_rules_vehicle_category_id_vehicle_categories"),
        ),
        _admin_fk("commission_rules", "created_by"),
        _admin_fk("commission_rules", "approved_by"),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_commission_rules")),
    )
    op.create_index("ix_commission_rules_city", "commission_rules", ["city_id", "effective_from"])


def _seed(production: bool) -> None:
    bind = op.get_bind()
    rule_set = uuid7()
    bind.execute(
        sa.text(
            "INSERT INTO price_rule_sets (id, city_id, version, status, effective_from, notes, "
            "is_placeholder) VALUES (:id, :city, 1, :status, "
            "CASE WHEN :status = 'ACTIVE' THEN now() END, :notes, true)"
        ),
        {
            "id": rule_set,
            "city": ADDIS_ABABA,
            "status": "DRAFT" if production else "ACTIVE",
            "notes": "DOC-16 §15 placeholder values - NOT FOR PRODUCTION",
        },
    )
    categories = dict(
        bind.execute(sa.text("SELECT code, id FROM vehicle_categories")).tuples().all()
    )
    services = dict(bind.execute(sa.text("SELECT code, id FROM service_types")).tuples().all())
    insert_rule = sa.text(
        "INSERT INTO price_rules (id, rule_set_id, vehicle_category_id, base_fare_santim, "
        "per_km_santim, minimum_fare_santim, included_weight_kg, per_extra_kg_santim, "
        "oversize_threshold_cm, oversize_item_fee_santim, handling_fees, helper_fee_santim, "
        "floor_fee_santim, waiting_per_minute_santim) VALUES (:id, :rs, :cat, :base, :km, :min, "
        ":kg, :extra, :threshold, :oversize, CAST(:handling AS jsonb), :helper, :floor, :wait)"
    )
    missing = (set(RULES) - set(categories)) | (set(FREE_WAIT) - set(services))
    if missing:  # the catalog seed (0007) and this table must agree
        raise RuntimeError(f"unknown catalog codes: {sorted(missing)}")
    for code, values in RULES.items():
        base, km, minimum, kg, extra, threshold, oversize, fragile, upright, helper, floor, wait = (
            values
        )
        bind.execute(
            insert_rule,
            {
                "id": uuid7(),
                "rs": rule_set,
                "cat": categories[code],
                "base": base,
                "km": km,
                "min": minimum,
                "kg": kg,
                "extra": extra,
                "threshold": threshold,
                "oversize": oversize,
                "handling": json.dumps({"FRAGILE": fragile, "KEEP_UPRIGHT": upright}),
                "helper": helper,
                "floor": floor,
                "wait": wait,
            },
        )
    for code, (pickup, dropoff) in FREE_WAIT.items():
        bind.execute(
            sa.text(
                "INSERT INTO price_service_adjustments (rule_set_id, service_type_id, "
                "free_wait_pickup_min, free_wait_dropoff_min) VALUES (:rs, :st, :p, :d)"
            ),
            {"rs": rule_set, "st": services[code], "p": pickup, "d": dropoff},
        )
    bind.execute(
        sa.text(
            "INSERT INTO commission_rules (id, city_id, commission_bps, service_fee_santim, "
            "effective_from) VALUES (:id, :city, :bps, 0, now())"
        ),
        {"id": uuid7(), "city": ADDIS_ABABA, "bps": COMMISSION_BPS},
    )
    bind.execute(
        sa.text(
            "INSERT INTO system_settings (key, value, value_type, min_value, max_value, "
            "description) VALUES ('fit.volume_fill_factor', CAST(:v AS jsonb), 'decimal', 0.1, "
            "1.0, 'Rule F5: share of the cargo volume usable for goods [PLACEHOLDER]')"
        ),
        {"v": json.dumps(FILL_FACTOR)},
    )


def upgrade() -> None:
    _create_tables()
    _seed(production=get_settings().is_production)


def downgrade() -> None:
    op.execute("DELETE FROM system_settings WHERE key = 'fit.volume_fill_factor'")
    op.drop_index("ix_commission_rules_city", table_name="commission_rules")
    op.drop_table("commission_rules")
    op.drop_table("price_fee_items")
    op.drop_table("price_service_adjustments")
    op.drop_table("price_rules")
    op.drop_index("uq_price_rule_sets_active_city", table_name="price_rule_sets")
    op.drop_table("price_rule_sets")
