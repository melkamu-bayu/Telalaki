# DOC-09 — Database Design and ERD

| Field | Value |
|---|---|
| Document ID | DOC-09 |
| Version | 1.1.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Database Architect |
| Artefacts | `schema.sql` (reference DDL, 66 tables, syntax-validated on PostgreSQL 16), `../diagrams/database-erd.md` |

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
| cargo_categories | catalog | Cargo types with surcharge (basis points) and flags; bilingual names. |
| system_settings | catalog | Typed key/value business configuration with validation ranges (DOC-13 §11 lists keys). |
| files | media | Metadata of every uploaded object; scan and lifecycle status. |
| users | identity | One row per phone number (person). Customer and driver profiles hang off it. |
| otp_challenges | identity | OTP issuance with hashed code, attempts, expiry. |
| devices | identity | App installations per user incl. FCM push token. |
| sessions | identity | Refresh-token sessions with rotation family for reuse detection. |
| admin_users | admin | Staff accounts with Argon2id password and encrypted TOTP secret. |
| admin_sessions | admin | Server-side admin sessions (BFF), idle/absolute timeouts. |
| roles, permissions, role_permissions, admin_user_roles | admin | RBAC; role grants may be city-scoped. |
| customers | customers | Customer profile, status, aggregates. |
| saved_places | customers | Customer saved locations with landmark notes. |
| vehicle_categories | fleet | Vehicle classes and capacity limits used for matching and UI. |
| drivers | drivers | Driver profile, verification status, online flag, current trip, aggregates. |
| driver_documents | drivers | ID, licence and other documents with review status and expiry. |
| driver_status_history | drivers | Every driver status change with actor and reason. |
| driver_performance_daily | drivers | Daily KPIs per driver for performance management. |
| vehicles | fleet | Registered vehicles, plate, capacity, approval status. |
| vehicle_documents | fleet | Libre, insurance, inspection, owner authorisation. |
| vehicle_photos | fleet | Required angle photos. |
| price_rule_sets / price_rules | pricing | Versioned fare parameters per city and vehicle category. |
| commission_rules | pricing | Versioned commission and service fee. |
| cancellation_fee_rules | pricing | Cancellation fee parameters per scenario. |
| quotes | pricing | Immutable quote with inputs, rule versions and breakdown. |
| promotions / promotion_redemptions | promotions | Promo definitions and per-trip reservation/redemption. |
| trips | bookings | The booking/trip aggregate root: status, parties, money snapshot, timeline. |
| trip_stops | bookings | Pickup/drop-off/return points (supports future multi-stop). |
| trip_cargo | bookings | Cargo declaration (1:1 with trip). |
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

## 10. Migration strategy
1. Alembic, one linear history; migration files reviewed like code.
2. **Expand → migrate → contract** for every breaking change (add nullable column → backfill in batches → switch code → enforce constraint → drop old in a later release).
3. Migrations run as a Kubernetes Job **before** the new application version rolls out; must be backward compatible with the currently running version.
4. Long operations: `CREATE INDEX CONCURRENTLY`; batched backfills (≤ 10k rows/tx) via worker tasks.
5. Every migration has a tested downgrade or a documented forward-fix plan.
6. CI runs `alembic upgrade head` on an empty DB and on a copy of the staging snapshot; schema drift check (`alembic check`).

## 11. Backup and recovery
Summary (full plan DOC-26): pgBackRest full daily + continuous WAL archiving to secondary site; RPO ≤ 5 min; point-in-time recovery; monthly restore test; encrypted backups (AES-256) with keys separate from data.

## 12. Seed data (migration `0001_seed`)
- languages: en, am · country ET (ETB, +251, `^\+251[79]\d{8}$`, Africa/Addis_Ababa) · city Addis Ababa.
- vehicle_categories **[BASELINE — validate with market survey]**:

| Code | Name (en / am) | Max kg | Max m³ |
|---|---|---|---|
| THREE_WHEELER | Cargo three-wheeler / የጭነት ባጃጅ | 500 | 2.0 |
| PICKUP | Pickup / ፒክአፕ | 1,000 | 3.5 |
| LIGHT_TRUCK | Light truck (≈3.5 t) / አነስተኛ የጭነት መኪና | 3,500 | 12 |
| MEDIUM_TRUCK | Medium truck (≈7 t) / መካከለኛ የጭነት መኪና | 7,000 | 25 |
| HEAVY_TRUCK | Heavy truck (≈15 t) / ከባድ የጭነት መኪና | 15,000 | 40 |

- cargo_categories [BASELINE]: GENERAL, HOUSEHOLD_MOVING, FURNITURE, CONSTRUCTION_MATERIALS, ELECTRONICS_APPLIANCES, FOOD_NON_PERISHABLE, AGRICULTURAL_PRODUCE, FRAGILE; prohibited (educational, not bookable): HAZARDOUS, WEAPONS, LIVE_ANIMALS, ILLEGAL_GOODS (final list: REG-01 Q-10 resolution).
- roles & permissions per DOC-18 §4; system_settings defaults per DOC-13 §11.
