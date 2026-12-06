"""Database engine, session factory and the declarative base (DOC-09).

The naming convention matches the reference schema (pk_/fk_/uq_/ck_/ix_ prefixes)
so Alembic autogenerate produces predictable constraint names.
"""

from collections.abc import AsyncIterator

from sqlalchemy import Connection, MetaData, text
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)
from sqlalchemy.orm import DeclarativeBase

NAMING_CONVENTION = {
    "pk": "pk_%(table_name)s",
    "fk": "fk_%(table_name)s_%(column_0_name)s",
    "uq": "uq_%(table_name)s_%(column_0_N_name)s",
    "ck": "ck_%(table_name)s_%(constraint_name)s",
    "ix": "ix_%(table_name)s_%(column_0_N_name)s",
}


class Base(DeclarativeBase):
    metadata = MetaData(naming_convention=NAMING_CONVENTION)


def create_engine(database_url: str) -> AsyncEngine:
    return create_async_engine(database_url, pool_pre_ping=True, pool_size=10, max_overflow=10)


def create_session_factory(engine: AsyncEngine) -> async_sessionmaker[AsyncSession]:
    return async_sessionmaker(engine, expire_on_commit=False)


async def session_scope(factory: async_sessionmaker[AsyncSession]) -> AsyncIterator[AsyncSession]:
    async with factory() as session:
        yield session


async def ping(engine: AsyncEngine) -> None:
    async with engine.connect() as conn:
        await conn.execute(text("SELECT 1"))


class MigrationRoleError(RuntimeError):
    """Raised when migrations would run as the wrong database role (DOC-09 §9)."""


def check_migration_role(connection: Connection, expected_role: str) -> None:
    """Allow migrations only as ``expected_role`` and never as a superuser."""
    row = connection.execute(
        text("SELECT current_user, rolsuper FROM pg_roles WHERE rolname = current_user")
    ).one()
    user, is_superuser = str(row[0]), bool(row[1])
    if is_superuser:
        raise MigrationRoleError(
            f"Refusing to migrate as superuser {user!r}; use {expected_role!r}."
        )
    if user != expected_role:
        raise MigrationRoleError(
            f"Refusing to migrate as {user!r}; migrations run as {expected_role!r}."
        )
