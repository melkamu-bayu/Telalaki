# Telalaki backend

FastAPI modular monolith (DOC-07 §6). One Docker image runs every process; `TELALAKI_PROCESS`
selects `api`, `realtime`, `worker`, `scheduler` or `migrate`.

## Run locally
From the repository root: `make env` (once), then `make up`. API at http://localhost:8000
(`/healthz`, `/readyz`, `/docs`).

## Develop without Docker
```sh
uv sync                      # Python 3.12 + all dependencies into .venv
make backend-check           # ruff, mypy, import-linter, unit tests
make backend-test-integration  # needs `make up` (PostgreSQL + PostGIS, Redis)
```

## Layout
| Path | Purpose |
|---|---|
| `src/telalaki/core/` | Config (`TELALAKI_ENV`), logging, RFC 9457 errors, request id, UUIDv7, DB, Redis, health |
| `src/telalaki/modules/` | 19 business modules; other modules import only `<module>/api.py` |
| `src/telalaki/entrypoints/` | `api`, `realtime`, `worker` (Celery worker and beat) |
| `src/telalaki/integrations/` | Provider adapters (DOC-17), from Phase 6 |
| `migrations/` | Alembic. Tables are added with their models; `docs/05-database-design/schema.sql` is the design reference |

## Database roles (DOC-09 §9)
| Role | Used by | Can |
|---|---|---|
| `telalaki_migrator` | `migrate` process only | Create, alter and drop tables (owns them). No superuser rights. |
| `telalaki_app` | api, realtime, worker, scheduler | Read and write data. Not on `alembic_version` (read only) or `audit_logs` / `ledger_*` (insert and read only). Never create, alter, drop or truncate. |

- Roles and extensions: `infra/db/bootstrap-roles.sql`, run once per environment by a DBA (locally automatic on a fresh volume; `make reset` recreates it).
- Migrations stop with an error unless connected as `telalaki_migrator`, and never run as a superuser.
- A migration that creates `audit_logs`, `ledger_entries` or `ledger_transactions` must apply
  `telalaki.core.db_grants.app_table_grants_sql(table, settings.database_app_role)`.
  `tests/integration/test_db_permissions.py` checks every table against that policy with real SQL.

## Secrets (DOC-18 §3, §6)
`make env` generates local values (it only adds missing keys to an existing `.env`):

| Variable | Purpose |
|---|---|
| `OTP_PEPPER` | HMAC key for SMS codes (at least 32 bytes) |
| `JWT_SIGNING_KEYS` | ES256 keys for customer/driver access tokens: `{"current": kid, "keys": {kid: d}}` |
| `FIELD_ENCRYPTION_LOCAL_KEY` | AES-256-GCM key for encrypted columns. **Local and test only**: staging and production refuse to start until the production key provider is decided. |

## Schema changes
Change the models, then generate a migration from the running local database as the migrator
role and review it: `uv run alembic revision --autogenerate -m "..."`. The integration tests run
`alembic check`, so a model that differs from the migrations fails CI.

## Status (Milestone 2.1)
Security primitives (OTP hashing, ES256 access tokens, opaque tokens, field encryption),
the Redis rate limiter, the hash-chained audit log and the identity/admin/audit schema exist.
No authentication endpoint is implemented yet (M2.2 and M2.3).
