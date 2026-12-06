"""Alembic environment (DOC-20 §8).

Migrations run only as the dedicated migrator role (DOC-09 §9): never as the application
role and never as a superuser. Objects are then owned by the migrator, and the application
role gets only the privileges in ``telalaki.core.db_grants``.
"""

import asyncio
import re
from logging.config import fileConfig

from alembic import context
from geoalchemy2 import alembic_helpers
from sqlalchemy.engine import Connection

from telalaki.core.config import get_settings
from telalaki.core.db import check_migration_role, create_engine
from telalaki.entrypoints.schema import metadata

target_metadata = metadata

# Tables created by PostGIS extensions (postgis, postgis_topology), not by our migrations.
EXTENSION_TABLES = frozenset({"spatial_ref_sys", "topology", "layer"})


# Monthly partitions of trip_location_points are created at run time (migration 0019).
PARTITION = re.compile(r"^trip_location_points_\d{4}_\d{2}$")


def _include_name(name: str | None, type_: str, _parent: object) -> bool:
    if type_ == "table" and name is not None and PARTITION.match(name):
        return False
    return not (type_ == "table" and name in EXTENSION_TABLES)


if context.config.config_file_name is not None:
    fileConfig(context.config.config_file_name, disable_existing_loggers=False)


def _run(connection: Connection) -> None:
    check_migration_role(connection, get_settings().database_migrator_role)
    # The check auto-began a transaction; end it so Alembic opens and commits its own.
    # (Otherwise every migration runs inside this transaction and is rolled back on close.)
    connection.commit()
    context.configure(
        connection=connection,
        target_metadata=target_metadata,
        compare_type=True,
        include_name=_include_name,
        render_item=alembic_helpers.render_item,
        transaction_per_migration=True,
    )
    with context.begin_transaction():
        context.run_migrations()


async def _run_async() -> None:
    engine = create_engine(get_settings().database_url.get_secret_value())
    async with engine.connect() as connection:
        await connection.run_sync(_run)
    await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("Offline SQL generation is not supported; run against a database.")
asyncio.run(_run_async())
