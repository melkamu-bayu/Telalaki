"""Baseline: require the PostgreSQL extensions used by the schema (DOC-09).

The extensions need superuser rights, so they are created by the database
administrator (locally: infra/docker/postgres/10-roles.sh), not by the migrator.
This migration fails early with a clear message if one is missing.
Tables are added module by module from Milestone 2.

Revision ID: 0001
Revises:
Create Date: 2026-12-05
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REQUIRED_EXTENSIONS = ("postgis", "citext", "pg_trgm")


def upgrade() -> None:
    rows = op.get_bind().execute(sa.text("SELECT extname FROM pg_extension")).scalars().all()
    missing = sorted(set(REQUIRED_EXTENSIONS) - set(rows))
    if missing:
        raise RuntimeError(
            f"Missing PostgreSQL extensions {missing}; a superuser must run "
            "CREATE EXTENSION for each before migrating."
        )


def downgrade() -> None:
    pass  # extensions are owned by the database administrator
