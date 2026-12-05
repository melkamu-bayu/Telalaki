"""Application role may read but not modify Alembic's version table (DOC-09 §9).

The bootstrap's default privileges gave the app role INSERT/UPDATE/DELETE on every table
the migrator creates, including ``alembic_version``. This sets it to SELECT only.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05
"""

from collections.abc import Sequence

from alembic import op

from telalaki.core.config import get_settings
from telalaki.core.db_grants import app_table_grants_sql, quote_ident

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    for statement in app_table_grants_sql("alembic_version", get_settings().database_app_role):
        op.execute(statement)


def downgrade() -> None:
    role = quote_ident(get_settings().database_app_role)
    op.execute(f"GRANT SELECT, INSERT, UPDATE, DELETE ON TABLE alembic_version TO {role}")
