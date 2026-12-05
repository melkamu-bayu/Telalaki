# DOC-07 — System Architecture Document

| Field | Value |
|---|---|
| Document ID | DOC-07 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved (D-01, D-02, D-03) |
| Owner | Solution Architect |
| Related | DOC-08 (ADRs), DOC-09, DOC-10, DOC-17, DOC-18, DOC-20, `diagrams/` |

## Table of contents
1. Architecture goals · 2. Technology evaluation · 3. Final recommended stack · 4. System context · 5. Application boundaries · 6. Backend modular monolith · 7. Runtime processes · 8. Real-time design · 9. Data architecture · 10. Integration architecture · 11. Mobile architecture · 12. Admin web architecture · 13. Cross-cutting concerns · 14. Evolution path · 15. Repository structure

## 1. Architecture goals (drivers)
1. **Correctness of trips and money** (no double assignment, no lost payment).
2. **Real-time** tracking and dispatch under poor connectivity.
3. **Low operating cost and small-team maintainability.**
4. **Data localisation compliance** (A-15) and provider portability.
5. **Scalable** to design headroom (DOC-06 §1) without rewrite.
6. **Localizable and multi-market ready.**

## 2. Technology evaluation
Scores 1 (poor) – 5 (excellent). Weighted: cost 20 %, maintainability 20 %, performance 15 %, security 15 %, scalability 15 %, local suitability (talent, offline, devices) 15 %.

### 2.1 Mobile
| Option | Cost | Maint. | Perf. | Sec. | Scal. | Local | Weighted |
|---|---|---|---|---|---|---|---|
| **Flutter (Dart)** — one codebase, 2 apps, shared packages | 5 | 4 | 4 | 4 | 4 | 4 | **4.2** |
| React Native (TS) | 5 | 4 | 3 | 4 | 4 | 4 | 4.0 |
| Native Kotlin + Swift | 2 | 3 | 5 | 5 | 4 | 3 | 3.6 |
Flutter wins on single codebase for two apps, consistent UI on low-end Android, strong maps/location/FCM plugins, and growing local developer pool. → ADR-002.

### 2.2 Admin web
| Option | Notes | Result |
|---|---|---|
| **Next.js (React) + TypeScript** | SSR for auth-protected BFF, large ecosystem (tables, charts, maps), TypeScript safety | **Selected** (ADR-003) |
| React SPA (Vite) + TS | Simpler hosting; tokens in browser storage or separate BFF required | Viable alternative |
| Flutter Web | Code reuse; weaker for data-dense dashboards, SEO not needed | Rejected |

### 2.3 Backend
| Option | Strengths | Weaknesses | Result |
|---|---|---|---|
| **Python FastAPI** | Async I/O (WebSockets), Pydantic validation, auto OpenAPI, strong data/reporting ecosystem, readable | CPU-bound work slower (mitigated: workers) | **Selected** (ADR-004) |
| NestJS (Node/TS) | Same language as admin, good WebSockets | Less mature for geo/reporting; ORM choices weaker | Alternative |
| Django + DRF | Batteries included admin | Async/WebSocket via Channels adds complexity | Alternative |
| Go | Performance | Smaller local talent pool; slower feature velocity | Rejected for MVP |

### 2.4 Data
| Concern | Selected | Alternatives considered |
|---|---|---|
| System of record | **PostgreSQL 16** | MySQL (weaker geo), MongoDB (weak for ledger/relations) |
| Geo | **PostGIS 3.4** (geofences, distance, track storage) | Application-side geo math |
| Hot state | **Redis 7** (GEO index for online drivers, pub/sub, rate limits, cache, Celery broker) | In-DB only (higher DB load) |
| Background jobs | **Celery 5** + Redis broker, Celery Beat with lock | Dramatiq, arq, RQ |
| Object storage | **S3-compatible** (MinIO in-country or provider S3) | DB blobs (rejected) |

### 2.5 Architecture style
| Style | Assessment |
|---|---|
| Microservices | Premature: high ops cost, distributed transactions across booking/payment/ledger. **Rejected for MVP.** |
| **Modular monolith** | Single deployable, strict module boundaries, single DB with schema-per-module ownership, separate process types for scaling. **Selected** (ADR-001). |
| Serverless | Long-lived WebSockets and data residency constraints make it unsuitable. |

## 3. Final recommended stack (D-01)
| Layer | Technology |
|---|---|
| Customer & driver apps | Flutter (stable channel, Dart 3), Riverpod 2, go_router, dio, freezed/json_serializable, flutter_secure_storage, drift (SQLite offline outbox), google_maps_flutter, geolocator (+ Android foreground service), firebase_messaging, flutter_localizations + ARB (intl), image_picker + flutter_image_compress, Sentry Flutter SDK |
| Admin portal & public web | Next.js (App Router) + TypeScript (strict), TanStack Query, TanStack Table, Tailwind CSS + shadcn/ui (Radix), react-hook-form + zod, Recharts, @vis.gl/react-google-maps, next-intl, Playwright |
| Backend | Python 3.12, FastAPI, Pydantic v2, SQLAlchemy 2 (async, asyncpg), Alembic, GeoAlchemy2, Celery 5, redis-py, httpx, structlog, OpenTelemetry, WeasyPrint (PDF receipts), argon2-cffi, PyJWT |
| Data | PostgreSQL 16 + PostGIS 3.4, Redis 7, S3-compatible object storage |
| Infra | Docker, Kubernetes (managed where available, k3s for in-country VMs), Helm, NGINX Ingress, cert-manager, GitHub Actions, container registry |
| Observability | Prometheus, Grafana, Loki, Alertmanager, Sentry-compatible error tracking (self-hosted GlitchTip or Sentry, ADR-010), OpenTelemetry traces (Tempo optional) |
| Secrets | Kubernetes Secrets encrypted at rest + External Secrets/Vault (HashiCorp Vault or provider secret manager) |

## 4. System context
See `diagrams/system-context.md`. External actors: Customer, Receiver, Driver, Admin staff; external systems: Google Maps Platform, Chapa, telebirr, SMS provider, FCM, Email provider, Object storage, Monitoring.

## 5. Application boundaries
| Application | Responsibility | Must NOT |
|---|---|---|
| Customer app | Booking UX, tracking display, payments UX, history, support | Calculate prices or decide matching (server authoritative) |
| Driver app | Onboarding capture, availability, offers, trip execution, location publishing, earnings display | Change trip state without server confirmation (except offline queue with server validation) |
| Admin portal | Operations, configuration, finance, support | Access DB directly; all through Admin API with RBAC |
| Public web | Landing page, receiver tracking page (token-based) | Expose personal data |
| Backend API | Single source of truth, all business rules | — |

## 6. Backend modular monolith
See `diagrams/component-architecture.md`.

### 6.1 Modules
| Module | Owns (tables) | Key responsibilities |
|---|---|---|
| `identity` | users, otp_challenges, sessions, devices (incl. push tokens) | OTP, tokens, sessions |
| `admin` | admin_users, admin_sessions, roles, permissions, role_permissions, admin_user_roles | Admin auth, MFA, RBAC |
| `customers` | customers, saved_places | Customer profile |
| `drivers` | drivers, driver_documents, driver_status_history, driver_performance_daily | Onboarding, verification, status, performance |
| `fleet` | vehicles, vehicle_categories, city_vehicle_categories, vehicle_category_cargo_rules, vehicle_documents, vehicle_photos | Vehicles, categories, fit matrix; **fit engine** (rules F1–F7, pure domain functions used by pricing, dispatch and admin) |
| `catalog` | countries, cities, service_areas, cargo_categories, service_types, city_service_types, system_settings, languages | Reference data & configuration |
| `pricing` | price_rule_sets, price_rules, price_service_adjustments, price_fee_items, commission_rules, cancellation_fee_rules, quotes | Quotes & fares; placeholder guard (ADR-017) |
| `promotions` | promotions, promotion_redemptions | Promo validation & redemption |
| `bookings` | trips, trip_stops, trip_cargo, trip_items, trip_cargo_photos, trip_status_history, trip_proofs | Trip lifecycle/state machine |
| `dispatch` | trip_offers, driver_assignments | Matching (incl. own-vehicle fit and optional category upgrade), offers |
| `merchants` *(reserved, R1.2 — ADR-018)* | — (no tables in MVP) | Business accounts; MVP keeps only `customer_order_reference` on trips |
| `tracking` | driver_locations (latest), trip_location_points | Location ingest, streaming |
| `payments` | payments, payment_attempts, refunds, provider_webhook_events | Provider integration |
| `ledger` | ledger_accounts (driver wallets are ledger accounts), ledger_transactions, ledger_entries, payout_methods, payouts, payout_batches | Money movement, commissions, earnings |
| `ratings` | ratings | Ratings & aggregates |
| `support` | support_tickets (complaints and disputes are ticket types), ticket_messages, incidents | Support desk |
| `notifications` | notification_templates, notifications | Push/SMS/email/inbox |
| `media` | files | Uploads, signed URLs, scanning |
| `reporting` | analytics_events, report_daily_metrics | KPIs, reports |
| `audit` | audit_logs | Immutable audit |
| `core` (shared kernel) | outbox_events, idempotency_keys | Outbox, idempotency |

### 6.2 Module rules
1. A module exposes a **service interface** (`<module>/api.py`) — other modules call only that interface, never another module's repositories or tables.
2. Cross-module side effects use **domain events** published in-process after commit via a transactional **outbox** table (`outbox_events`) processed by the worker (guarantees delivery, enables later extraction).
3. Each module folder: `api.py` (public interface), `router.py` (HTTP), `schemas.py` (Pydantic), `models.py` (SQLAlchemy), `repository.py`, `service.py`, `events.py`, `tasks.py` (Celery), `tests/`.
4. Enforced in CI by import-linter contracts.

## 7. Runtime processes
| Process | Command | Scaling | Purpose |
|---|---|---|---|
| `api` | uvicorn (gunicorn workers) | HPA on CPU/latency, min 2 | REST API for apps, admin, webhooks |
| `realtime` | uvicorn WebSocket app | min 2; sticky not required (Redis pub/sub) | Driver location ingest, offers, customer trip stream |
| `worker` | celery worker (queues: `default`, `dispatch`, `notifications`, `payments`, `reports`) | per-queue replicas | Async tasks, outbox processing |
| `scheduler` | celery beat (single active via Redis lock) | 1 | Periodic jobs (FR-SYS-07) |
| `admin-web` | Next.js server | min 2 | Admin portal + BFF |
| `public-web` | Next.js server | min 2 | Landing + tracking page |

## 8. Real-time design
- **Driver location:** driver app sends `location.update` over WebSocket every 5 s while on a trip, every 15 s while idle online (adaptive by speed/battery) [BASELINE]. If WebSocket unavailable, batches via `POST /v1/driver/locations` (up to 50 points).
- **Storage:** latest position → Redis `GEOADD drivers:online:{city}` + hash `driver:{id}:loc` (TTL 120 s); trip points → buffered and bulk-inserted into `trip_location_points` every 10 s by worker.
- **Fan-out:** realtime process publishes to Redis channel `trip:{trip_id}`; all realtime replicas subscribed for connected customers/admins forward messages.
- **Offers:** dispatch worker publishes `offer.new` to channel `driver:{driver_id}`; also sends high-priority FCM data message as fallback.
- **Presence:** driver considered online if last heartbeat < 60 s; otherwise excluded from matching.

## 9. Data architecture
- Single PostgreSQL cluster; one **schema per module** is optional — MVP uses the `public` schema with table ownership documented (DOC-09) to keep migrations simple. ← [DECISION within D-02]
- Read replica used for reports and admin heavy lists.
- UUIDv7 primary keys (time-ordered) generated in application.
- Soft delete only where needed (`deleted_at`) — never for ledger or audit.

## 10. Integration architecture
All providers behind **ports/adapters**: `PaymentProvider`, `SmsProvider`, `PushProvider`, `EmailProvider`, `MapsProvider`, `StorageProvider`. Adapters are selected by configuration per country. Outbound calls use httpx with timeouts (connect 3 s, read 10 s), retries with exponential back-off for idempotent operations, and circuit breakers. Details DOC-17.

## 11. Mobile architecture
- **Monorepo packages:** `telalaki_core` (models, API client generated from OpenAPI, auth, storage, localization, logging), `telalaki_ui` (design system components), `customer_app`, `driver_app`.
- **Layering:** presentation (widgets) → application (Riverpod notifiers/controllers) → domain (entities, use cases) → data (repositories, API, local DB).
- **Offline:** driver app persists trip actions in a drift (SQLite) outbox with idempotency keys; a sync service flushes in order when online.
- **Background location:** Android foreground service with persistent notification while online; permissions flow "While in use" → explain → "Allow all the time" only if required by Play policy review (DOC-20 §12).
- **Security:** tokens in flutter_secure_storage (Android Keystore / iOS Keychain); no PII in logs; root/jailbreak detection informational only.

## 12. Admin web architecture
- Next.js App Router; server components for initial data where useful; client components with TanStack Query for interactive tables.
- **BFF pattern:** browser ↔ Next.js route handlers (httpOnly, Secure, SameSite=Strict cookies holding session) ↔ Backend Admin API (bearer token). Tokens never exposed to browser JS.
- RBAC: permissions fetched at login; UI hides unauthorised actions; **backend enforces** every permission.
- Live map via WebSocket through BFF-issued short-lived WS ticket.

## 13. Cross-cutting concerns
| Concern | Approach |
|---|---|
| Validation | Pydantic schemas at API edge; DB constraints as last line |
| Errors | RFC 9457 Problem Details JSON (DOC-10 §6) |
| Idempotency | `Idempotency-Key` header on POSTs that create money/trip effects |
| Concurrency | Optimistic version columns on trips; `SELECT … FOR UPDATE SKIP LOCKED` for dispatch |
| Time | UTC in storage; server time authoritative; client timestamps recorded separately |
| i18n | Accept-Language + user preference; message keys server-side |
| Feature flags | `feature_flags` setting group in `system_settings`, cached |
| Config | 12-factor env vars for infra; business config in DB |

## 14. Evolution path
1. Extract `tracking` + `realtime` into a separate service when location writes > 2,000/s.
2. Extract `notifications` when multi-country template volume grows.
3. Introduce a message broker (e.g., RabbitMQ/Kafka) when outbox volume requires.
4. Partition `trip_location_points` by month (planned from day one, DOC-09).

## 15. Repository structure
```
telalaki/
├── apps/
│   ├── backend/              # FastAPI modular monolith
│   │   ├── src/telalaki/
│   │   │   ├── core/         # config, db, security, errors, i18n, events, outbox
│   │   │   ├── modules/      # identity, admin, customers, drivers, fleet, catalog, pricing,
│   │   │   │                 # promotions, bookings, dispatch, tracking, payments, ledger,
│   │   │   │                 # ratings, support, notifications, media, reporting, audit
│   │   │   ├── entrypoints/  # api.py, realtime.py, worker.py, scheduler.py
│   │   │   └── integrations/ # provider adapters
│   │   ├── migrations/       # Alembic
│   │   └── tests/
│   ├── customer_app/         # Flutter
│   ├── driver_app/           # Flutter
│   ├── admin_web/            # Next.js
│   └── public_web/           # Next.js (landing + tracking)
├── packages/
│   ├── telalaki_core/        # Dart shared
│   └── telalaki_ui/          # Dart design system
├── infra/
│   ├── docker/               # Dockerfiles, compose for local
│   ├── helm/                 # charts per process
│   └── provisioning/         # Terraform/Ansible per hosting option
├── docs/                     # this documentation
└── .github/workflows/
```
