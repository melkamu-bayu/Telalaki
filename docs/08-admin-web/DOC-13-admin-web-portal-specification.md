# DOC-13 — Admin Web Portal Specification

| Field | Value |
|---|---|
| Document ID | DOC-13 |
| Version | 1.2.6 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Frontend Web Architect / UI/UX Designer |
| App | **Telalaki Admin** · `https://admin.telalaki.et` · Next.js + TypeScript |
| Related | DOC-05 (FR-ADM), API inventory §5, DOC-18 §4 (RBAC), `diagrams/admin-operational-workflow.md` |

## Table of contents
1. Layout and navigation · 2. Screen inventory · 3. Common patterns · 4. Dashboard · 5. Customers · 6. Drivers & verification · 7. Vehicles · 8. Trips & live operations · 9. Pricing · 10. Finance · 11. Configuration & system settings · 12. Reports · 13. Support · 14. Audit · 15. Acceptance criteria

## 1. Layout and navigation
- Desktop-first (≥ 1280 px), responsive down to tablet (768 px) with collapsible sidebar; mobile phones show read-only dashboard and trip lookup.
- Left sidebar (items hidden if no permission): Dashboard · Live map · Trips · Customers · Drivers · Vehicles · Support · Finance · Pricing · Promotions · Reports · Configuration · Audit log.
- Top bar: global search (trip reference, phone, plate, ticket ref), city filter (for city-scoped roles), alerts bell, admin menu (profile, MFA, logout).
- Language: English at MVP (A-10), all strings in next-intl message files.

## 2. Screen inventory
| ID | Screen | Permission | FR |
|---|---|---|---|
| AS-01 | Login (email/password) | — | FR-AUTH-06 |
| AS-02 | MFA verify / enrol | — | FR-AUTH-06 |
| AS-03 | Forgot / reset password | — | FR-AUTH-07 |
| AS-04 | Dashboard | dashboard.view | FR-ADM-DSH-01 |
| AS-05 | Live operations map | trips.monitor | FR-ADM-DSH-02, FR-SYS-03/07 |
| AS-06 | Customers list | customers.view | FR-ADM-CUS-01 |
| AS-07 | Customer detail | customers.view | FR-ADM-CUS-01/02 |
| AS-08 | Drivers list (tabs: Applications, Active, Suspended, All) | drivers.view | FR-ADM-DRV-01 |
| AS-09 | Driver application review | drivers.verify | FR-ADM-DRV-01/02 |
| AS-10 | Driver detail (profile, docs, vehicle, trips, ratings, performance, wallet, history) | drivers.view | FR-ADM-DRV-03/04 |
| AS-11 | Vehicles list | vehicles.view | FR-ADM-VEH-01 |
| AS-12 | Vehicle detail & review | vehicles.verify | FR-ADM-VEH-01 |
| AS-13 | Trips list | trips.view | FR-ADM-TRP-01, FR-CUS-33 |
| AS-14 | Trip detail (timeline, map replay, offers, proofs, payments, tickets, audit) | trips.view | FR-ADM-TRP-01…04, FR-SYS-01/04 |
| AS-15 | Price rule sets (list, draft editor incl. service-type adjustments, publish; placeholder status and banner) | pricing.view/edit/approve | FR-ADM-PRC-01, FR-SYS-17 |
| AS-16 | Commission & cancellation rules | pricing.* | FR-ADM-PRC-02/03 |
| AS-17 | Price simulator | pricing.view | FR-ADM-PRC-06, FR-SYS-02, FR-SYS-16 |
| AS-18 | Service areas (map polygon editor) | config.service_areas | FR-ADM-PRC-05 |
| AS-19 | Promotions | promotions.manage | FR-ADM-PRC-04 |
| AS-20 | Payments & transactions | finance.view | FR-ADM-FIN-01 |
| AS-21 | Refunds (requests, approvals) | finance.refund/approve | FR-ADM-FIN-02 |
| AS-22 | Cash reconciliation & wallets | finance.view | FR-ADM-FIN-03/05 |
| AS-23 | Adjustments (maker-checker) | finance.adjust/approve | FR-ADM-FIN-03 |
| AS-24 | Payout batches | finance.payouts/approve | FR-ADM-FIN-04 |
| AS-25 | Reports hub & report view | reports.view | FR-ADM-RPT-01, FR-ADM-FIN-05, FR-SYS-13 |
| AS-26 | Support tickets queue | support.view | FR-ADM-SUP-01 |
| AS-27 | Ticket detail (incl. hide abusive rating) | support.manage | FR-ADM-SUP-01, FR-SYS-11 |
| AS-28 | Incident detail | support.incidents | FR-ADM-SUP-02 |
| AS-29 | Admin users & roles | admins.manage | FR-ADM-CFG-01 |
| AS-30 | Vehicle & cargo categories | config.catalog | FR-ADM-CFG-02/03 |
| AS-31 | Notification templates | config.templates | FR-ADM-CFG-04, FR-SYS-06/12 |
| AS-32 | System settings | config.settings | FR-ADM-CFG-05, FR-SYS-08/14 |
| AS-33 | Integrations status | config.settings | FR-ADM-CFG-06 |
| AS-34 | Audit log | audit.view | FR-ADM-AUD-01, FR-SYS-09 |
| AS-35 | Service types (defaults, per-city activation) | config.catalog | FR-ADM-CFG-07 |
| AS-36 | Fit matrix (vehicle × cargo categories, fill factor) | config.catalog | FR-ADM-CFG-08, FR-SYS-16 |
| AS-37 | Approved-fee catalogue (per draft rule set) | pricing.view/edit | FR-ADM-PRC-07 |

## 3. Common patterns
- **Data tables:** server-side pagination/sort/filter, column chooser, saved filters, CSV export (permission `reports.export`), row click → detail. PII masked in lists (phone `+251 91•• ••4567`); full value on detail with audit of view for restricted data (ID images, payout accounts).
- **Destructive/sensitive actions:** confirmation dialog with mandatory reason (min 10 chars) → audit; maker-checker actions show "Pending approval" state and are approvable only by a different admin with checker permission.
- **Forms:** react-hook-form + zod schema mirroring API validation; inline errors; unsaved-changes guard; optimistic concurrency (ETag) → conflict dialog.
- **States:** skeleton loading, empty state with guidance, error panel with request ID, success toasts.
- **Session:** idle warning at 25 min, logout at 30 min (FR-AUTH-06).

## 4. Dashboard (AS-04)
KPI cards (period selector): registered customers, registered drivers (active / pending / suspended), online drivers now, active trips (by status), completed today, cancelled today (by party), match rate, median time-to-match, GMV, net revenue, digital share, average rating, open tickets by priority. Charts: trips per day (stacked by outcome), revenue per day, time-to-match trend, top unmet-demand areas (heat list). Alert panel: stuck trips, SOS, GPS lost, payment failures, payout failures, documents expiring this week.

## 5. Customers (AS-06/07)
Filters: status, registration date, city, has unpaid balance, search (name/phone). Detail tabs: Profile, Trips, Payments & balance, Ratings given/received, Tickets, Audit. Actions: suspend/reactivate (reason), resend tracking SMS, initiate support ticket.

## 6. Drivers & verification (AS-08/09/10)
**Application review (AS-09):** left = checklist of documents/photos with status; centre = document viewer (zoom, rotate, compare front/back, side-by-side with selfie); right = extracted data form (doc number, expiry, licence class) the officer confirms/edits; per item Approve / Reject (reason code + note). Footer actions: Request changes, Reject application, Approve driver (enabled only when all mandatory items approved and vehicle approved). The vehicle panel shows the class-specific required documents and photos and the declared cargo space next to the cargo-space photos for the officer to confirm or correct. Duplicate check panel: same ID number / plate / phone / face (manual) across drivers.
**Driver detail (AS-10):** status timeline, performance KPIs vs thresholds, trips, ratings (with hide abusive), wallet & statement, payout methods (masked), documents with expiry, actions: suspend (temporary/indefinite), reactivate, deactivate, force offline, send message.

## 7. Vehicles (AS-11/12)
List by status/category/expiring documents; detail with photos gallery, documents review, assignment history; approve/reject/suspend/retire.

## 8. Trips & live operations (AS-05/13/14)
- **Live map (AS-05):** online drivers (colour by status: idle/offered/on trip), active trips with route lines, filters by category/status, click → mini card with actions (call, open trip). Alerts list docked right. Updates via admin WS topic `ops:city:{id}`.
- **Trip list (AS-13):** filters status, date range, service type, vehicle category, payment method/status, driver, customer, trip reference, order reference.
- **Trip detail (AS-14):** header (reference, status chip, quick actions per permission: Assign/Reassign, Cancel, POD override, Adjustment, Open ticket); tabs: Timeline (status history with actor, time, location, offline flag), Map (planned route vs GPS track replay with time slider, deviation highlights), Offers (candidates, scores, outcomes), Cargo & photos (booking/pickup/delivery), Proofs, Money (quote breakdown, final fare, ledger postings, payments & attempts, refunds), Tickets & incidents, Audit.
- **Manual assign dialog:** nearby eligible drivers **whose vehicle passes the fit rules** (distance, ETA, rating, status, vehicle cargo space) with search by phone/plate; reason required. Drivers failing F2–F7 are listed separately with the failed rule; assigning one requires an override reason (audited, flagged on the trip). F1 failures cannot be assigned.

## 9. Pricing (AS-15…19)
- **Placeholder status:** every rule set shows `PLACEHOLDER` or `APPROVED`. A persistent red banner "Placeholder prices — not for production" appears on all pricing screens while the active set is a placeholder. In production, publishing a placeholder set is refused (DOC-16 §17). Marking a set approved requires `pricing.approve`, a reason referencing the Owner's approval, and a different checker.
- Rule sets: list versions (Active, Scheduled, Draft, Retired); "Create draft from active"; editor grid (rows = vehicle categories, columns = parameters incl. included weight, per extra kg, oversize threshold and fee, handling fees, helper fee, floor fee, waiting rate) with validation ranges; second grid per service type (price adjustment %, free waiting pickup/drop-off); approved-fee catalogue tab (AS-37); diff view vs active; "Submit for approval" (maker) → "Publish now / schedule at" (checker, different admin).
- Commission/cancellation rules: same maker-checker pattern with effective date.
- Simulator: pick two points on map + service type + item lines + helpers + floors + promo → shows fit result per category (with reason codes) and breakdown with draft vs active rules.
- Service areas: polygon draw/edit on map, list, activate/deactivate; warning when deactivating an area with active trips.
- Promotions: CRUD, usage stats, deactivate.

## 10. Finance (AS-20…24)
- Payments: filters provider/method/status/date; detail with provider attempts (redacted payloads) and "Re-verify with provider".
- Refunds: request form (payment, amount ≤ refundable, reason), approval queue, status.
- Cash reconciliation: per driver — cash trips count, cash collected, commission owed, top-ups, net balance, last settlement date; export; flags for wallets below warning/blocking.
- Adjustments: maker form (account, amount ±, reason, related trip/ticket) → checker queue.
- Payout batches: generate (period), review list (driver, method masked, amount, holds), approve, execute, results with failures and retry.

## 11. Configuration & system settings (AS-29…33)
**System settings keys (initial set; values [BASELINE]; ranges enforced):**
| Key | Default | Range |
|---|---|---|
| `auth.otp_ttl_seconds` | 300 | 120–600 |
| `auth.otp_max_attempts` | 5 | 3–10 |
| `auth.otp_resend_seconds` | 60 | 30–300 |
| `dispatch.offer_timeout_seconds` | 20 | 10–60 |
| `dispatch.radii_km` | [3, 6, 10] | 1–30 each |
| `dispatch.max_offers_per_round` | 5 | 1–20 |
| `dispatch.max_search_seconds` | 300 | 60–900 |
| `dispatch.score_weights` | {distance 0.6, rating 0.15, acceptance 0.15, idle 0.1} | sum = 1 |
| `dispatch.missed_offers_auto_offline` | 3 | 1–10 |
| `trip.pickup_geofence_m` | 300 | 50–1000 |
| `trip.dropoff_geofence_m` | 300 | 50–1000 |
| `trip.no_show_wait_minutes` | 15 | 5–60 |
| `trip.quote_ttl_seconds` | 600 | 120–1800 |
| `trip.incident_report_window_hours` | 72 | 24–168 |
| `trip.delivery_code_max_attempts` | 5 | 3–10 |
| `trip.stuck_alert_minutes` | Default for service types without own values: {DRIVER_ASSIGNED: 45, LOADING: 90, IN_TRANSIT: 180}; overridden per service type (AS-35) | — |
| `fit.volume_fill_factor` | 0.6 [PLACEHOLDER] | 0.3–1.0 |
| `dispatch.allow_category_upgrade` | false | bool |
| `dispatch.radii_km_by_class` | {} (empty = use `dispatch.radii_km`); e.g. {TWO_WHEELER: [2, 4, 7]} [PLACEHOLDER] | 1–30 each |
| `booking.max_item_lines` | 20 [PLACEHOLDER] | 1–50 |
| `features.floor_carry` | true | bool |
| `payments.unpaid_grace_hours` | 24 | 1–168 |
| `wallet.warning_limit_santim` | −150000 | — |
| `wallet.blocking_limit_santim` | −200000 | — |
| `payouts.min_amount_santim` | 50000 | — |
| `payouts.method_cooling_hours` | 24 | 0–168 |
| `refunds.second_approval_threshold_santim` | 200000 | — |
| `tax.vat_rate_bps` | 0 | 0–10000 |
| `tax.vat_base` | PLATFORM_FEE_ONLY | enum |
| `app.min_supported_version.customer/driver` | 1.0.0 | semver |
| `payments.primary_provider` | CHAPA | enum (CHAPA, TELEBIRR) |
| `sms.primary_provider` / `sms.secondary_provider` | AFROMESSAGE / TBD | enum |
| `support.phone`, `support.hours`, `emergency.numbers` | TBD | — |
| `legal.terms_version`, `legal.privacy_version` | draft-2026-12 (until counsel approves the texts) | string; `draft…` refused in production |
| `features.*` (helpers, promos, telebirr_direct, …) | per release | bool |
Each change: reason required, audit entry, cache invalidation broadcast.

Service types (AS-35: defaults, presets, helpers offered, loading step, stuck thresholds, per-city activation), fit matrix (AS-36: grid of vehicle categories × cargo categories with ✓/✗, change reason required), vehicle categories (class attributes, required documents/photos, per-city activation with a warning when activating MOTORCYCLE/SEDAN/SUV_WAGON in production before Q-17/Q-18 are closed), cargo categories, templates (with variable list, live preview per language, test-send to own phone), admin users (invite by email → set password → enrol MFA), roles (permission matrix editor; system roles locked), integrations status (last success/failure, error rate, sandbox/live mode indicator; no secrets).

## 12. Reports (AS-25)
| Report | Key measures | Dimensions |
|---|---|---|
| Business performance | requests, matched, completed, cancelled, GMV, net revenue | day/week/month/year, city, category |
| Customer growth | new, active (≥ 1 trip), retention cohorts | registration month |
| Driver growth | applied, approved, active, churned | month, category |
| Revenue analysis | commission, service fees, promo cost, refunds, net | period, category, payment method |
| Transport performance | time-to-match, pickup ETA accuracy, trip duration, completion rate | period, area |
| Driver performance | acceptance, cancellation, rating, earnings | driver, category |
| Customer satisfaction | avg rating, complaint rate, ticket SLA | period |
| Financial | daily settlement, provider clearing, outstanding balances, payouts | day |
All reports from pre-aggregated `report_daily_metrics` + replica queries; export CSV/XLSX async (link emailed/in-app).

## 13. Support (AS-26…28)
Queue with SLA countdown, priority, type, assignee, status; filters "My tickets", "Unassigned", "Breaching SLA". Ticket view: conversation (user-visible vs internal notes), linked trip summary panel, quick actions (call user, open trip, request refund, apply fee waiver, escalate), canned responses per language, resolution codes. Incident view per DOC-15 §18 with evidence gallery and outcome form.

## 14. Audit (AS-34)
Filter by actor, action, entity, date; row detail shows before/after JSON diff, reason, IP, request ID; hash-chain verification indicator; export (audit.view + reports.export).

## 15. Acceptance criteria
1. Every FR-ADM requirement accessible only with the mapped permission (automated RBAC tests per endpoint and UI route).
2. Maker-checker enforced server-side for pricing publish, refunds > threshold, adjustments, payout batches.
3. WCAG 2.2 AA (axe automated checks with zero serious violations + manual keyboard test).
4. Live map handles 1,500 online drivers with ≤ 2 s update latency in staging load test.
