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

## Status (Milestone 1)
Only the foundation exists: health endpoints, error format, configuration and the empty modules.
No business endpoint is implemented yet.
