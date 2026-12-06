"""Bookings and dispatch (M5): trips, stops, goods, items, booking photos, status history,
offers, assignments, latest driver locations and idempotency keys.

Tables as in the reference schema (DOC-09 §3), except:

- ``trip_proofs`` and ``trip_location_points`` come with proof of delivery and tracking.
- ``trips.promotion_id`` gets its foreign key when promotions exist (as on quotes).
- Partial unique indexes use the ``uq_`` prefix of the naming convention.

``drivers.current_trip_id`` and ``quotes.used_by_trip_id`` get their foreign keys here.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography
from sqlalchemy.dialects import postgresql

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

# DOC-13 §11 dispatch settings [BASELINE]: key, JSON value, type, min, max, description.
DISPATCH_SETTINGS = (
    (
        "dispatch.offer_timeout_seconds",
        "20",
        "int",
        10,
        60,
        "Seconds a driver has to accept an offer",
    ),
    ("dispatch.radii_km", "[3, 6, 10]", "json", 1, 30, "Search radius per matching round (km)"),
    ("dispatch.max_offers_per_round", "5", "int", 1, 20, "Drivers offered per round"),
    ("dispatch.max_search_seconds", "300", "int", 60, 900, "Search time before NO_DRIVER_FOUND"),
    (
        "dispatch.score_weights",
        '{"distance": 0.6, "rating": 0.15, "acceptance": 0.15, "idle": 0.1}',
        "json",
        None,
        None,
        "Driver ranking weights (sum 1)",
    ),
    (
        "dispatch.missed_offers_auto_offline",
        "3",
        "int",
        1,
        10,
        "Missed offers in a row that take a driver offline",
    ),
    ("dispatch.allow_category_upgrade", "false", "bool", None, None, "Offer larger categories"),
)


def upgrade() -> None:
    op.execute("CREATE SEQUENCE trip_reference_seq")  # TL-YYMMDD-NNNNN
    op.create_table(
        "idempotency_keys",
        sa.Column("key", sa.Text(), nullable=False),
        sa.Column("user_id", sa.UUID(), nullable=False),
        sa.Column("endpoint", sa.Text(), nullable=False),
        sa.Column("request_hash", sa.CHAR(length=64), nullable=False),
        sa.Column("response_status", sa.Integer(), nullable=True),
        sa.Column("response_body", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("user_id", "endpoint", "key", name=op.f("pk_idempotency_keys")),
    )
    op.create_table(
        "driver_locations",
        sa.Column("driver_id", sa.UUID(), nullable=False),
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
        sa.Column("heading_deg", sa.SmallInteger(), nullable=True),
        sa.Column("speed_mps", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("accuracy_m", sa.Numeric(precision=6, scale=1), nullable=True),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["driver_id"], ["drivers.user_id"], name=op.f("fk_driver_locations_driver_id")
        ),
        sa.PrimaryKeyConstraint("driver_id", name=op.f("pk_driver_locations")),
    )
    op.create_index(
        "ix_driver_locations_location", "driver_locations", ["location"], postgresql_using="gist"
    )
    op.create_table(
        "trips",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("reference", sa.Text(), nullable=False),
        sa.Column("customer_id", sa.UUID(), nullable=False),
        sa.Column("driver_id", sa.UUID(), nullable=True),
        sa.Column("vehicle_id", sa.UUID(), nullable=True),
        sa.Column("city_id", sa.UUID(), nullable=False),
        sa.Column("vehicle_category_id", sa.UUID(), nullable=False),
        sa.Column("service_type_id", sa.UUID(), nullable=False),
        sa.Column("quote_id", sa.UUID(), nullable=False),
        sa.Column("customer_order_reference", sa.Text(), nullable=True),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("cancelled_by", sa.Text(), nullable=True),
        sa.Column("cancel_reason_code", sa.Text(), nullable=True),
        sa.Column("cancel_reason_note", sa.Text(), nullable=True),
        sa.Column("payment_method", sa.Text(), nullable=False),
        sa.Column("payment_status", sa.Text(), server_default=sa.text("'NOT_DUE'"), nullable=False),
        sa.Column("receiver_name", sa.Text(), nullable=False),
        sa.Column("receiver_phone", sa.Text(), nullable=False),
        sa.Column("delivery_code_hash", sa.Text(), nullable=False),
        sa.Column("delivery_code_encrypted", sa.Text(), nullable=False),
        sa.Column(
            "delivery_code_attempts", sa.SmallInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("tracking_token_hash", sa.Text(), nullable=False),
        sa.Column("helpers_count", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("floors_pickup", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("floors_dropoff", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("fit_override_by", sa.UUID(), nullable=True),
        sa.Column("fit_override_reason", sa.Text(), nullable=True),
        sa.Column("promotion_id", sa.UUID(), nullable=True),
        sa.Column("quoted_total_santim", sa.BigInteger(), nullable=False),
        sa.Column(
            "waiting_fee_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "adjustment_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column(
            "cancellation_fee_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False
        ),
        sa.Column("discount_santim", sa.BigInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("final_fare_santim", sa.BigInteger(), nullable=True),
        sa.Column("final_total_santim", sa.BigInteger(), nullable=True),
        sa.Column("commission_santim", sa.BigInteger(), nullable=True),
        sa.Column("driver_earning_santim", sa.BigInteger(), nullable=True),
        sa.Column("currency", sa.CHAR(length=3), server_default=sa.text("'ETB'"), nullable=False),
        sa.Column(
            "requested_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("assigned_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("arrived_pickup_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("loading_started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("picked_up_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("arrived_dropoff_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("delivered_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("matching_round", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
        sa.Column("version", sa.Integer(), server_default=sa.text("1"), nullable=False),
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
            "cancelled_by IS NULL OR cancelled_by IN ('CUSTOMER','DRIVER','ADMIN','SYSTEM')",
            name=op.f("ck_trips_cancelled_by"),
        ),
        sa.CheckConstraint(
            "customer_order_reference IS NULL OR customer_order_reference ~ '^[A-Za-z0-9 _/#-]{1,"
            "64}$'",
            name=op.f("ck_trips_customer_order_reference"),
        ),
        sa.CheckConstraint(
            "payment_method IN ('CASH','DIGITAL')", name=op.f("ck_trips_payment_method")
        ),
        sa.CheckConstraint(
            "payment_status IN ('NOT_DUE','PENDING','PAID','FAILED','REFUNDED',"
            "'PARTIALLY_REFUNDED','WAIVED')",
            name=op.f("ck_trips_payment_status"),
        ),
        sa.CheckConstraint(
            "status IN ('SEARCHING','DRIVER_ASSIGNED','ARRIVED_AT_PICKUP','LOADING','IN_TRANSIT',"
            "'ARRIVED_AT_DROPOFF','DELIVERED','COMPLETED','CANCELLED','NO_DRIVER_FOUND',"
            "'DELIVERY_FAILED','RETURNING','RETURNED')",
            name=op.f("ck_trips_status"),
        ),
        sa.CheckConstraint("helpers_count >= 0", name=op.f("ck_trips_helpers_count")),
        sa.CheckConstraint("quoted_total_santim >= 0", name=op.f("ck_trips_quoted_total_santim")),
        sa.ForeignKeyConstraint(["city_id"], ["cities.id"], name=op.f("fk_trips_city_id")),
        sa.ForeignKeyConstraint(
            ["customer_id"], ["customers.user_id"], name=op.f("fk_trips_customer_id")
        ),
        sa.ForeignKeyConstraint(
            ["driver_id"], ["drivers.user_id"], name=op.f("fk_trips_driver_id")
        ),
        sa.ForeignKeyConstraint(
            ["fit_override_by"], ["admin_users.id"], name=op.f("fk_trips_fit_override_by")
        ),
        sa.ForeignKeyConstraint(["quote_id"], ["quotes.id"], name=op.f("fk_trips_quote_id")),
        sa.ForeignKeyConstraint(
            ["service_type_id"], ["service_types.id"], name=op.f("fk_trips_service_type_id")
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_category_id"],
            ["vehicle_categories.id"],
            name=op.f("fk_trips_vehicle_category_id"),
        ),
        sa.ForeignKeyConstraint(["vehicle_id"], ["vehicles.id"], name=op.f("fk_trips_vehicle_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trips")),
        sa.UniqueConstraint("quote_id", name=op.f("uq_trips_quote_id")),
        sa.UniqueConstraint("reference", name=op.f("uq_trips_reference")),
        sa.UniqueConstraint("tracking_token_hash", name=op.f("uq_trips_tracking_token_hash")),
    )
    op.create_index(
        "ix_trips_city_requested",
        "trips",
        ["city_id", sa.literal_column("requested_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_trips_customer",
        "trips",
        ["customer_id", sa.literal_column("requested_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_trips_driver",
        "trips",
        ["driver_id", sa.literal_column("requested_at DESC")],
        unique=False,
    )
    op.create_index(
        "ix_trips_order_reference",
        "trips",
        ["customer_order_reference"],
        unique=False,
        postgresql_where=sa.text("customer_order_reference IS NOT NULL"),
    )
    op.create_index(
        "ix_trips_payment_pending",
        "trips",
        ["customer_id"],
        unique=False,
        postgresql_where=sa.text("payment_status IN ('PENDING','FAILED')"),
    )
    op.create_index(
        "ix_trips_status",
        "trips",
        ["status"],
        unique=False,
        postgresql_where=sa.text(
            "status NOT IN ('COMPLETED','CANCELLED','NO_DRIVER_FOUND','RETURNED')"
        ),
    )
    op.create_index(
        "uq_trips_one_active_per_customer",
        "trips",
        ["customer_id"],
        unique=True,
        postgresql_where=sa.text(
            "status IN ('SEARCHING','DRIVER_ASSIGNED','ARRIVED_AT_PICKUP','LOADING','IN_TRANSIT',"
            "'ARRIVED_AT_DROPOFF','DELIVERY_FAILED','RETURNING')"
        ),
    )
    op.create_table(
        "driver_assignments",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("trip_id", sa.UUID(), nullable=False),
        sa.Column("driver_id", sa.UUID(), nullable=False),
        sa.Column("vehicle_id", sa.UUID(), nullable=False),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("assigned_by", sa.UUID(), nullable=True),
        sa.Column(
            "assigned_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("end_reason", sa.Text(), nullable=True),
        sa.CheckConstraint(
            "end_reason IS NULL OR end_reason IN ('COMPLETED','DRIVER_CANCELLED','REASSIGNED',"
            "'TRIP_CANCELLED')",
            name=op.f("ck_driver_assignments_end_reason"),
        ),
        sa.CheckConstraint(
            "source IN ('AUTO_OFFER','ADMIN_MANUAL')", name=op.f("ck_driver_assignments_source")
        ),
        sa.ForeignKeyConstraint(
            ["assigned_by"], ["admin_users.id"], name=op.f("fk_driver_assignments_assigned_by")
        ),
        sa.ForeignKeyConstraint(
            ["driver_id"], ["drivers.user_id"], name=op.f("fk_driver_assignments_driver_id")
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trips.id"], name=op.f("fk_driver_assignments_trip_id")
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_id"], ["vehicles.id"], name=op.f("fk_driver_assignments_vehicle_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_driver_assignments")),
    )
    op.create_index("ix_driver_assignments_trip", "driver_assignments", ["trip_id"], unique=False)
    op.create_index(
        "uq_driver_assignments_active",
        "driver_assignments",
        ["trip_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.create_table(
        "trip_cargo",
        sa.Column("trip_id", sa.UUID(), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("total_weight_g", sa.BigInteger(), nullable=False),
        sa.Column("total_pieces", sa.Integer(), nullable=False),
        sa.Column("declared_value_santim", sa.BigInteger(), nullable=True),
        sa.Column("prohibited_goods_declared", sa.Boolean(), nullable=False),
        sa.CheckConstraint(
            "char_length(description) <= 500", name=op.f("ck_trip_cargo_description")
        ),
        sa.CheckConstraint(
            "declared_value_santim BETWEEN 0 AND 20000000",
            name=op.f("ck_trip_cargo_declared_value_santim"),
        ),
        sa.CheckConstraint(
            "prohibited_goods_declared = TRUE", name=op.f("ck_trip_cargo_prohibited_goods_declared")
        ),
        sa.CheckConstraint("total_pieces >= 1", name=op.f("ck_trip_cargo_total_pieces")),
        sa.CheckConstraint(
            "total_weight_g BETWEEN 1 AND 40000000", name=op.f("ck_trip_cargo_total_weight_g")
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trips.id"], name=op.f("fk_trip_cargo_trip_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("trip_id", name=op.f("pk_trip_cargo")),
    )
    op.create_table(
        "trip_cargo_photos",
        sa.Column("trip_id", sa.UUID(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("stage", sa.Text(), nullable=False),
        sa.Column("uploaded_by", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "stage IN ('BOOKING','PICKUP','DELIVERY','INCIDENT')",
            name=op.f("ck_trip_cargo_photos_stage"),
        ),
        sa.ForeignKeyConstraint(
            ["file_id"], ["files.id"], name=op.f("fk_trip_cargo_photos_file_id")
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trips.id"], name=op.f("fk_trip_cargo_photos_trip_id"), ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(
            ["uploaded_by"], ["users.id"], name=op.f("fk_trip_cargo_photos_uploaded_by")
        ),
        sa.PrimaryKeyConstraint("trip_id", "file_id", name=op.f("pk_trip_cargo_photos")),
    )
    op.create_table(
        "trip_items",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("trip_id", sa.UUID(), nullable=False),
        sa.Column("line_no", sa.SmallInteger(), nullable=False),
        sa.Column("cargo_category_id", sa.UUID(), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.Column("weight_per_piece_g", sa.Integer(), nullable=False),
        sa.Column("size_preset", sa.Text(), nullable=True),
        sa.Column("length_cm", sa.Integer(), nullable=True),
        sa.Column("width_cm", sa.Integer(), nullable=True),
        sa.Column("height_cm", sa.Integer(), nullable=True),
        sa.Column("is_fragile", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("keep_upright", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("keep_dry", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column("two_person_lift", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.CheckConstraint(
            "size_preset IS NULL OR size_preset IN ('ENVELOPE','SMALL_BOX','MEDIUM_BOX',"
            "'LARGE_BOX')",
            name=op.f("ck_trip_items_size_preset"),
        ),
        sa.CheckConstraint(
            "(length_cm IS NULL) = (width_cm IS NULL) AND (width_cm IS NULL) = (height_cm IS NULL)",
            name=op.f("ck_trip_items_dimensions"),
        ),
        sa.CheckConstraint(
            "char_length(description) BETWEEN 2 AND 120", name=op.f("ck_trip_items_description")
        ),
        sa.CheckConstraint("height_cm BETWEEN 1 AND 2000", name=op.f("ck_trip_items_height_cm")),
        sa.CheckConstraint("length_cm BETWEEN 1 AND 2000", name=op.f("ck_trip_items_length_cm")),
        sa.CheckConstraint("line_no BETWEEN 1 AND 20", name=op.f("ck_trip_items_line_no")),
        sa.CheckConstraint("quantity BETWEEN 1 AND 999", name=op.f("ck_trip_items_quantity")),
        sa.CheckConstraint(
            "size_preset IS NOT NULL OR length_cm IS NOT NULL OR weight_per_piece_g <= 500",
            name=op.f("ck_trip_items_size_given"),
        ),
        sa.CheckConstraint(
            "weight_per_piece_g BETWEEN 1 AND 40000000",
            name=op.f("ck_trip_items_weight_per_piece_g"),
        ),
        sa.CheckConstraint("width_cm BETWEEN 1 AND 2000", name=op.f("ck_trip_items_width_cm")),
        sa.ForeignKeyConstraint(
            ["cargo_category_id"],
            ["cargo_categories.id"],
            name=op.f("fk_trip_items_cargo_category_id"),
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trips.id"], name=op.f("fk_trip_items_trip_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trip_items")),
        sa.UniqueConstraint("trip_id", "line_no", name=op.f("uq_trip_items_trip_id_line_no")),
    )
    op.create_index("ix_trip_items_trip", "trip_items", ["trip_id"], unique=False)
    op.create_table(
        "trip_offers",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("trip_id", sa.UUID(), nullable=False),
        sa.Column("driver_id", sa.UUID(), nullable=False),
        sa.Column("round", sa.SmallInteger(), nullable=False),
        sa.Column("rank_in_round", sa.SmallInteger(), nullable=False),
        sa.Column("score", sa.Numeric(precision=8, scale=4), nullable=False),
        sa.Column("pickup_distance_m", sa.Integer(), nullable=False),
        sa.Column("pickup_eta_s", sa.Integer(), nullable=True),
        sa.Column("driver_earning_santim", sa.BigInteger(), nullable=False),
        sa.Column(
            "is_category_upgrade", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("status", sa.Text(), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("decline_reason", sa.Text(), nullable=True),
        sa.Column(
            "sent_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("responded_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "status IN ('PENDING','ACCEPTED','DECLINED','EXPIRED','CANCELLED')",
            name=op.f("ck_trip_offers_status"),
        ),
        sa.ForeignKeyConstraint(
            ["driver_id"], ["drivers.user_id"], name=op.f("fk_trip_offers_driver_id")
        ),
        sa.ForeignKeyConstraint(["trip_id"], ["trips.id"], name=op.f("fk_trip_offers_trip_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trip_offers")),
    )
    op.create_index(
        "ix_trip_offers_driver",
        "trip_offers",
        ["driver_id", sa.literal_column("sent_at DESC")],
        unique=False,
    )
    op.create_index("ix_trip_offers_trip", "trip_offers", ["trip_id"], unique=False)
    op.create_index(
        "uq_trip_offers_one_pending_per_driver",
        "trip_offers",
        ["driver_id"],
        unique=True,
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.create_table(
        "trip_status_history",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("trip_id", sa.UUID(), nullable=False),
        sa.Column("from_status", sa.Text(), nullable=True),
        sa.Column("to_status", sa.Text(), nullable=False),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column("reason_code", sa.Text(), nullable=True),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column(
            "location",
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
        sa.Column("client_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("idempotency_key", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "actor_type IN ('CUSTOMER','DRIVER','ADMIN','SYSTEM')",
            name=op.f("ck_trip_status_history_actor_type"),
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trips.id"], name=op.f("fk_trip_status_history_trip_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trip_status_history")),
        sa.UniqueConstraint(
            "trip_id",
            "idempotency_key",
            name=op.f("uq_trip_status_history_trip_id_idempotency_key"),
        ),
    )
    op.create_index(
        "ix_trip_status_history_trip",
        "trip_status_history",
        ["trip_id", "created_at"],
        unique=False,
    )
    op.create_table(
        "trip_stops",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("trip_id", sa.UUID(), nullable=False),
        sa.Column("stop_type", sa.Text(), nullable=False),
        sa.Column("sequence", sa.SmallInteger(), nullable=False),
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
        sa.CheckConstraint(
            "stop_type IN ('PICKUP','DROPOFF','RETURN')", name=op.f("ck_trip_stops_stop_type")
        ),
        sa.ForeignKeyConstraint(
            ["trip_id"], ["trips.id"], name=op.f("fk_trip_stops_trip_id"), ondelete="CASCADE"
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trip_stops")),
        sa.UniqueConstraint("trip_id", "sequence", name=op.f("uq_trip_stops_trip_id_sequence")),
    )
    op.create_index(
        "ix_trip_stops_location", "trip_stops", ["location"], unique=False, postgresql_using="gist"
    )
    op.create_foreign_key(
        op.f("fk_drivers_current_trip_id"),
        "drivers",
        "trips",
        ["current_trip_id"],
        ["id"],
        use_alter=True,
    )
    op.create_foreign_key(
        op.f("fk_quotes_used_by_trip_id"),
        "quotes",
        "trips",
        ["used_by_trip_id"],
        ["id"],
        use_alter=True,
    )

    for key, value, kind, low, high, description in DISPATCH_SETTINGS:
        op.get_bind().execute(
            sa.text(
                "INSERT INTO system_settings (key, value, value_type, min_value, max_value, "
                "description) VALUES (:k, CAST(:v AS jsonb), :t, :lo, :hi, :d)"
            ),
            {"k": key, "v": value, "t": kind, "lo": low, "hi": high, "d": description},
        )


def downgrade() -> None:
    op.execute("DELETE FROM system_settings WHERE key LIKE 'dispatch.%'")
    op.drop_constraint(op.f("fk_quotes_used_by_trip_id"), "quotes", type_="foreignkey")
    op.drop_constraint(op.f("fk_drivers_current_trip_id"), "drivers", type_="foreignkey")
    op.drop_index("ix_trip_stops_location", table_name="trip_stops", postgresql_using="gist")
    op.drop_table("trip_stops")
    op.drop_index("ix_trip_status_history_trip", table_name="trip_status_history")
    op.drop_table("trip_status_history")
    op.drop_index(
        "uq_trip_offers_one_pending_per_driver",
        table_name="trip_offers",
        postgresql_where=sa.text("status = 'PENDING'"),
    )
    op.drop_index("ix_trip_offers_trip", table_name="trip_offers")
    op.drop_index("ix_trip_offers_driver", table_name="trip_offers")
    op.drop_table("trip_offers")
    op.drop_index("ix_trip_items_trip", table_name="trip_items")
    op.drop_table("trip_items")
    op.drop_table("trip_cargo_photos")
    op.drop_table("trip_cargo")
    op.drop_index(
        "uq_driver_assignments_active",
        table_name="driver_assignments",
        postgresql_where=sa.text("ended_at IS NULL"),
    )
    op.drop_index("ix_driver_assignments_trip", table_name="driver_assignments")
    op.drop_table("driver_assignments")
    op.drop_index(
        "uq_trips_one_active_per_customer",
        table_name="trips",
        postgresql_where=sa.text(
            "status IN ('SEARCHING','DRIVER_ASSIGNED','ARRIVED_AT_PICKUP','LOADING','IN_TRANSIT',"
            "'ARRIVED_AT_DROPOFF','DELIVERY_FAILED','RETURNING')"
        ),
    )
    op.drop_index(
        "ix_trips_status",
        table_name="trips",
        postgresql_where=sa.text(
            "status NOT IN ('COMPLETED','CANCELLED','NO_DRIVER_FOUND','RETURNED')"
        ),
    )
    op.drop_index(
        "ix_trips_payment_pending",
        table_name="trips",
        postgresql_where=sa.text("payment_status IN ('PENDING','FAILED')"),
    )
    op.drop_index(
        "ix_trips_order_reference",
        table_name="trips",
        postgresql_where=sa.text("customer_order_reference IS NOT NULL"),
    )
    op.drop_index("ix_trips_driver", table_name="trips")
    op.drop_index("ix_trips_customer", table_name="trips")
    op.drop_index("ix_trips_city_requested", table_name="trips")
    op.drop_table("trips")
    op.drop_table("driver_locations")
    op.drop_table("idempotency_keys")
    op.execute("DROP SEQUENCE trip_reference_seq")
