"""Trip GPS tracks and receiver SMS (M6.6, FR-SYS-03, FR-CUS-29, DOC-09 §3/§5).

``trip_location_points`` as in the reference schema, partitioned by month. The application
role may not run DDL, so partitions are created through ``ensure_trip_location_partitions``:
a SECURITY DEFINER function owned by the migrator that can only add monthly partitions of
this table (the worker calls it daily; this migration creates the current month and the
next three). Also the SMS templates for the receiver (tracking link and delivery code on
assignment, arrival at drop-off); the Amharic texts await review by a native speaker.

Revision ID: 0019
Revises: 0018
Create Date: 2026-12-06 03:02:11.120375
"""

import uuid
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography

from telalaki.core.config import get_settings
from telalaki.core.db_grants import quote_ident

revision: str = "0019"
down_revision: str | None = "0018"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

ENSURE_PARTITIONS = """
CREATE FUNCTION ensure_trip_location_partitions(months_ahead integer) RETURNS integer
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
    first_month date := date_trunc('month', now() AT TIME ZONE 'UTC')::date;
    month_start date;
    part text;
    created integer := 0;
BEGIN
    IF months_ahead IS NULL OR months_ahead < 0 OR months_ahead > 12 THEN
        RAISE EXCEPTION 'months_ahead must be between 0 and 12';
    END IF;
    FOR i IN 0..months_ahead LOOP
        month_start := (first_month + make_interval(months => i))::date;
        part := 'trip_location_points_' || to_char(month_start, 'YYYY_MM');
        IF to_regclass('public.' || part) IS NULL THEN
            EXECUTE format(
                'CREATE TABLE public.%I PARTITION OF public.trip_location_points'
                ' FOR VALUES FROM (%L) TO (%L)',
                part,
                month_start::timestamptz,
                (month_start + interval '1 month')::timestamptz
            );
            created := created + 1;
        END IF;
    END LOOP;
    RETURN created;
END
$$
"""

TEMPLATES = (
    (
        "receiver.trip_assigned",
        (
            "en",
            "Telalaki: goods are on the way to you ({{reference}}). Driver {{driver_name}},"
            " {{plate}}. Track: {{link}} Your delivery code is {{code}}: give it to the"
            " driver only when you have received the goods.",
        ),
        (
            "am",
            "ተላላኪ፦ ዕቃ ወደ እርስዎ እየመጣ ነው ({{reference}})። ሹፌር {{driver_name}}፣ {{plate}}።"
            " ይከታተሉ፦ {{link}} የማስረከቢያ ኮድዎ {{code}} ነው፤ ዕቃውን ሲቀበሉ ብቻ ለሹፌሩ ይስጡ።",
        ),
    ),
    (
        "receiver.driver_arrived",
        (
            "en",
            "Telalaki: the driver has arrived with your goods ({{reference}}). Check them,"
            " then give the driver your delivery code.",
        ),
        (
            "am",
            "ተላላኪ፦ ሹፌሩ ዕቃዎን ይዞ ደርሷል ({{reference}})። ዕቃውን አረጋግጠው የማስረከቢያ ኮድዎን ለሹፌሩ ይስጡ።",
        ),
    ),
)


def upgrade() -> None:
    op.create_table(
        "trip_location_points",
        sa.Column("trip_id", sa.Uuid(), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("driver_id", sa.Uuid(), nullable=False),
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
        sa.Column("speed_mps", sa.Numeric(precision=5, scale=2), nullable=True),
        sa.Column("heading_deg", sa.SmallInteger(), nullable=True),
        sa.Column("accuracy_m", sa.Numeric(precision=6, scale=1), nullable=True),
        sa.Column("is_mock", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.Column(
            "received_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("trip_id", "recorded_at", name=op.f("pk_trip_location_points")),
        postgresql_partition_by="RANGE (recorded_at)",
    )
    op.create_index(
        "ix_tlp_driver_time", "trip_location_points", ["driver_id", "recorded_at"], unique=False
    )
    op.execute(ENSURE_PARTITIONS)
    app_role = quote_ident(get_settings().database_app_role)
    op.execute("REVOKE ALL ON FUNCTION ensure_trip_location_partitions(integer) FROM PUBLIC")
    op.execute(f"GRANT EXECUTE ON FUNCTION ensure_trip_location_partitions(integer) TO {app_role}")
    op.execute("SELECT ensure_trip_location_partitions(3)")

    insert = sa.text(
        "INSERT INTO notification_templates (id, event_code, channel, language_code, body)"
        " VALUES (:id, :e, 'SMS', :l, :b)"
    )
    for event, *texts in TEMPLATES:
        for lang, body in texts:
            op.get_bind().execute(insert, {"id": uuid.uuid4(), "e": event, "l": lang, "b": body})


def downgrade() -> None:
    # Sent notifications keep their text; only the link to the template goes.
    op.execute(
        "UPDATE notifications SET template_id = NULL WHERE template_id IN"
        " (SELECT id FROM notification_templates"
        " WHERE event_code IN ('receiver.trip_assigned', 'receiver.driver_arrived'))"
    )
    op.execute(
        "DELETE FROM notification_templates"
        " WHERE event_code IN ('receiver.trip_assigned', 'receiver.driver_arrived')"
    )
    op.execute("DROP FUNCTION ensure_trip_location_partitions(integer)")
    op.drop_index("ix_tlp_driver_time", table_name="trip_location_points")
    op.drop_table("trip_location_points")  # drops its partitions
