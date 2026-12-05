import pytest
from pydantic import ValidationError

from telalaki.core.db_grants import (
    APPEND_ONLY_TABLES,
    app_table_grants_sql,
    expected_app_privileges,
    grants_sql,
    quote_ident,
)
from tests.conftest import make_settings


def test_doc09_append_only_tables() -> None:
    assert {"audit_logs", "ledger_entries", "ledger_transactions"} == APPEND_ONLY_TABLES
    for table in APPEND_ONLY_TABLES:
        assert expected_app_privileges(table) == {"SELECT", "INSERT"}


def test_alembic_version_is_read_only_for_app() -> None:
    assert expected_app_privileges("alembic_version") == {"SELECT"}


def test_regular_tables_get_runtime_dml_only() -> None:
    privileges = expected_app_privileges("trips")
    assert privileges == {"SELECT", "INSERT", "UPDATE", "DELETE"}
    assert not privileges & {"TRUNCATE", "REFERENCES", "TRIGGER"}


def test_grants_sql_revokes_then_grants_exact_set() -> None:
    assert app_table_grants_sql("audit_logs", "telalaki_app") == [
        'REVOKE ALL ON TABLE "audit_logs" FROM "telalaki_app"',
        'GRANT SELECT, INSERT ON TABLE "audit_logs" TO "telalaki_app"',
    ]


@pytest.mark.parametrize("name", ['x"; DROP TABLE trips; --', "Trips", "1abc", "", "a" * 64])
def test_identifiers_are_validated(name: str) -> None:
    with pytest.raises(ValueError, match="invalid SQL identifier"):
        quote_ident(name)


def test_unknown_privilege_rejected() -> None:
    with pytest.raises(ValueError, match="invalid privilege set"):
        grants_sql("t", "telalaki_app", frozenset({"ALL"}))


def test_role_names_in_settings_are_validated() -> None:
    with pytest.raises(ValidationError):
        make_settings(database_app_role="app; DROP ROLE x")
    assert make_settings().database_migrator_role == "telalaki_migrator"
