from typing import Any

import pytest

from telalaki.core.db import MigrationRoleError, check_migration_role


class _FakeResult:
    def __init__(self, row: tuple[Any, ...]) -> None:
        self._row = row

    def one(self) -> tuple[Any, ...]:
        return self._row


class _FakeConnection:
    def __init__(self, user: str, superuser: bool) -> None:
        self._row = (user, superuser)

    def execute(self, _statement: object) -> _FakeResult:
        return _FakeResult(self._row)


def test_migrator_role_allowed() -> None:
    check_migration_role(_FakeConnection("telalaki_migrator", False), "telalaki_migrator")  # type: ignore[arg-type]


def test_superuser_refused_even_with_expected_name() -> None:
    with pytest.raises(MigrationRoleError, match="superuser"):
        check_migration_role(_FakeConnection("telalaki_migrator", True), "telalaki_migrator")  # type: ignore[arg-type]


def test_postgres_superuser_refused() -> None:
    with pytest.raises(MigrationRoleError, match="superuser 'postgres'"):
        check_migration_role(_FakeConnection("postgres", True), "telalaki_migrator")  # type: ignore[arg-type]


def test_app_role_refused() -> None:
    with pytest.raises(MigrationRoleError, match="'telalaki_app'"):
        check_migration_role(_FakeConnection("telalaki_app", False), "telalaki_migrator")  # type: ignore[arg-type]
