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

## Local SMS codes
Locally, SMS codes are delivered to Mailpit: open http://localhost:8025 to read them.
`SMS_PROVIDER=local_mailpit` is refused outside local/test; staging and production do not
start until the real provider (AfroMessage, DOC-17 §5) is integrated in Phase 6.

## Admin accounts (Milestone 2.3)
There are no default admin credentials. Create the first Super Admin once per environment:

```sh
docker compose -f infra/docker/compose.yaml exec api python -m telalaki.entrypoints.admin_bootstrap --email you@example.et --name "Your Name"
```

It refuses if a Super Admin already exists and prints a single-use invite link (72 h). Open it
in the admin web (M2.5) or call `/v1/admin/auth/mfa/setup/start` and `/v1/admin/auth/mfa/setup`
with the token: set a password (12-128 characters, not breached, not your email name), add the
TOTP secret to an authenticator app and keep the 10 recovery codes. Locally, invite and reset
emails go to Mailpit (`EMAIL_PROVIDER=local_mailpit`, refused outside local/test).

`BREACHED_PASSWORDS_FILE` points at an offline SHA-1 list (HIBP `HASH:COUNT` format). Locally a
small built-in list stands in; staging and production refuse to start without the file.

## Status (Milestone 2.2)
Customer/driver authentication works end to end: SMS code request/verify, ES256 access
tokens, rotating refresh tokens with reuse detection, sessions and logout, device update,
customer and driver profile creation, suspension checks and account deletion requests.
Not yet: admin authentication and RBAC (M2.3), the Flutter and admin web screens (M2.4,
M2.5), the general per-user API rate limit, and real SMS delivery (Phase 6).
