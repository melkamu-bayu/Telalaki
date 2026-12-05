"""Driver onboarding: documents, status history, vehicles, vehicle documents and photos (M3.3).

Tables as in the reference schema (DOC-09 §3), plus the foreign key from
``drivers.active_vehicle_id`` to ``vehicles``. Additions: indexes ``ix_vehicles_driver`` and
``ix_vehicle_documents_vehicle`` for the per-driver and per-vehicle lookups of onboarding.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "vehicles",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("driver_id", sa.UUID(), nullable=False),
        sa.Column("category_id", sa.UUID(), nullable=False),
        sa.Column("make", sa.Text(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("year", sa.SmallInteger(), nullable=True),
        sa.Column("colour", sa.Text(), nullable=False),
        sa.Column("plate_region", sa.Text(), nullable=False),
        sa.Column("plate_code", sa.Text(), nullable=False),
        sa.Column("plate_number", sa.Text(), nullable=False),
        sa.Column("owner_name", sa.Text(), nullable=False),
        sa.Column("owner_is_driver", sa.Boolean(), server_default=sa.text("true"), nullable=False),
        sa.Column("capacity_kg", sa.Integer(), nullable=False),
        sa.Column("cargo_length_cm", sa.Integer(), nullable=False),
        sa.Column("cargo_width_cm", sa.Integer(), nullable=False),
        sa.Column("cargo_height_cm", sa.Integer(), nullable=False),
        sa.Column(
            "has_weather_cover", sa.Boolean(), server_default=sa.text("false"), nullable=False
        ),
        sa.Column("status", sa.Text(), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("status_reason", sa.Text(), nullable=True),
        sa.Column("approved_by", sa.UUID(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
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
            "status IN ('PENDING','APPROVED','REJECTED','SUSPENDED','RETIRED')",
            name=op.f("ck_vehicles_status"),
        ),
        sa.CheckConstraint("capacity_kg > 0", name=op.f("ck_vehicles_capacity_kg")),
        sa.CheckConstraint("cargo_height_cm > 0", name=op.f("ck_vehicles_cargo_height_cm")),
        sa.CheckConstraint("cargo_length_cm > 0", name=op.f("ck_vehicles_cargo_length_cm")),
        sa.CheckConstraint("cargo_width_cm > 0", name=op.f("ck_vehicles_cargo_width_cm")),
        sa.CheckConstraint("year BETWEEN 1970 AND 2100", name=op.f("ck_vehicles_year")),
        sa.ForeignKeyConstraint(
            ["approved_by"], ["admin_users.id"], name=op.f("fk_vehicles_approved_by")
        ),
        sa.ForeignKeyConstraint(
            ["category_id"], ["vehicle_categories.id"], name=op.f("fk_vehicles_category_id")
        ),
        sa.ForeignKeyConstraint(
            ["driver_id"], ["drivers.user_id"], name=op.f("fk_vehicles_driver_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicles")),
    )
    op.create_index("ix_vehicles_driver", "vehicles", ["driver_id"], unique=False)
    op.create_index(
        "ux_vehicles_plate_active",
        "vehicles",
        ["plate_region", "plate_code", "plate_number"],
        unique=True,
        postgresql_where=sa.text("status IN ('PENDING','APPROVED','SUSPENDED')"),
    )
    op.create_table(
        "driver_documents",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("driver_id", sa.UUID(), nullable=False),
        sa.Column("doc_type", sa.Text(), nullable=False),
        sa.Column("front_file_id", sa.UUID(), nullable=False),
        sa.Column("back_file_id", sa.UUID(), nullable=True),
        sa.Column("document_number", sa.Text(), nullable=True),
        sa.Column("issued_on", sa.Date(), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("rejection_code", sa.Text(), nullable=True),
        sa.Column("rejection_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.UUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "doc_type IN ('NATIONAL_ID','PASSPORT','DRIVING_LICENCE','TIN_CERTIFICATE',"
            "'POLICE_CLEARANCE','OPERATOR_LICENCE','OTHER')",
            name=op.f("ck_driver_documents_doc_type"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING','APPROVED','REJECTED','EXPIRED','SUPERSEDED')",
            name=op.f("ck_driver_documents_status"),
        ),
        sa.ForeignKeyConstraint(
            ["back_file_id"], ["files.id"], name=op.f("fk_driver_documents_back_file_id")
        ),
        sa.ForeignKeyConstraint(
            ["driver_id"], ["drivers.user_id"], name=op.f("fk_driver_documents_driver_id")
        ),
        sa.ForeignKeyConstraint(
            ["front_file_id"], ["files.id"], name=op.f("fk_driver_documents_front_file_id")
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"], ["admin_users.id"], name=op.f("fk_driver_documents_reviewed_by")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_driver_documents")),
    )
    op.create_index(
        "ix_driver_documents_driver", "driver_documents", ["driver_id", "doc_type"], unique=False
    )
    op.create_index(
        "ix_driver_documents_expiry",
        "driver_documents",
        ["expires_on"],
        unique=False,
        postgresql_where=sa.text("status = 'APPROVED'"),
    )
    op.create_table(
        "driver_status_history",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("driver_id", sa.UUID(), nullable=False),
        sa.Column("from_status", sa.Text(), nullable=True),
        sa.Column("to_status", sa.Text(), nullable=False),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("actor_type", sa.Text(), nullable=False),
        sa.Column("actor_id", sa.UUID(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "actor_type IN ('SYSTEM','ADMIN','DRIVER')",
            name=op.f("ck_driver_status_history_actor_type"),
        ),
        sa.ForeignKeyConstraint(
            ["driver_id"], ["drivers.user_id"], name=op.f("fk_driver_status_history_driver_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_driver_status_history")),
    )
    op.create_index(
        "ix_driver_status_history_driver",
        "driver_status_history",
        ["driver_id", sa.literal_column("created_at DESC")],
        unique=False,
    )
    op.create_table(
        "vehicle_documents",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("vehicle_id", sa.UUID(), nullable=False),
        sa.Column("doc_type", sa.Text(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column("document_number", sa.Text(), nullable=True),
        sa.Column("expires_on", sa.Date(), nullable=True),
        sa.Column("status", sa.Text(), server_default=sa.text("'PENDING'"), nullable=False),
        sa.Column("rejection_code", sa.Text(), nullable=True),
        sa.Column("rejection_note", sa.Text(), nullable=True),
        sa.Column("reviewed_by", sa.UUID(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "doc_type IN ('LIBRE','INSURANCE','INSPECTION','OWNER_AUTHORISATION','OTHER')",
            name=op.f("ck_vehicle_documents_doc_type"),
        ),
        sa.CheckConstraint(
            "status IN ('PENDING','APPROVED','REJECTED','EXPIRED','SUPERSEDED')",
            name=op.f("ck_vehicle_documents_status"),
        ),
        sa.ForeignKeyConstraint(
            ["file_id"], ["files.id"], name=op.f("fk_vehicle_documents_file_id")
        ),
        sa.ForeignKeyConstraint(
            ["reviewed_by"], ["admin_users.id"], name=op.f("fk_vehicle_documents_reviewed_by")
        ),
        sa.ForeignKeyConstraint(
            ["vehicle_id"], ["vehicles.id"], name=op.f("fk_vehicle_documents_vehicle_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicle_documents")),
    )
    op.create_index(
        "ix_vehicle_documents_expiry",
        "vehicle_documents",
        ["expires_on"],
        unique=False,
        postgresql_where=sa.text("status = 'APPROVED'"),
    )
    op.create_index(
        "ix_vehicle_documents_vehicle",
        "vehicle_documents",
        ["vehicle_id", "doc_type"],
        unique=False,
    )
    op.create_table(
        "vehicle_photos",
        sa.Column("id", sa.UUID(), nullable=False),
        sa.Column("vehicle_id", sa.UUID(), nullable=False),
        sa.Column("angle", sa.Text(), nullable=False),
        sa.Column("file_id", sa.UUID(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "angle IN ('FRONT','BACK','LEFT','RIGHT','CARGO_AREA','CARRIER_BOX','TRUNK',"
            "'INTERIOR_SEATS_FOLDED')",
            name=op.f("ck_vehicle_photos_angle"),
        ),
        sa.ForeignKeyConstraint(["file_id"], ["files.id"], name=op.f("fk_vehicle_photos_file_id")),
        sa.ForeignKeyConstraint(
            ["vehicle_id"], ["vehicles.id"], name=op.f("fk_vehicle_photos_vehicle_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_vehicle_photos")),
        sa.UniqueConstraint("vehicle_id", "angle", name=op.f("uq_vehicle_photos_vehicle_id_angle")),
    )
    op.create_foreign_key(
        op.f("fk_drivers_active_vehicle_id"), "drivers", "vehicles", ["active_vehicle_id"], ["id"]
    )


def downgrade() -> None:
    op.drop_constraint(op.f("fk_drivers_active_vehicle_id"), "drivers", type_="foreignkey")
    op.drop_table("vehicle_photos")
    op.drop_index("ix_vehicle_documents_vehicle", table_name="vehicle_documents")
    op.drop_index(
        "ix_vehicle_documents_expiry",
        table_name="vehicle_documents",
        postgresql_where=sa.text("status = 'APPROVED'"),
    )
    op.drop_table("vehicle_documents")
    op.drop_index("ix_driver_status_history_driver", table_name="driver_status_history")
    op.drop_table("driver_status_history")
    op.drop_index(
        "ix_driver_documents_expiry",
        table_name="driver_documents",
        postgresql_where=sa.text("status = 'APPROVED'"),
    )
    op.drop_index("ix_driver_documents_driver", table_name="driver_documents")
    op.drop_table("driver_documents")
    op.drop_index(
        "ux_vehicles_plate_active",
        table_name="vehicles",
        postgresql_where=sa.text("status IN ('PENDING','APPROVED','SUSPENDED')"),
    )
    op.drop_index("ix_vehicles_driver", table_name="vehicles")
    op.drop_table("vehicles")
