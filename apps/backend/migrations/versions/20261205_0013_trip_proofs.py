"""Trip proofs (M5.4, FR-DRV-10/11): proof of pickup and delivery, as in the reference schema
(DOC-09 §3), and the DOC-13 §11 trip settings: geofences and delivery-code attempts.

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-05 21:55:09.832082
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from geoalchemy2 import Geography

revision: str = "0013"
down_revision: str | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# DOC-13 §11 [BASELINE]: key, JSON value, min, max, description.
TRIP_SETTINGS = (
    ("trip.pickup_geofence_m", "300", 50, 1000, "Arrival at pickup allowed within (m)"),
    ("trip.dropoff_geofence_m", "300", 50, 1000, "Arrival at drop-off allowed within (m)"),
    ("trip.delivery_code_max_attempts", "5", 3, 10, "Wrong delivery codes before support"),
)


def upgrade() -> None:
    op.create_table(
        "trip_proofs",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("trip_id", sa.UUID(), nullable=False),
        sa.Column("proof_type", sa.Text(), nullable=False),
        sa.Column("method", sa.Text(), nullable=False),
        sa.Column("receiver_name", sa.Text(), nullable=True),
        sa.Column("signature_file_id", sa.UUID(), nullable=True),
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
        sa.Column("distance_to_stop_m", sa.Integer(), nullable=True),
        sa.Column("override_by", sa.UUID(), nullable=True),
        sa.Column("override_reason", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "method IN ('DELIVERY_CODE','ADMIN_OVERRIDE','PHOTO_ONLY')",
            name=op.f("ck_trip_proofs_method"),
        ),
        sa.CheckConstraint(
            "proof_type IN ('PICKUP','DELIVERY','RETURN')", name=op.f("ck_trip_proofs_proof_type")
        ),
        sa.ForeignKeyConstraint(
            ["override_by"], ["admin_users.id"], name=op.f("fk_trip_proofs_override_by")
        ),
        sa.ForeignKeyConstraint(
            ["signature_file_id"], ["files.id"], name=op.f("fk_trip_proofs_signature_file_id")
        ),
        sa.ForeignKeyConstraint(["trip_id"], ["trips.id"], name=op.f("fk_trip_proofs_trip_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_trip_proofs")),
        sa.UniqueConstraint(
            "trip_id", "proof_type", name=op.f("uq_trip_proofs_trip_id_proof_type")
        ),
    )

    for key, value, low, high, description in TRIP_SETTINGS:
        op.get_bind().execute(
            sa.text(
                "INSERT INTO system_settings (key, value, value_type, min_value, max_value, "
                "description) VALUES (:k, CAST(:v AS jsonb), 'int', :lo, :hi, :d)"
            ),
            {"k": key, "v": value, "lo": low, "hi": high, "d": description},
        )


def downgrade() -> None:
    op.execute(
        "DELETE FROM system_settings WHERE key IN ('trip.pickup_geofence_m', "
        "'trip.dropoff_geofence_m', 'trip.delivery_code_max_attempts')"
    )
    op.drop_table("trip_proofs")
