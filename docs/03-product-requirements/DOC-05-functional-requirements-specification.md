# DOC-05 — Functional Requirements Specification (FRS)

| Field | Value |
|---|---|
| Document ID | DOC-05 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Business Analyst |
| Related | DOC-02 (BR), DOC-10 (API), DOC-11/12/13 (screens), DOC-15 (workflows), DOC-16 (pricing rules), RTM |

> **v1.2.0 (CR-001):** Telalaki is a multi-vehicle goods delivery and transportation marketplace (D-13). New and changed requirements: FR-CUS-05…08, 10, 22, 30, 31…33; FR-DRV-03, 07, 10; FR-ADM-PRC-01, 06, 07; FR-ADM-CFG-02, 03, 07, 08; FR-ADM-TRP-01; FR-SYS-01, 02, 11, 16, 17; §6.

This document is the **canonical list of functional requirements**. Screen documents (DOC-11/12/13) describe *how* each requirement is presented; DOC-10 describes the API that implements it. Priority: M (MVP), S (MVP if capacity), C (later).

## Table of contents
1. Authentication & accounts (FR-AUTH) · 2. Customer (FR-CUS) · 3. Driver (FR-DRV) · 4. Admin (FR-ADM) · 5. System/back-end (FR-SYS) · 6. Common validation rules

## 1. Authentication and accounts (FR-AUTH)
| ID | Requirement | Priority | BR |
|---|---|---|---|
| FR-AUTH-01 | Customers and drivers sign up and log in with an Ethiopian mobile number and a 6-digit SMS OTP. No password for mobile users. | M | BR-01, BR-14 |
| FR-AUTH-02 | OTP valid 5 min; max 5 verification attempts per OTP; max 3 OTP sends per number per 15 min and 10 per 24 h; resend allowed after 60 s. [BASELINE limits] | M | BR-14 |
| FR-AUTH-03 | On successful OTP verification the system issues an access token (JWT, 15 min) and a rotating refresh token (30 days, single use). | M | BR-14 |
| FR-AUTH-04 | One phone number may hold **one customer profile and one driver profile** (separate apps, same `users` record, separate roles). | M | BR-01 |
| FR-AUTH-05 | Users can view and revoke active sessions (devices) and log out. | S | BR-14 |
| FR-AUTH-06 | Admin users log in with email + password (Argon2id) **and mandatory TOTP MFA**; session idle timeout 30 min; absolute 12 h. | M | BR-14 |
| FR-AUTH-07 | Admin password reset by emailed one-time link (valid 30 min); MFA reset only by Super Admin with audit entry. | M | BR-14 |
| FR-AUTH-08 | Changing a user's phone number requires OTP to both old and new number, or support verification if old number lost. | S | BR-14 |
| FR-AUTH-09 | Users can request account deletion; personal data is anonymised after the legal retention period (Q-11), while financial records are retained. | M | BR-14 |
| FR-AUTH-10 | Suspended accounts cannot log in to create bookings/receive offers; they see a suspension message with support contact. | M | BR-10 |

## 2. Customer functions (FR-CUS)
| ID | Requirement | Priority | BR |
|---|---|---|---|
| FR-CUS-01 | Customer completes profile: full name (required), email (optional), preferred language (en/am), profile photo (optional). | M | BR-01 |
| FR-CUS-02 | Customer manages saved places (label, coordinates, address text, landmark note, contact name/phone); max 20. | M | BR-01 |
| FR-CUS-03 | Customer selects pickup and drop-off by place search (autocomplete), map pin, current location, or saved place. A **landmark note** (≤ 200 chars) is optional for each point. | M | BR-01 |
| FR-CUS-04 | System rejects pickup or drop-off outside active service areas with a clear message. | M | BR-01 |
| FR-CUS-05 | Customer describes the goods as **1–20 item lines** [PLACEHOLDER limit]. Each line has: cargo category (required), short description (required, 2–120 chars), quantity (required, ≥ 1), approximate weight per piece (required), dimensions L×W×H cm (required when the cargo category is flagged `requires_dimensions`; otherwise via a **size preset** — Envelope, Small, Medium, Large box — or optional) and handling flags (fragile, keep upright, keep dry, two-person lift). The booking also has an overall description (optional, ≤ 500 chars) and the declaration that goods are not prohibited (required checkbox). | M | BR-01, BR-24 |
| FR-CUS-06 | Customer can attach 0–5 cargo photos (JPEG/PNG/HEIC, ≤ 10 MB each before client-side compression to ≤ 1600 px); **at least 1 photo is required** when any item's cargo category is flagged `requires_photo` (seeded for furniture and large appliances). | M | BR-07 |
| FR-CUS-07 | System lists the active vehicle categories with capacity guide and image. The goods-to-vehicle **fit rules (FR-SYS-16)** decide suitability. Unsuitable categories are shown disabled with a plain-language reason (e.g. "Too large for a motorcycle"). The **recommended** category is the cheapest suitable one (ties: smallest class) and is pre-selected; the customer may choose any suitable category. | M | BR-02 |
| FR-CUS-08 | For service types that offer helpers (FURNITURE, APPLIANCE, HOUSEHOLD_ITEMS by default; configurable), the customer may request 0…`max_helpers` of the selected vehicle category [PLACEHOLDER max]. The app suggests helpers when an item is flagged "two-person lift". The customer may also enter floors without a lift at pickup and drop-off (floor-carry fee, when the feature is enabled). | M | BR-20 |
| FR-CUS-09 | Customer enters receiver name and phone (defaults to customer). | M | BR-21 |
| FR-CUS-10 | System returns a **quote** per active vehicle category: suitability with reason code, fare breakdown (all lines of DOC-16 §3 incl. weight, size, handling, helpers and approved fees), route distance, ETA, quote expiry 10 min. A customer never pays a fee that was not shown before confirming. | M | BR-03, BR-26 |
| FR-CUS-11 | Customer selects payment method: Cash or Digital (Chapa checkout; telebirr direct when enabled). | M | BR-05 |
| FR-CUS-12 | Customer can apply one promo code per booking; system validates and shows discount before confirmation. | S | BR-19 |
| FR-CUS-13 | Customer confirms booking; system creates booking in status `SEARCHING` using the valid quote. Expired quote must be refreshed. | M | BR-01 |
| FR-CUS-14 | A customer with an unpaid `DELIVERED` trip, or with an active booking, cannot create a new booking (MVP: one active booking per customer). | M | BR-05 |
| FR-CUS-15 | Customer sees matching progress and can cancel free of charge while `SEARCHING`. | M | BR-16 |
| FR-CUS-16 | When matched, customer sees driver name, photo, rating, vehicle category, make/model, colour, plate number, and ETA to pickup. | M | BR-02 |
| FR-CUS-17 | Customer can call the driver from the app (native dialer at MVP; masked calling later, Q-15). | M | BR-04 |
| FR-CUS-18 | Customer sees live driver location, route polyline and status timeline for the active trip. | M | BR-04 |
| FR-CUS-19 | Customer can cancel after assignment; cancellation fee rules in DOC-16 §7 apply and are shown before confirming. | M | BR-16 |
| FR-CUS-20 | Customer views pickup photos and proof of delivery (photo, delivery-code verification, optional signature, time, location). | M | BR-07 |
| FR-CUS-21 | After `DELIVERED`, customer pays digitally (if chosen) via payment flow; for cash, driver confirms receipt. | M | BR-05 |
| FR-CUS-22 | Customer can switch Digital → Cash until the trip is `DELIVERED` (driver notified and must acknowledge), and Cash → Digital at any time before the driver confirms cash receipt (DOC-16 §8). | S | BR-05 |
| FR-CUS-23 | Customer rates driver 1–5 stars with optional tags and comment (≤ 500 chars) within 7 days after completion; one rating per trip. | M | BR-08 |
| FR-CUS-24 | Customer views booking history (filter: active, completed, cancelled) and trip details. | M | BR-01 |
| FR-CUS-25 | Customer views and downloads a receipt (PDF) for each completed trip. | M | BR-05 |
| FR-CUS-26 | Customer creates support tickets (general or linked to a trip), attaches photos, and sees status and replies. | M | BR-11 |
| FR-CUS-27 | Customer can report an incident (damage/loss/safety) on a trip up to 72 h after delivery [BASELINE]. | M | BR-11 |
| FR-CUS-28 | Customer receives push notifications for status changes and an in-app notification inbox. | M | BR-15 |
| FR-CUS-29 | Receiver receives SMS on assignment (tracking link + delivery code) and on arrival at drop-off. | M | BR-21 |
| FR-CUS-30 | Public tracking web page (no login) shows driver position, vehicle plate and ETA; the link is valid until **1 h after** the trip reaches a terminal status; does not show customer personal data. Proof of delivery remains available to the customer in the app. | M | BR-21 |
| FR-CUS-31 | Customer starts a booking by selecting a **service type** ("What are you sending?": express, shopping, shop to customer, furniture, appliance, household items, business, other goods). The service type sets defaults (suggested cargo categories and presets, helpers offered, waiting rules) but never overrides the fit rules. Only service types active in the city are shown. | M | BR-24 |
| FR-CUS-32 | Customer can add, edit, duplicate and remove item lines before quoting, using size presets or free dimensions; the app shows totals (pieces, weight) and re-quotes after changes. | M | BR-01, BR-24 |
| FR-CUS-33 | Customer can enter an optional **order reference** (≤ 64 chars) on a booking; it is shown in history, on the receipt, in the driver's trip details and in admin search. | M | BR-25 |

## 3. Driver functions (FR-DRV)
| ID | Requirement | Priority | BR |
|---|---|---|---|
| FR-DRV-01 | Driver registers with phone + OTP, then completes profile: full name, date of birth (≥ 21 years [BASELINE]), gender (optional), city, profile selfie (live camera capture), emergency contact. | M | BR-06 |
| FR-DRV-02 | Driver uploads identity documents: national ID or passport (front/back), driving licence (front/back, number, class, expiry), and TIN (optional at MVP, Q-04). | M | BR-06 |
| FR-DRV-03 | Driver registers a vehicle: category, make, model, year, colour, plate number (region + code + number), owner name, **measured cargo space L×W×H cm and load capacity kg (mandatory, ≤ category maximums)**, weather protection (closed space or cover), and the **documents and photos required for the vehicle class** (`vehicle_categories.required_documents` / `required_photos`), e.g. libre, insurance and inspection certificates with expiry; photos FRONT/BACK/LEFT/RIGHT plus CARGO_AREA (three-wheeler, pickup, trucks), TRUNK and INTERIOR_SEATS_FOLDED (sedan, SUV/wagon) or CARRIER_BOX (motorcycle). | M | BR-06 |
| FR-DRV-04 | Driver submits application; status becomes `PENDING_REVIEW`; driver can track status and see rejection reasons per document and resubmit. | M | BR-06 |
| FR-DRV-05 | Driver cannot go online until status `ACTIVE`, vehicle `APPROVED`, no expired mandatory document, and wallet balance above the blocking limit. | M | BR-06, BR-22 |
| FR-DRV-06 | Driver toggles Online/Offline. While online the app shares location in background (foreground service with persistent notification). | M | BR-02, BR-04 |
| FR-DRV-07 | Driver receives job offers **only for goods that fit the driver's own registered vehicle** (FR-SYS-16), showing: pickup distance & ETA, trip distance, pickup/drop-off area names, service type, item summary (pieces, total weight, largest item dimensions, heaviest piece, handling flags), photos, helpers, order reference (if any), payment method, fare and **driver net earning**. Countdown 20 s [BASELINE]. | M | BR-02 |
| FR-DRV-08 | Driver accepts or declines (optional reason). Timeout counts as "missed". Acceptance is first-valid-wins on the server. | M | BR-02 |
| FR-DRV-09 | After acceptance the driver sees full pickup details (exact location, landmark, customer name & phone, cargo details) and can launch external navigation (Google Maps app deep link). | M | BR-04 |
| FR-DRV-10 | Driver progresses the trip: `Arrived at pickup` (geofence check ≤ 300 m [BASELINE]) → `Start loading` → `Picked up` (≥ 1 loading photo required; driver checks the item list against the goods and may report a mismatch, DOC-15 §8) → `Arrived at drop-off` (geofence check) → `Delivered` (POD). For service types without a loading step (e.g. EXPRESS), the app submits `Start loading` and `Picked up` from one action; both events are still recorded. | M | BR-07 |
| FR-DRV-11 | POD requires: receiver delivery code (4 digits) **or** documented exception ("receiver has no code" → photo of receiver ID/goods + receiver name + support override), at least 1 delivery photo, optional signature. | M | BR-07 |
| FR-DRV-12 | Driver can cancel an accepted trip before pickup with reason; repeated cancellations affect performance score (DOC-15 §19). After pickup the driver cannot cancel; must use "Cannot deliver" flow. | M | BR-16 |
| FR-DRV-13 | Driver reports "Customer not reachable/no-show" at pickup after waiting ≥ 15 min [BASELINE] with calls attempted; system cancels with no-show fee to customer. | M | BR-16 |
| FR-DRV-14 | Driver reports "Cannot deliver" (receiver absent, refused, address unreachable) → trip enters `DELIVERY_FAILED` workflow (DOC-15 §15). | M | BR-11 |
| FR-DRV-15 | For cash trips, driver confirms cash amount received; mismatch opens a support case. | M | BR-05 |
| FR-DRV-16 | Driver actions performed offline are stored locally with device timestamp and location and synced in order when connectivity returns. | M | BR-04 |
| FR-DRV-17 | Driver sees earnings: today, this week, per trip breakdown (fare, commission, promo compensation, adjustments, net). | M | BR-09 |
| FR-DRV-18 | Driver sees wallet balance and ledger; tops up via digital payment to settle negative balance; requests payout when balance ≥ minimum payout amount (500 ETB [BASELINE]). | M | BR-09, BR-22 |
| FR-DRV-19 | Driver manages payout destination (bank account or mobile wallet) — change requires OTP and 24 h cooling period. | M | BR-09 |
| FR-DRV-20 | Driver views completed and cancelled jobs, ratings received (average, not individual customer identity), and rates customer after each trip. | M | BR-08 |
| FR-DRV-21 | Driver receives document expiry reminders 30, 14, 7 and 1 day before expiry and can upload renewed documents (re-verified by admin). | M | BR-06 |
| FR-DRV-22 | Driver can create support tickets and an SOS/emergency action that alerts operations with current location. | M | BR-11 |
| FR-DRV-23 | Driver can update vehicle details; changes to plate, category or capacity require re-approval while the old approved record remains active until decision. | S | BR-06 |

## 4. Admin functions (FR-ADM)
| ID | Requirement | Priority | BR |
|---|---|---|---|
| FR-ADM-DSH-01 | Dashboard KPIs: customers, drivers (active/pending/suspended), online drivers, active trips by status, completed/cancelled today, GMV, net revenue; period filter (today/7 d/30 d/12 m/custom). | M | BR-10, BR-12 |
| FR-ADM-DSH-02 | Real-time operational panel: live map of online drivers and active trips; alerts for stuck trips (no status change within SLA), SOS, failed payments. | M | BR-04 |
| FR-ADM-CUS-01 | List/search/filter customers (name, phone, status, registration date); profile view with trips, payments, ratings, tickets. | M | BR-10 |
| FR-ADM-CUS-02 | Suspend/reactivate customer with mandatory reason; notify customer. | M | BR-10 |
| FR-ADM-DRV-01 | Driver application queue with SLA timer; document viewer with zoom/rotate; per-document approve/reject with reason codes. | M | BR-06 |
| FR-ADM-DRV-02 | Approve/reject driver application; approval requires all mandatory documents approved and one vehicle approved. | M | BR-06 |
| FR-ADM-DRV-03 | Suspend (temporary with end date, or indefinite), reactivate, deactivate driver with reason; active trip must be completed or reassigned first. | M | BR-06 |
| FR-ADM-DRV-04 | Driver performance: acceptance rate, cancellation rate, completion rate, rating, on-time pickup rate, complaints; flags when thresholds breached. | M | BR-06 |
| FR-ADM-VEH-01 | Vehicle list and verification; vehicle status (PENDING, APPROVED, REJECTED, SUSPENDED, RETIRED); document expiry view. | M | BR-06 |
| FR-ADM-TRP-01 | Trip list with filters (status, date, city, service type, vehicle category, driver, customer, order reference, payment status); trip detail with timeline, map replay of GPS track, photos, POD, payments, audit. | M | BR-10 |
| FR-ADM-TRP-02 | Manually assign or reassign driver (Dispatcher+ role) with reason. | M | BR-10 |
| FR-ADM-TRP-03 | Cancel trip on behalf of party with fee override option and reason. | M | BR-16 |
| FR-ADM-TRP-04 | Override POD (when receiver has no code) with reason and evidence. | M | BR-07 |
| FR-ADM-PRC-01 | Manage price rules per vehicle category and city: base fare, included km, per-km, per-minute (optional), minimum fare, included weight and per-extra-kg, oversize threshold and oversize item fee, handling fees per flag, helper fee, floor-carry fee, waiting per-minute, night surcharge (optional), rounding; per service type: price adjustment % and free waiting minutes. Changes create a new **version** effective from a date-time; past trips keep their version. Every rule set is marked **placeholder** or **approved** (FR-SYS-17). | M | BR-03, BR-26 |
| FR-ADM-PRC-02 | Manage commission rate (global, per vehicle category) and service fee; versioned. | M | BR-09 |
| FR-ADM-PRC-03 | Manage cancellation fee rules (DOC-16 §7). | M | BR-16 |
| FR-ADM-PRC-04 | Manage promotions: code, type (percent/fixed), cap, min fare, validity, total and per-user limits, eligible categories, first-trip-only flag. | S | BR-19 |
| FR-ADM-PRC-05 | Manage service areas (draw polygon on map, activate/deactivate). | M | BR-01 |
| FR-ADM-PRC-06 | Price simulator: enter pickup/drop-off, service type, items and helpers to preview suitability and fares for every category with draft vs active rules before publishing. | S | BR-03 |
| FR-ADM-PRC-07 | Manage the **approved-fee catalogue**: fee code, en/am label, amount, applicability (vehicle categories, service types, trigger), commission-applicable flag, active; versioned with maker-checker like price rules. | M | BR-26 |
| FR-ADM-FIN-01 | Transaction list (payments, refunds, wallet top-ups, payouts) with provider references and statuses. | M | BR-09 |
| FR-ADM-FIN-02 | Issue full/partial refund for digital payments (Finance Officer); requires reason; above threshold requires second approver (maker-checker). | M | BR-16 |
| FR-ADM-FIN-03 | Cash reconciliation per driver: cash collected, commission owed, settlements, balance; manual adjustment with maker-checker. | M | BR-09 |
| FR-ADM-FIN-04 | Payout batches: generate weekly batch, review, approve (maker-checker), execute via provider, track result; failed payouts return funds to wallet. | M | BR-09 |
| FR-ADM-FIN-05 | Financial reports: daily settlement, commission revenue, promo cost, refunds, outstanding driver balances; CSV/XLSX export. | M | BR-12 |
| FR-ADM-CFG-01 | Manage admin users and roles; assign permissions; deactivate admins. | M | BR-18 |
| FR-ADM-CFG-02 | Manage vehicle categories: name en/am, icon, vehicle class, cargo-space type, capacity kg, volume m³, max item dimensions, max load height, max pieces, max single-item weight, weather protection, max helpers, required documents and photos, required licence classes, sort order, active per city. | M | BR-10 |
| FR-ADM-CFG-03 | Manage cargo categories (name en/am, surcharge %, requires helpers suggestion, requires dimensions, requires photo, prohibited flag, active). | M | BR-10 |
| FR-ADM-CFG-04 | Manage notification templates per event × channel × language with variables; preview; versioned. | M | BR-15 |
| FR-ADM-CFG-05 | Manage system settings (matching parameters, OTP limits, geofence radii, timeouts, support contacts) with validation ranges. | M | BR-10 |
| FR-ADM-CFG-06 | Integration settings page showing provider status and non-secret config (secrets never displayed; stored in secret manager). | M | BR-14 |
| FR-ADM-CFG-07 | Manage **service types**: code, name and description en/am, icon, default cargo categories and size presets, helpers offered, loading step, stuck-trip thresholds, sort order, active per city (price adjustment and free waiting minutes are versioned price data, FR-ADM-PRC-01). | M | BR-24 |
| FR-ADM-CFG-08 | Manage the **fit matrix**: which cargo categories each vehicle category may carry, and the volume fill factor; changes audited and effective immediately for new quotes. | M | BR-02 |
| FR-ADM-RPT-01 | Reports: business performance, customer growth, driver growth, revenue, trip performance, driver performance, customer satisfaction, financial; charts + table + export. | M | BR-12 |
| FR-ADM-SUP-01 | Support desk: tickets list with priority, category, SLA, assignee; conversation thread; internal notes; status workflow (DOC-15 §17). | M | BR-11 |
| FR-ADM-SUP-02 | Incidents (damage/loss/safety) with evidence, investigation notes, outcome, linked compensation/refund. | M | BR-11 |
| FR-ADM-AUD-01 | Audit log viewer: filter by actor, entity, action, date; immutable. | M | BR-18 |

## 5. System / back-end functions (FR-SYS)
| ID | Requirement | Priority | BR |
|---|---|---|---|
| FR-SYS-01 | **Matching engine** selects candidate drivers per DOC-15 §6 — including the fit check against each driver's own vehicle (FR-SYS-16) and the optional category upgrade at the booked price — and sends sequential offers; handles timeouts, declines, radius expansion and no-driver outcome. | M | BR-02 |
| FR-SYS-02 | **Pricing engine** calculates quotes and final fares deterministically from versioned rules, service-type adjustments and the approved-fee catalogue (DOC-16 §3). | M | BR-03, BR-26 |
| FR-SYS-03 | **Location service** ingests driver locations (WebSocket or HTTPS batch), stores latest position in Redis GEO, persists trip GPS points to PostgreSQL, and publishes to subscribers. | M | BR-04 |
| FR-SYS-04 | **Trip state machine** enforces allowed transitions (DOC-15 §3); every transition records actor, time, location and reason. | M | BR-04 |
| FR-SYS-05 | **Payment service** creates payment intents, processes provider webhooks idempotently, verifies status with provider before marking paid, and posts double-entry ledger entries. | M | BR-05 |
| FR-SYS-06 | **Notification service** sends push, SMS and email from templates in user's language; retries with back-off; records delivery status. | M | BR-15 |
| FR-SYS-07 | **Scheduled jobs:** document expiry checks (daily), stuck-trip detection (every 1 min), offer timeouts, quote/OTP expiry clean-up, payout batch generation (weekly), unpaid trip reminders, report aggregation (hourly/daily), data-retention purge (daily). | M | BR-06 |
| FR-SYS-08 | **Rate limiting** per IP, per user and per phone for sensitive endpoints (DOC-10 §9). | M | BR-14 |
| FR-SYS-09 | **Audit logging** for all admin mutations, financial events, status overrides and authentication events. | M | BR-18 |
| FR-SYS-10 | **Media service** issues pre-signed upload URLs, validates type/size, strips EXIF location from customer cargo photos (keeps server-side capture metadata), scans for malware, and serves via short-lived signed URLs. | M | BR-14 |
| FR-SYS-11 | **Ratings aggregation** updates driver/customer rating averages shown in the apps (rolling last 100 rated trips [BASELINE]); performance thresholds (DOC-15 §19) use the last 50 rated trips. | M | BR-08 |
| FR-SYS-12 | **Localization**: all server-generated texts (notifications, receipts, errors) are produced in the user's language. | M | BR-13 |
| FR-SYS-13 | **Analytics events** recorded server-side for KPIs. | M | BR-12 |
| FR-SYS-14 | **Configuration** read from database with in-memory/Redis cache invalidated on change. | M | BR-10 |
| FR-SYS-15 | **Receipt generation** (PDF, en/am) stored in object storage. | M | BR-05 |
| FR-SYS-16 | **Goods-to-vehicle fit engine** evaluates rules F1–F7 (DOC-15 §6.1) at quote time per vehicle category and at offer time per driver's own vehicle, returning suitable/unsuitable with reason codes; a vehicle that fails any rule never receives the offer. | M | BR-02 |
| FR-SYS-17 | **Placeholder price guard**: in the production environment the system refuses to activate a rule set or fee catalogue marked placeholder and refuses to issue quotes while the active set is a placeholder (`PRICING_NOT_APPROVED`); non-production environments show a placeholder banner in Admin and mark receipts "TEST". | M | BR-26 |

## 6. Common validation rules
| Field | Rule |
|---|---|
| Phone | E.164; regex `^\+251[79]\d{8}$`; apps accept `09…`, `07…`, `9…`, `+251…` and normalise. |
| Full name | 2–100 chars, letters (Latin or Ethiopic `ሀ-፿`), spaces, `.`, `'`, `-`. |
| Email | RFC 5322 simplified; ≤ 254 chars; lower-cased. |
| Coordinates | lat −90..90, lng −180..180, 6 decimal places; must be inside an active service area for bookings. |
| Weight | Stored in **grams** (integer), per piece 1 g – 40,000,000 g; apps enter kg with up to one decimal (or a size preset); total weight must pass the fit rules for the selected category. |
| Items | 1–20 item lines [PLACEHOLDER]; quantity 1–999 per line. |
| Order reference | Optional; 1–64 chars; letters, digits, space, `-`, `_`, `/`, `#`. |
| Dimensions | each 1–2,000 cm (integer). |
| Plate number | region code (configurable list) + plate code (1–3) + number (5–6 digits) — **format to be confirmed** with transport authority conventions. |
| Text fields | Trimmed; no control characters; max lengths as specified; stored UTF-8. |
| Money | Integer santim ≥ 0; displayed as `ETB 1,234.00` / `1,234.00 ብር`. |
| Images | JPEG/PNG/HEIC/WebP; ≤ 10 MB upload; server re-encodes to JPEG/WebP. Documents also accept PDF ≤ 10 MB. |
