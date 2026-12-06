# DOC-09 — Database Design and ERD

| Field | Value |
|---|---|
| Document ID | DOC-09 |
| Version | 1.2.6 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Database Architect |
| Artefacts | `schema.sql` (reference DDL, 72 tables plus partitions; v1.2.0 parsed with the PostgreSQL 16 parser — full execution on PostgreSQL 16 + PostGIS is a Milestone 1 acceptance check), `../diagrams/database-erd.md` |

## Table of contents
1. Design principles · 2. ERD · 3. Table catalogue · 4. Keys and relationships · 5. Key integrity rules · 6. Indexing strategy · 7. Data validation rules · 8. Partitioning and retention · 9. Access control in the database · 10. Migration strategy · 11. Backup and recovery · 12. Seed data

## 1. Design principles
1. **3NF** for transactional data; deliberate denormalisation only for (a) money snapshots on `trips` (immutability of what was charged) and (b) cached aggregates (`rating_avg`, `balance_santim`) recomputed by jobs.
2. **UUIDv7** primary keys (ADR-015); `BIGSERIAL` only for `audit_logs` (ordering + hash chain).
3. **Money** as `BIGINT` santim + `currency CHAR(3)`.
4. **Time** as `timestamptz` UTC; business dates (`DATE`) in Africa/Addis_Ababa.
5. **Status** as `TEXT` with `CHECK` constraints (cheaper migrations than PG enums).
6. **Geo** as `GEOGRAPHY(…, 4326)` (metres-based distance functions).
7. **Never physically delete** trips, payments, ledger, audit, ratings. Personal data deletion = anonymisation (FR-AUTH-09).
8. **Module ownership:** every table belongs to exactly one backend module (DOC-07 §6.1); other modules read via service interfaces.

## 2. ERD
See `../diagrams/database-erd.md` (4 domain views).

## 3. Table catalogue
| Table | Module | Description |
|---|---|---|
| languages | catalog | Supported UI languages (en, am). |
| countries | catalog | Country-level settings: currency, phone prefix/regex, timezone, default language. |
| cities | catalog | Operating cities with centre point. |
| service_areas | catalog | Polygons where bookings are allowed. |
| cargo_categories | catalog | Cargo types with surcharge (basis points) and flags (suggests helpers, requires dimensions, requires photo, prohibited); bilingual names. |
| service_types | catalog | Customer entry points (EXPRESS…GENERAL) with defaults: cargo categories, size presets, helpers offered, loading step, stuck-trip thresholds (v1.2.0). |
| city_service_types | catalog | Service-type activation per city. |
| system_settings | catalog | Typed key/value business configuration with validation ranges (DOC-13 §11 lists keys). |
| files | media | Metadata of every uploaded object; scan and lifecycle status. |
| users | identity | One row per phone number (person). Customer and driver profiles hang off it. |
| otp_challenges | identity | OTP issuance with hashed code, attempts, expiry. |
| devices | identity | App installations per user incl. FCM push token. |
| sessions | identity | Refresh-token sessions with rotation family for reuse detection. |
| admin_users | admin | Staff accounts with Argon2id password and encrypted TOTP secret. |
| admin_sessions | admin | Server-side admin sessions (BFF), idle/absolute timeouts. |
| roles, permissions, role_permissions, admin_user_roles | admin | RBAC; role grants may be city-scoped. |
| admin_auth_tokens | admin | Single-use admin invite and password-reset links (FR-AUTH-06/07); only the SHA-256 of the token is stored. Added in v1.2.3 (§10). |
| admin_recovery_codes | admin | Hashed TOTP recovery codes, 10 per enrolment (DOC-18 §3). Added in v1.2.3 (§10). |
| user_consents | identity | Accepted Terms of Service / Privacy Notice version per user and app (DOC-11 CS-05). Added in v1.2.4 (§10). |
| customers | customers | Customer profile, status, aggregates. |
| saved_places | customers | Customer saved locations with landmark notes. |
| vehicle_categories | fleet | Bookable vehicle types with vehicle class, cargo-space type, capacity and dimension limits, piece and single-item limits, weather protection, max helpers, required documents and photos. |
| city_vehicle_categories | fleet | Vehicle-category activation per city (legal gates Q-17/Q-18). |
| vehicle_category_cargo_rules | fleet | Fit matrix (rule F1): cargo categories each vehicle category may carry. |
| drivers | drivers | Driver profile, verification status, online flag, current trip, aggregates. |
| driver_documents | drivers | ID, licence and other documents with review status and expiry. |
| driver_status_history | drivers | Every driver status change with actor and reason. |
| driver_performance_daily | drivers | Daily KPIs per driver for performance management. |
| vehicles | fleet | Registered vehicles, plate, capacity, **measured cargo space (mandatory)**, weather cover, approval status. |
| vehicle_documents | fleet | Libre, insurance, inspection, owner authorisation. |
| vehicle_photos | fleet | Required angle photos. |
| price_rule_sets / price_rules | pricing | Versioned fare parameters per city and vehicle category (incl. weight, size, handling, helper, floor and waiting rates); rule sets flagged `is_placeholder` (D-16). |
| price_service_adjustments | pricing | Per rule set and service type: price adjustment and free waiting minutes (versioned). |
| price_fee_items | pricing | Approved-fee catalogue per rule set (FR-ADM-PRC-07). |
| commission_rules | pricing | Versioned commission and service fee. |
| cancellation_fee_rules | pricing | Cancellation fee parameters per scenario. |
| quotes | pricing | Immutable quote with inputs, rule versions and breakdown. |
| promotions / promotion_redemptions | promotions | Promo definitions and per-trip reservation/redemption. |
| trips | bookings | The booking/trip aggregate root: status, parties, money snapshot, timeline. |
| trip_stops | bookings | Pickup/drop-off/return points (supports future multi-stop). |
| trip_cargo | bookings | Booking-level goods declaration (1:1 with trip): description, totals, declared value, prohibited-goods declaration. |
| trip_items | bookings | Item lines (1–20 per trip): cargo category, quantity, weight per piece (g), size preset or dimensions, handling flags. |
| trip_cargo_photos | bookings | Photos at booking, pickup, delivery, incident stages. |
| trip_status_history | bookings | Append-only state transitions incl. offline client time and idempotency key. |
| trip_proofs | bookings | Proof of pickup/delivery (method, location, override). |
| trip_offers | dispatch | Offers sent to drivers with score, timer and outcome. |
| driver_assignments | dispatch | Assignment history incl. reassignments. |
| driver_locations | tracking | Last known position (durable copy). |
| trip_location_points | tracking | GPS track per trip, partitioned monthly. |
| payments / payment_attempts | payments | Payment intents and every provider call (redacted). |
| provider_webhook_events | payments | Raw webhooks, deduplicated by provider event id. |
| refunds | payments | Refund requests with maker-checker. |
| ledger_accounts / ledger_transactions / ledger_entries | ledger | Double-entry bookkeeping. |
| payout_methods / payout_batches / payouts | ledger | Driver payout destinations and payout execution. |
| ratings | ratings | Two-way ratings per trip. |
| support_tickets / ticket_messages / incidents | support | Support desk, complaints, disputes, incidents. |
| notification_templates / notifications | notifications | Templated multi-channel notifications and inbox. |
| analytics_events / report_daily_metrics | reporting | Raw events and pre-aggregated KPIs. |
| audit_logs | audit | Hash-chained, append-only audit trail. |
| outbox_events / idempotency_keys | core | Transactional outbox; API idempotency store. |

## 4. Keys and relationships (critical ones)
| Relationship | Rule |
|---|---|
| users 1–0..1 customers; users 1–0..1 drivers | Profile PK = users.id (shared primary key). |
| trips → quotes (1:1) | `trips.quote_id UNIQUE`; a quote can create at most one trip. |
| drivers.current_trip_id | `UNIQUE` partial index → a trip has at most one driver pointing to it; combined with conditional update guarantees one active trip per driver. |
| trips one active per customer | Partial unique index `ux_trips_one_active_per_customer` (MVP rule). |
| trips → service_types | Every trip has one service type; quotes store the item snapshot used for fit and pricing. |
| price_rule_sets → price_service_adjustments / price_fee_items | Versioned together with the rule set, so a fare is always reproducible from the quote's rule-set version. |
| vehicles cargo space ≤ category limits | Checked by the `fleet` service at registration and at approval. |
| trip_offers one pending per driver | Partial unique index prevents concurrent offers to the same driver. |
| driver_assignments one active per trip | Partial unique index on `trip_id WHERE ended_at IS NULL`. |
| payments one success per trip | Partial unique index prevents double charge. |
| refunds / payout_batches maker-checker | `CHECK (approved_by <> requested_by/created_by)`. |
| ledger | `SUM(amount_santim)=0` per transaction (service + constraint trigger). |

## 5. Key integrity rules
1. Trip status changes only through the `bookings` service state machine (DOC-15 §3); a DB trigger rejects `UPDATE trips SET status` without an accompanying `trip_status_history` row in the same transaction (implemented as deferred constraint trigger).
2. Assignment uses: `UPDATE trips SET status='DRIVER_ASSIGNED', driver_id=:d, version=version+1 WHERE id=:t AND status='SEARCHING' AND version=:v` and `UPDATE drivers SET current_trip_id=:t WHERE user_id=:d AND current_trip_id IS NULL` in one transaction; zero rows affected → offer rejected as "no longer available".
3. Driver eligibility (FR-DRV-05) is evaluated in SQL + Redis at offer time and again at acceptance.
4. Approved documents whose `expires_on < today` are set to `EXPIRED` by the daily job; mandatory document expiry blocks going online.
5. The **delivery code** is stored twice: an HMAC for verification and an envelope-encrypted copy for display to the customer during the trip (DOC-18 §6). The plain code is never logged.
6. A rule set with `is_placeholder = true` can never become `ACTIVE` in production (enforced in the `pricing` service and tested, DOC-16 §17).

## 6. Indexing strategy
| Access pattern | Index |
|---|---|
| Customer history | `ix_trips_customer (customer_id, requested_at DESC)` |
| Driver history | `ix_trips_driver` |
| Active trips board | Partial `ix_trips_status` excluding terminal statuses |
| Unpaid trips check | Partial `ix_trips_payment_pending` |
| Service-area lookup | GiST on `service_areas.boundary` (`ST_Covers`) |
| Pickup geo search (admin) | GiST on `trip_stops.location` |
| Document expiry job | Partial on `expires_on WHERE status='APPROVED'` |
| Admin search by name/phone | `pg_trgm` GIN on `users.full_name`, B-tree on `phone_e164` (add in migration 0002) |
| Ledger statements | `ix_ledger_entries_account (account_id, created_at DESC)` |
| Outbox polling | Partial `ix_outbox_unprocessed` |
| Order-reference search (admin) | Partial `ix_trips_order_reference` |
| Items per trip | `ix_trip_items_trip` |
| Audit lookup | `(entity_type, entity_id, occurred_at)` and `(actor_id, occurred_at)` |
Rules: every FK used in joins gets an index; review `pg_stat_statements` weekly during pilot; no index added without a query plan justification.

## 7. Data validation rules
Field-level rules are listed in DOC-05 §6 and enforced in three layers: (1) client form validation, (2) Pydantic schemas (authoritative), (3) DB `CHECK`/`NOT NULL`/`UNIQUE`/FK constraints (safety net).

## 8. Partitioning and retention
- `trip_location_points` and `analytics_events`: monthly range partitions; job creates next 3 months ahead; partitions older than retention (DOC-04 §5.3) are detached and archived/dropped.
- `otp_challenges`, `idempotency_keys`, `outbox_events` (processed): purged by job after 30 days.

## 9. Access control in the database
| DB role | Privileges |
|---|---|
| `telalaki_migrator` | DDL (used only by migration job) |
| `telalaki_app` | DML on all tables except UPDATE/DELETE on `audit_logs`, `ledger_entries`, `ledger_transactions` |
| `telalaki_readonly` | SELECT on replica for reporting/BI, excluding restricted columns via views |
| `telalaki_backup` | Replication/backup |
No human has standing write access to production; break-glass access via approved, time-boxed credentials (DOC-18 §12).

Implementation rules (v1.2.2, verified by integration tests in `apps/backend/tests/integration/test_db_permissions.py`):
- Roles are created once per environment by `infra/db/bootstrap-roles.sql` with `NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS NOINHERIT`. `PUBLIC` has no rights on the database or the `public` schema; only `telalaki_migrator` may create objects. Extensions are created by the bootstrap (superuser), not by migrations.
- Migrations refuse to run unless connected as `telalaki_migrator`, and never as a superuser.
- `telalaki_app` gets `SELECT, INSERT, UPDATE, DELETE` on new tables by default, and never `TRUNCATE`, `REFERENCES` or `TRIGGER`. Exceptions are applied in the migration that creates the table, from the single policy in `telalaki.core.db_grants`: `audit_logs`, `ledger_entries`, `ledger_transactions` → `SELECT, INSERT`; `alembic_version` → `SELECT` only.
- An integration test compares the app role's real privileges on every table with that policy, so a migration that forgets an exception fails CI.

## 10. Migration strategy
1. Alembic, one linear history; migration files reviewed like code.
2. **Expand → migrate → contract** for every breaking change (add nullable column → backfill in batches → switch code → enforce constraint → drop old in a later release).
3. Migrations run as a Kubernetes Job **before** the new application version rolls out; must be backward compatible with the currently running version.
4. Long operations: `CREATE INDEX CONCURRENTLY`; batched backfills (≤ 10k rows/tx) via worker tasks.
5. Every migration has a tested downgrade or a documented forward-fix plan.
6. CI runs `alembic upgrade head` on an empty DB and on a copy of the staging snapshot; schema drift check (`alembic check`).

Implementation record (changes to the reference schema are listed here):
- **Migration `0003` (Milestone 2.1)** creates the reference, identity, admin/RBAC, audit and outbox tables: `languages`, `countries`, `cities`, `files`, `users`, `otp_challenges`, `devices`, `sessions`, `customers`, `drivers`, `admin_users`, `admin_sessions`, `roles`, `permissions`, `role_permissions`, `admin_user_roles`, `audit_logs`, `outbox_events`, plus the two additions below. Columns, types, defaults, checks and indexes follow `schema.sql`; CHECK constraints are named `ck_<table>_<column>`. `drivers.active_vehicle_id` and `drivers.current_trip_id` get their foreign keys in the migrations that create `vehicles` and `trips`, as in `schema.sql`.
- **Addition:** `admin_auth_tokens` (`id`, `admin_user_id` → admin_users, `purpose` INVITE/PASSWORD_RESET, `token_hash` unique, `expires_at` > `created_at`, `consumed_at`, `created_by` → admin_users, `created_at`; partial index on open tokens).
- **Addition:** `admin_recovery_codes` (`id`, `admin_user_id` → admin_users, `code_hash`, `used_at`, `created_at`; unique (`admin_user_id`, `code_hash`)).
- **Seed (§12) in `0003`:** languages en/am, country ET and the city Addis Ababa (fixed id `01a24767-e9ef-72dd-8284-95d23f8c37f2`, centre 9.0300 N, 38.7400 E, approximate). The remaining §12 seeds come with the catalog and pricing migrations.
- **Migration `0004` (Milestone 2.2), addition:** `user_consents` (`id`, `user_id` → users, `app` CUSTOMER/DRIVER, `document` TERMS/PRIVACY, `version` 1–32 chars, `accepted_at`, `ip_address`; unique (`user_id`, `app`, `document`, `version`)). `otp_challenges.purpose` gains `ACCOUNT_DELETION`: deletion requests are confirmed with an SMS code (TC-CUS-041).
- **Migration `0005` (Milestone 2.3), seed:** the seven system roles and 35 permissions of DOC-18 §4 with their grants (`roles.is_system`). The seed is a frozen copy in the migration; a test checks it equals the code catalogue.
- **Migration `0006` (Milestone 2.4):** `system_settings` as in the reference schema, seeded only with the keys the public app configuration reads (API-014): `app.min_supported_version.customer/driver` (1.0.0), `support.phone` (empty until decided) and two new keys, `legal.terms_version` and `legal.privacy_version` (`draft-2026-12`). Profile creation accepts consent only to the current versions; versions starting with `draft` are refused in production, like placeholder prices (ADR-017).
- **Migration `0007` (Milestone 3.1):** `service_areas`, `cargo_categories`, `service_types`, `city_service_types`, `vehicle_categories`, `city_vehicle_categories` and `vehicle_category_cargo_rules` as in the reference schema, seeded per §12 (all values **[PLACEHOLDER — NOT FOR PRODUCTION]**):
  - vehicle categories with the documents and photos of DOC-15 §2; required licence classes stay empty until Q-02;
  - the default fit matrix of DOC-15 §6.1, stored as one row per vehicle category × cargo category (prohibited categories never allowed);
  - eight service types, all active in Addis Ababa, with default cargo categories and size presets (CR-001 §4 and §6). The preset dimensions live in the catalog code, not in a table;
  - draft Amharic names for cargo categories and service types, written by the engineering team for translator review (ACT-04).
  - **Environment-dependent seed:** MOTORCYCLE, SEDAN and SUV_WAGON are active in Addis Ababa only when the migration runs outside production (legal gates Q-17/Q-18). An approximate Addis Ababa service area is seeded only outside production; production gets its boundary from the admin portal (AS-18), so until then the service-area check answers "outside" everywhere.
  - Not yet seeded: `fit.volume_fill_factor` and the free waiting minutes, which come with pricing (M4).
- **Migration `0008` (Milestone 3.3):** `driver_documents`, `driver_status_history`, `vehicles`, `vehicle_documents` and `vehicle_photos` as in the reference schema, and the foreign key `drivers.active_vehicle_id` → `vehicles`. Additions: indexes `ix_vehicles_driver` and `ix_vehicle_documents_vehicle`. Usage rules: identity document numbers (national ID, passport) are not stored in `driver_documents.document_number`; the officer reads them from the images. A file is attached to one record only (`files.status = ATTACHED`); a replaced photo is detached and removed by the 24-hour purge.
- **Audit hash chain:** `row_hash = SHA-256(prev_hash ‖ canonical JSON of the entry)`, with sorted keys and UTC timestamps with microseconds. Appends are serialized with a transaction-scoped advisory lock. `prev_hash` is NULL for the first entry.

## 11. Backup and recovery
Summary (full plan DOC-26): pgBackRest full daily + continuous WAL archiving to secondary site; RPO ≤ 5 min; point-in-time recovery; monthly restore test; encrypted backups (AES-256) with keys separate from data.

## 12. Seed data (migration `0001_seed`)
- languages: en, am · country ET (ETB, +251, `^\+251[79]\d{8}$`, Africa/Addis_Ababa) · city Addis Ababa.
- vehicle_categories [PLACEHOLDER — NOT FOR PRODUCTION]. Capacities are replaced by field measurements (Q-20, ACT-07). Amharic names are drafts for translators (ACT-04).

| Code | Name (en / am draft) | Class | Cargo space | Max kg | Max m³ | Max item L×W×H cm | Load height cm | Max pieces | Max single item kg | Weather-protected | Max helpers |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MOTORCYCLE | Motorcycle courier / ሞተር ሳይክል | TWO_WHEELER | CARRIER_BOX | 15 | 0.08 | 50×40×40 | — | 3 | 10 | Yes | 0 |
| SEDAN | Car (sedan/hatchback) / *(translator)* | PASSENGER_CAR | TRUNK_AND_SEAT | 150 | 0.45 | 100×80×45 | — | 10 | 40 | Yes | 0 |
| SUV_WAGON | SUV / station wagon / *(translator)* | SUV_WAGON | ENCLOSED_CABIN | 250 | 1.2 | 160×100×80 | — | 20 | 70 | Yes | 2 |
| CARGO_THREE_WHEELER | Cargo three-wheeler / የጭነት ባጃጅ | THREE_WHEELER | OPEN_OR_CLOSED | 500 | 2.0 | 180×130×120 | 120 | 40 | 150 | No (per vehicle) | 2 |
| PICKUP | Pickup / ፒክአፕ | PICKUP | OPEN_BED | 1,000 | 3.5 | 190×150×150 | 180 | 60 | 300 | No (per vehicle) | 4 |
| TRUCK_SMALL | Small truck (≈3.5 t) / አነስተኛ የጭነት መኪና | TRUCK_SMALL | OPEN_OR_CLOSED | 3,500 | 12 | 400×200×200 | — | — | — | No (per vehicle) | 4 |
| TRUCK_MEDIUM | Medium truck (≈7 t) / መካከለኛ የጭነት መኪና | TRUCK_MEDIUM | OPEN_OR_CLOSED | 7,000 | 25 | 550×230×230 | — | — | — | No (per vehicle) | 6 |

- city_vehicle_categories (Addis Ababa): CARGO_THREE_WHEELER and PICKUP active. MOTORCYCLE (Q-18), SEDAN and SUV_WAGON (Q-17) are active in non-production environments and **inactive in production** until the legal gate closes. TRUCK_SMALL and TRUCK_MEDIUM are inactive. TRUCK_LARGE is a reserved class only (no category seeded). Required documents and photos per class: DOC-15 §2.
- cargo_categories [PLACEHOLDER — NOT FOR PRODUCTION] surcharges: DOCUMENTS, SMALL_PARCEL, GROCERIES, RETAIL_GOODS, SMALL_ELECTRONICS, BUSINESS_STOCK, GENERAL (0 %); HOUSEHOLD_ITEMS (0 %, requires dimensions); FURNITURE and LARGE_APPLIANCE (5 %, requires dimensions and photo, suggests helpers); CONSTRUCTION_MATERIALS (10 %). Prohibited (educational, not bookable): HAZARDOUS, WEAPONS, LIVE_ANIMALS, ILLEGAL_GOODS (final list: REG-01 Q-10 resolution).
- vehicle_category_cargo_rules: the default fit matrix in DOC-15 §6.1.
- service_types (all active in Addis Ababa): EXPRESS and SHOPPING (no loading step, no helpers), SHOP_TO_CUSTOMER, FURNITURE, APPLIANCE and HOUSEHOLD_ITEMS (helpers offered), BUSINESS, GENERAL. Free waiting minutes per service type are in `price_service_adjustments` (CR-001 §4 values) [PLACEHOLDER — NOT FOR PRODUCTION].
- Size presets [PLACEHOLDER — NOT FOR PRODUCTION]: ENVELOPE 35×25×2 cm ≤ 0.5 kg · SMALL_BOX 30×30×30 cm ≤ 5 kg · MEDIUM_BOX 50×40×40 cm ≤ 15 kg · LARGE_BOX 80×60×60 cm ≤ 30 kg.
- price_rule_sets v1 for Addis Ababa: `is_placeholder = true`, values from DOC-16 §15.
- roles & permissions per DOC-18 §4; system_settings defaults per DOC-13 §11.
