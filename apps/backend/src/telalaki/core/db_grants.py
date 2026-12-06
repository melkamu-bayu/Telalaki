"""Table privilege policy for the application role (DOC-09 §9).

Single source of truth used by migrations (to apply grants) and by the integration
tests (to verify the real database). The bootstrap SQL grants SELECT/INSERT/UPDATE/DELETE
on new tables by default; migrations must call :func:`app_table_grants_sql` for every
table listed here as an exception.
"""

import re

ALL_TABLE_PRIVILEGES = ("SELECT", "INSERT", "UPDATE", "DELETE", "TRUNCATE", "REFERENCES", "TRIGGER")
RUNTIME_DML = frozenset({"SELECT", "INSERT", "UPDATE", "DELETE"})

# Append-only: the application may add and read rows, never change or remove them.
APPEND_ONLY_TABLES = frozenset({"audit_logs", "ledger_entries", "ledger_transactions"})

# Alembic bookkeeping: the application may read the schema version, never change it.
READ_ONLY_TABLES = frozenset({"alembic_version"})

_IDENTIFIER = re.compile(r"^[a-z_][a-z0-9_]{0,62}$")


def quote_ident(name: str) -> str:
    """Quote a role or table name after strict validation (no injection via config)."""
    if not _IDENTIFIER.fullmatch(name):
        raise ValueError(f"invalid SQL identifier: {name!r}")
    return f'"{name}"'


def expected_app_privileges(table: str) -> frozenset[str]:
    if table in READ_ONLY_TABLES:
        return frozenset({"SELECT"})
    if table in APPEND_ONLY_TABLES:
        return frozenset({"SELECT", "INSERT"})
    return RUNTIME_DML


def grants_sql(table: str, role: str, privileges: frozenset[str]) -> list[str]:
    """SQL that sets ``role``'s privileges on ``table`` to exactly ``privileges``."""
    unknown = privileges - set(ALL_TABLE_PRIVILEGES)
    if unknown or not privileges:
        raise ValueError(f"invalid privilege set: {sorted(privileges)}")
    t, r = quote_ident(table), quote_ident(role)
    granted = ", ".join(p for p in ALL_TABLE_PRIVILEGES if p in privileges)
    return [f"REVOKE ALL ON TABLE {t} FROM {r}", f"GRANT {granted} ON TABLE {t} TO {r}"]


def app_table_grants_sql(table: str, app_role: str) -> list[str]:
    """SQL that sets the app role's privileges on ``table`` exactly to the policy."""
    return grants_sql(table, app_role, expected_app_privileges(table))
