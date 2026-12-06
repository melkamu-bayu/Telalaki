"""Customer cancellation fees (M6.5, FR-CUS-19, FR-DRV-13, DOC-16 §7).

``cancellation_fee_rules`` as in the reference schema (DOC-09 §3), seeded for every city with
the DOC-16 §7 [BASELINE] values: 120 s grace, 50 ETB after the grace period, 20 % of the
transport fare (at least the base fare) after arrival and for a no-show. The no-show and
late-driver settings, the template that tells a customer about a no-show cancellation, and
two trip columns the reference schema does not have: ``prior_balance_santim`` (an unpaid
fee shown on, and collected with, the next cash trip) and ``pickup_eta_at`` (the ETA given
at assignment, for the late-driver waiver).

Revision ID: 0018
Revises: 0017
Create Date: 2026-12-06 01:47:26.537392
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0018"
down_revision: str | None = "0017"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# scenario, grace seconds, fixed fee (santim), basis points of the transport fare [BASELINE]
FEES = (
    ("CUSTOMER_AFTER_GRACE", 120, 5000, 0),
    ("CUSTOMER_AFTER_ARRIVAL", 120, 0, 2000),
    ("CUSTOMER_NO_SHOW", 120, 0, 2000),
)
# key, JSON value, min, max, description [BASELINE]
SETTINGS = (
    ("trip.no_show_wait_s", "900", 300, 3600, "Wait at pickup before a no-show (s)"),
    ("trip.no_show_min_calls", "2", 1, 5, "Call attempts before a no-show"),
    ("trip.late_driver_waiver_s", "600", 0, 3600, "Fee waived if the driver is this late (s)"),
)
NO_SHOW = (
    (
        "en",
        "Trip cancelled",
        "Your driver waited and could not reach you, so {{reference}} was cancelled."
        " A fee of {{amount}} applies.",
    ),
    (
        "am",
        "ጉዞው ተሰርዟል",
        "ሹፌሩ ጠብቆ ሊያገኝዎት ስላልቻለ {{reference}} ተሰርዟል። የ{{amount}} ክፍያ ይመለከትዎታል።",
    ),
)


def upgrade() -> None:
    op.create_table(
        "cancellation_fee_rules",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("vehicle_category_id", sa.UUID(), nullable=True),
        sa.Column("scenario", sa.Text(), nullable=False),
        sa.Column("grace_seconds", sa.Integer(), server_default=sa.text("120"), nullable=False),
        sa.Column("fee_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("fee_bps_of_fare", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("effective_from", sa.DateTime(timezone=True), nullable=False),
        sa.Column("effective_to", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "scenario IN ('CUSTOMER_AFTER_GRACE','CUSTOMER_AFTER_ARRIVAL','CUSTOMER_NO_SHOW')",
            name=op.f("ck_cancellation_fee_rules_scenario"),
        ),
        sa.CheckConstraint(
            "fee_bps_of_fare BETWEEN 0 AND 10000",
            name=op.f("ck_cancellation_fee_rules_fee_bps_of_fare"),
        ),
        sa.CheckConstraint("fee_santim >= 0", name=op.f("ck_cancellation_fee_rules_fee_santim")),
        sa.CheckConstraint(
            "grace_seconds >= 0", name=op.f("ck_cancellation_fee_rules_grace_seconds")
        ),
        sa.ForeignKeyConstraint(
            ["city_id"], ["cities.id"], name=op.f("fk_cancellation_fee_rules_city_id")
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_category_id"],
            ["vehicle_categories.id"],
            name=op.f("fk_cancellation_fee_rules_vehicle_category_id"),
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_cancellation_fee_rules")),
    )
    op.create_index(
        "ix_cancellation_fee_rules_city",
        "cancellation_fee_rules",
        ["city_id", "scenario", "effective_from"],
        unique=False,
    )
    op.add_column(
        "trips",
        sa.Column(
            "prior_balance_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
    )
    op.create_check_constraint(
        op.f("ck_trips_prior_balance_santim"), "trips", "prior_balance_santim >= 0"
    )
    op.add_column("trips", sa.Column("pickup_eta_at", sa.DateTime(timezone=True), nullable=True))

    bind = op.get_bind()
    cities = [row[0] for row in bind.execute(sa.text("SELECT id FROM cities"))]
    for city in cities:
        for scenario, grace, fee, fee_bps in FEES:
            bind.execute(
                sa.text(
                    "INSERT INTO cancellation_fee_rules (id, city_id, scenario, grace_seconds,"
                    " fee_santim, fee_bps_of_fare, effective_from)"
                    " VALUES (:id, :city, :s, :g, :f, :b, now())"
                ),
                {
                    "id": uuid.uuid4(),
                    "city": city,
                    "s": scenario,
                    "g": grace,
                    "f": fee,
                    "b": fee_bps,
                },
            )
    for key, value, low, high, description in SETTINGS:
        bind.execute(
            sa.text(
                "INSERT INTO system_settings (key, value, value_type, min_value, max_value, "
                "description) VALUES (:k, CAST(:v AS jsonb), 'int', :lo, :hi, :d)"
            ),
            {"k": key, "v": value, "lo": low, "hi": high, "d": description},
        )
    for lang, title, body in NO_SHOW:
        for channel in ("PUSH", "INBOX", "SMS"):
            bind.execute(
                sa.text(
                    "INSERT INTO notification_templates"
                    " (id, event_code, channel, language_code, title, body)"
                    " VALUES (:id, 'trip.cancelled_no_show', :c, :l, :t, :b)"
                ),
                {"id": uuid.uuid4(), "c": channel, "l": lang, "t": title, "b": body},
            )


def downgrade() -> None:
    # Sent notifications keep their text; only the link to the template goes.
    op.execute(
        "UPDATE notifications SET template_id = NULL WHERE template_id IN"
        " (SELECT id FROM notification_templates WHERE event_code = 'trip.cancelled_no_show')"
    )
    op.execute("DELETE FROM notification_templates WHERE event_code = 'trip.cancelled_no_show'")
    op.execute(
        "DELETE FROM system_settings WHERE key IN ('trip.no_show_wait_s', "
        "'trip.no_show_min_calls', 'trip.late_driver_waiver_s')"
    )
    op.drop_constraint(op.f("ck_trips_prior_balance_santim"), "trips", type_="check")
    op.drop_column("trips", "pickup_eta_at")
    op.drop_column("trips", "prior_balance_santim")
    op.drop_index("ix_cancellation_fee_rules_city", table_name="cancellation_fee_rules")
    op.drop_table("cancellation_fee_rules")
