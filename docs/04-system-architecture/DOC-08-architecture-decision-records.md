# DOC-08 — Architecture Decision Records (ADR)

| Field | Value |
|---|---|
| Document ID | DOC-08 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — all ADRs Accepted 2026-12-05 |
| Owner | Solution Architect |

Format: Context → Decision → Alternatives → Consequences. New ADRs are appended with the next number; superseded ADRs keep their text and are marked "Superseded by ADR-xxx".

| ADR | Title | Status |
|---|---|---|
| ADR-001 | Modular monolith with four process types | Accepted |
| ADR-002 | Flutter for customer and driver apps | Accepted |
| ADR-003 | Next.js + TypeScript for admin portal with BFF | Accepted |
| ADR-004 | Python FastAPI, REST + WebSocket | Accepted |
| ADR-005 | PostgreSQL 16 + PostGIS as system of record | Accepted |
| ADR-006 | Redis + Celery for real-time state and background jobs | Accepted |
| ADR-007 | Upfront, versioned rule-based pricing | Accepted |
| ADR-008 | In-country, Kubernetes-portable hosting | Accepted |
| ADR-009 | Payment provider abstraction; Chapa first, direct telebirr second | Accepted |
| ADR-010 | Sentry-compatible error tracking, self-hostable | Accepted |
| ADR-011 | Double-entry ledger for all money movements | Accepted |
| ADR-012 | Redis GEO for live positions, PostGIS for history | Accepted |
| ADR-013 | Phone-OTP authentication with JWT access + rotating refresh tokens | Accepted |
| ADR-014 | Transactional outbox for domain events | Accepted |
| ADR-015 | UUIDv7 identifiers and integer-santim money | Accepted |
| ADR-016 | Goods-to-vehicle fit engine as a pure domain service | Accepted (CR-001) |
| ADR-017 | Placeholder price guard enforced in code | Accepted (CR-001) |
| ADR-018 | Merchant model: order reference now, accounts later | Accepted (CR-001) |

---

## ADR-001 — Modular monolith with four process types
**Status:** Accepted (2026-12-05).  
**Context.** Small team (A-16), strong consistency needs between bookings, payments and ledger, need for real-time features and future scale.
**Decision.** One backend codebase organised as modules with enforced boundaries (DOC-07 §6), deployed as `api`, `realtime`, `worker`, `scheduler` processes sharing one PostgreSQL database.
**Alternatives.** Microservices (rejected: operational overhead, distributed transactions); single process (rejected: WebSocket and job load would affect API latency).
**Consequences.** + Simple deploys and local transactions; + independent scaling per process type; − discipline required to keep boundaries (import-linter); extraction path documented (DOC-07 §14).

## ADR-002 — Flutter for customer and driver apps
**Status:** Accepted (2026-12-05).  
**Context.** Two mobile apps, Android-first with iOS later, low/mid-range devices, Amharic rendering, maps and background location.
**Decision.** Flutter with shared Dart packages (`telalaki_core`, `telalaki_ui`); Riverpod for state; go_router for navigation; drift for offline storage.
**Alternatives.** React Native; native Kotlin/Swift (see DOC-07 §2.1).
**Consequences.** + One language and design system for both apps; + consistent rendering; − background-location behaviour must be tested per Android OEM (battery optimisers).

## ADR-003 — Next.js + TypeScript admin portal with BFF
**Status:** Accepted (2026-12-05).  
**Context.** Data-dense admin UI, RBAC, MFA, need to keep tokens out of the browser.
**Decision.** Next.js App Router with TypeScript strict; route handlers act as BFF storing the backend session in httpOnly cookies; shadcn/ui + Tailwind design system.
**Consequences.** + Strong security posture; + mature table/chart/map libraries; − one more Node runtime to operate.

## ADR-004 — Python FastAPI, REST + WebSocket
**Status:** Accepted (2026-12-05).  
**Context.** Need async I/O for WebSockets and provider calls, strong validation, generated API docs.
**Decision.** FastAPI + Pydantic v2; REST (JSON) for commands/queries; WebSocket for driver location, offers and trip streams; OpenAPI 3.1 generated and published; Dart and TypeScript clients generated from it.
**Alternatives.** NestJS, Django, Go (DOC-07 §2.3). GraphQL rejected (caching, rate-limiting and authorisation complexity with little benefit).
**Consequences.** + Fast delivery; − CPU-heavy tasks offloaded to workers.

## ADR-005 — PostgreSQL 16 + PostGIS
**Status:** Accepted (2026-12-05).  
**Decision.** PostgreSQL is the system of record; PostGIS for service-area polygons, geofence checks, distance queries and GPS tracks.
**Consequences.** + ACID for trips/ledger; + powerful geo; − requires partitioning of high-volume GPS tables (planned).

## ADR-006 — Redis + Celery
**Status:** Accepted (2026-12-05).  
**Decision.** Redis for online-driver GEO index, presence, pub/sub fan-out, caches, rate limits, offer timers and Celery broker; Celery for background and scheduled jobs (Beat with single-instance lock).
**Consequences.** + Simple and proven; − Redis must be highly available (Sentinel); Redis data treated as reconstructable (NFR-DATA-04).

## ADR-007 — Upfront, versioned rule-based pricing
**Status:** Accepted (2026-12-05).  
**Context.** Transparency is a business objective (OBJ-4); disputes must be resolvable.
**Decision.** Price calculated server-side from versioned `price_rule_sets`; quote stores inputs, rule version and breakdown; trip locks the quote; exceptions defined in DOC-16 §4.
**Consequences.** + Reproducible fares; + safe rule changes; − Platform absorbs routing variance on some trips.

## ADR-008 — In-country, Kubernetes-portable hosting
**Status:** Accepted (2026-12-05).  
**Context.** Personal Data Protection Proclamation No. 1321/2024 requires personal data collected in Ethiopia to be stored locally, with cross-border transfer only under conditions (DOC-18 §11). Provider choice unresolved (Q-08).
**Decision.** Package everything as containers deployed by Helm to Kubernetes so the platform can run in an in-country data centre/cloud (default) or an approved international cloud without code change. Use only open, self-hostable components for data stores (PostgreSQL, Redis, MinIO/S3 API).
**Consequences.** + Compliance flexibility; − more operations effort if managed services are unavailable locally; budget for a DevOps engineer.

## ADR-009 — Payment provider abstraction; Chapa first
**Status:** Accepted (2026-12-05).  
**Context.** Chapa holds an NBE payment-gateway licence (received May 2022) and aggregates telebirr, CBE Birr, other wallets and cards, with split payments, transfers and webhooks. telebirr offers H5 web checkout and an In-App SDK via the Ethio telecom developer portal.
**Decision.** `PaymentProvider` port with adapters. MVP: Chapa hosted checkout for customer payments and driver wallet top-ups; Chapa Transfers (or manual bank transfer) for payouts. Phase 2: direct telebirr adapter. M-PESA Ethiopia evaluated later.
**Consequences.** + One integration covers most local methods; − aggregator fee on top of wallet fees (Q-06).

## ADR-010 — Sentry-compatible error tracking
**Status:** Accepted (2026-12-05).  
**Decision.** Use Sentry SDKs in all apps and backend; target a **self-hosted** Sentry-compatible server (GlitchTip or Sentry self-hosted) in-country so crash reports (which may contain personal data) stay local; PII scrubbing enabled. Firebase Crashlytics not used.
**Consequences.** + Data residency; − self-hosting overhead.

## ADR-011 — Double-entry ledger
**Status:** Accepted (2026-12-05).  
**Decision.** Every money movement is a `ledger_transaction` with ≥ 2 `ledger_entries` summing to zero across accounts (customer receivable, provider clearing, platform revenue, driver wallet, promo expense, refunds, payout clearing). Balances are derived; cached balance updated in the same transaction.
**Consequences.** + Auditability, reconciliation (BR-18); − more upfront modelling.

## ADR-012 — Redis GEO for live positions, PostGIS for history
**Status:** Accepted (2026-12-05).  
**Decision.** Online driver positions in Redis GEO sets per city with TTL presence; matching queries Redis; trip tracks persisted to partitioned PostGIS table in batches.
**Consequences.** + Low DB write load; + fast nearest-driver queries.

## ADR-013 — Phone OTP + JWT + rotating refresh tokens
**Status:** Accepted (2026-12-05).  
**Decision.** Mobile users authenticate with SMS OTP; backend issues short-lived JWT (15 min, EdDSA/ES256 signed, `kid` rotation) and opaque refresh tokens (hashed in DB, rotated on use, reuse detection revokes the session family). Admins use password + TOTP with server sessions via BFF.
**Consequences.** + No passwords for low-literacy users; − SMS cost and SIM-swap risk (mitigations DOC-18 §3).

## ADR-014 — Transactional outbox
**Status:** Accepted (2026-12-05).  
**Decision.** Domain events written to `outbox_events` in the same DB transaction; worker publishes/handles them at-least-once; handlers are idempotent.
**Consequences.** + No lost notifications/side effects; + path to external broker.

## ADR-015 — UUIDv7 identifiers and integer-santim money
**Status:** Accepted (2026-12-05).  
**Decision.** Primary keys UUIDv7; human-friendly references for trips (`TL-YYMMDD-XXXXX`) and tickets. Money as BIGINT santim with `currency` char(3).
**Consequences.** + No floating-point errors; + sortable IDs.

## ADR-016 — Goods-to-vehicle fit engine as a pure domain service
**Status:** Accepted (2026-12-05, CR-001).
**Context.** With vehicles from motorcycles to trucks, a wrong match (furniture offered to a motorcycle) wastes trips and harms trust. The same decision is needed in quoting, dispatch, manual assignment and the admin simulator.
**Decision.** One deterministic function `evaluate_fit(items, capacity, handling) → (ok, reasons[])` in the `fleet` module, implementing rules F1–F7 (DOC-15 §6.1), with no I/O. It is called with **category limits** at quote time and with the **driver's registered vehicle** at offer time. Limits and the fill factor come from configuration; results carry stable reason codes.
**Alternatives.** Rules spread across modules (rejected: drift); a rules engine/DSL (rejected: unnecessary for seven rules); ML-based fitting (future, needs data).
**Consequences.** + Fully unit- and property-testable (TC-FIT); + consistent explanations for customers, drivers and admins; − volumetric check is an approximation (fill factor), tuned from pilot data.

## ADR-017 — Placeholder price guard enforced in code
**Status:** Accepted (2026-12-05, CR-001).
**Context.** Prices are not yet approved (Q-19). Placeholder values must never reach real customers by accident.
**Decision.** Rule sets carry `is_placeholder` (default true). When `TELALAKI_ENV=production`, the `pricing` service refuses to publish placeholder sets and refuses quotes from them (`PRICING_NOT_APPROVED`). There is **no setting or flag** to switch the guard off; clearing the placeholder status needs `pricing.approve`, a reason and a different checker, and is audited.
**Consequences.** + Safe by default; + test environments keep working with placeholders; − production go-live requires the Owner-approved price list (DOC-16 §17).

## ADR-018 — Merchant model: order reference now, accounts later
**Status:** Accepted (2026-12-05, CR-001).
**Context.** Shops and supermarkets are target customers, but full merchant features would delay the MVP.
**Decision.** MVP: merchants book as customers; trips store an optional `customer_order_reference`. R1.2: a `merchants` module with business accounts and staff users, linked to customers by a nullable FK (additive migration). R2: merchant API and webhooks. R3: monthly invoicing. No merchant tables are created in the MVP.
**Consequences.** + MVP not delayed; + no destructive change later; − businesses share a personal login until R1.2.
