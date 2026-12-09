# Telalaki

**Telalaki (ተላላኪ)** is an on-demand, multi-vehicle goods delivery and transportation marketplace for Ethiopia. It connects people and businesses with the right vehicle to move their goods, from a single document to furniture, from any pickup location to any destination. It is not a passenger ride-hailing platform.

Project documentation (approved baseline v1.2.0): [`docs/README.md`](docs/README.md).

## Repository
| Path | What |
|---|---|
| [`apps/backend`](apps/backend) | FastAPI modular monolith (Python 3.12) |
| [`apps/customer_app`](apps/customer_app), [`apps/driver_app`](apps/driver_app) | Flutter apps (Android first) |
| [`apps/admin_web`](apps/admin_web), [`apps/public_web`](apps/public_web) | Next.js admin portal and public site |
| [`packages/`](packages) | Shared Dart packages: `telalaki_core`, `telalaki_ui` |
| [`infra/`](infra) | Docker Compose for local development, CI scripts |
| [`docs/`](docs) | Approved documentation (source of truth) |

**Status:** Milestone 1 (foundation). Health checks, error format, configuration, app skeletons and CI only — no business features yet.

## Prerequisites
Docker Desktop (WSL 2 on Windows), GNU make, [uv](https://docs.astral.sh/uv/) with Python 3.12, Flutter (stable), Node.js 24. For running the apps on Android: Android Studio with the Android SDK.

## Quick start
```sh
make env     # once: creates infra/docker/.env with random local passwords (git-ignored)
make up      # PostgreSQL + PostGIS, Redis, S3 store, Mailpit, migrations, API, worker, scheduler
```
| Service | URL |
|---|---|
| API | http://localhost:8000 (`/healthz`, `/readyz`, `/docs`) |
| Mailpit (test email) | http://localhost:8025 |
| S3 store | http://localhost:8333 |

Other commands: `make help`. Stop with `make down`; `make reset` also deletes local data.

## Checks
```sh
make backend-check              # ruff, mypy, import rules, unit tests
make backend-test-integration   # against the running stack
make schema-check               # docs/05-database-design/schema.sql on PostgreSQL + PostGIS
```
Flutter projects: `flutter analyze && flutter test`. Web apps: `npm run lint && npm run typecheck && npm run build`.
CI runs all of these on every pull request (`.github/workflows/`).

## Rules
Secrets never go into the repository (`.env` files are ignored; CI scans for secrets). Work happens on short-lived branches and reaches `main` through pull requests (DOC-20 §3).
