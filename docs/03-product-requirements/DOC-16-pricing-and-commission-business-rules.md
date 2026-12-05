# DOC-16 — Pricing and Commission Business Rules

| Field | Value |
|---|---|
| Document ID | DOC-16 |
| Version | 1.1.0 |
| Date | 2026-12-05 |
| Status | Approved (D-05, D-06, D-07, D-09, D-12) — all numbers are [BASELINE], editable as versioned data |
| Owner | Product Manager / Finance |
| Implemented by | `pricing`, `ledger`, `payments` modules (DOC-07); tables in DOC-09 |

## Table of contents
1. Principles · 2. Inputs · 3. Fare formula · 4. Price lock and re-pricing exceptions · 5. Waiting charges · 6. Promotions · 7. Cancellation fees · 8. Payment rules · 9. Cash commission settlement · 10. Driver payouts · 11. Ledger postings · 12. Taxes · 13. Rounding · 14. Worked example · 15. Baseline parameter table · 16. Acceptance criteria

## 1. Principles
1. Prices are computed **only on the server** from the **active versioned rule set** for the pickup city.
2. Every quote stores inputs, rule-set version, commission rule and line-item breakdown — any fare is reproducible.
3. Customers see the total and breakdown **before** booking; drivers see their **net earning** in every offer.
4. No surge pricing at MVP.

## 2. Inputs
| Input | Source |
|---|---|
| `d` route distance (km) | Google Routes API, driving mode, pickup → drop-off, traffic-unaware (`TRAFFIC_UNAWARE`) for stable pricing |
| `t` route duration (min) | Same call (used only if `per_minute_santim > 0` and for ETA) |
| Vehicle category rule `r` | `price_rules` of the active `price_rule_sets` for the city |
| Cargo surcharge `s_c` (bps) | `cargo_categories.surcharge_bps` |
| Helpers `h` | Customer input (0…`max_helpers`) |
| Night window | `price_rules.night_start/night_end` evaluated at booking time in local time |
| Commission `k` (bps), service fee `S` | Active `commission_rules` (category-specific overrides default) |
| Promo | Validated promotion |
If the Routes API is unavailable: fall back to straight-line distance × **1.35** [BASELINE detour factor] and flag the quote `distance_source = ESTIMATED`; the quote is still honoured.

## 3. Fare formula
```
distance_fare   = max(0, d − r.included_km) × r.per_km
time_fare       = t × r.per_minute                       (0 by default)
trip_fare_raw   = r.base_fare + distance_fare + time_fare
cargo_surcharge = trip_fare_raw × s_c / 10000
night_surcharge = trip_fare_raw × r.night_surcharge_bps / 10000   (if in night window)
transport_fare  = max(r.minimum_fare, trip_fare_raw + cargo_surcharge + night_surcharge)
helpers_fee     = h × r.helper_fee
FARE  (F)       = transport_fare + helpers_fee            ← quoted fare
SERVICE FEE (S) = commission_rule.service_fee            (customer-paid platform fee, default 0)
DISCOUNT (P)    = promotion discount (≤ F, see §6)
TOTAL (T)       = round(F + S − P)                        ← amount customer pays
```
Breakdown line codes: `BASE_FARE`, `DISTANCE`, `TIME`, `CARGO_SURCHARGE`, `NIGHT_SURCHARGE`, `MINIMUM_FARE_ADJUSTMENT`, `HELPERS`, `SERVICE_FEE`, `PROMO`, `WAITING`, `ADJUSTMENT`, `TAX` (reserved, §12).

**Commission and driver earning**
```
COMMISSION (K)  = round(transport_fare_final × k / 10000)     ← helpers fee excluded from commission [DECISION D-09]
DRIVER EARNING (E) = F_final − K
PLATFORM REVENUE   = K + S
PROMO COST         = P (funded by platform; driver earning is NOT reduced by promos)
```
where `F_final = F + waiting_fee + approved adjustments` and `transport_fare_final = transport_fare + waiting_fee + adjustments`.

## 4. Price lock and re-pricing exceptions (D-05)
The quoted fare `F` is locked when the trip is created. The final fare may differ **only** by:
| # | Exception | Mechanism | Approval |
|---|---|---|---|
| E1 | Waiting beyond free minutes (§5) | Automatic from status timestamps | None (shown live to customer) |
| E2 | Customer changes drop-off (MVP: via support) | Admin re-quotes new route; difference posted as `ADJUSTMENT` | Dispatcher proposes in ticket with customer consent; Finance Officer posts adjustment (`finance.adjust`), checker approves |
| E3 | Cargo materially different from declaration (weight/category) and driver proceeds | Driver reports via support; admin adjustment | Ops Manager decides in ticket; Finance posts adjustment (maker-checker); customer notified |
| E4 | Delivery failed → return to pickup (DOC-15 §15) | Return fare = `return_fare_bps` × distance_fare back to pickup + base 0 | Automatic after admin confirms failed delivery |
| E5 | Goodwill reduction | Negative adjustment | Finance (maker-checker) |
Actual GPS distance **does not** change the fare (platform absorbs route variance).

## 5. Waiting charges
- Pickup waiting time = `picked_up_at − arrived_pickup_at` (includes loading). Drop-off waiting = `delivered_at − arrived_dropoff_at`.
- Each has `free_waiting_minutes` (default 30 min pickup incl. loading, 20 min drop-off [BASELINE]).
- `waiting_fee = Σ max(0, wait − free) × waiting_per_minute`, capped at `waiting_fee_cap_minutes` (60 [BASELINE]) per stop.
- Driver app shows a waiting timer after free time ends; customer app shows accruing charge.

## 6. Promotions
- One promo per trip; validated at quote and re-validated at booking.
- `PERCENT`: `P = min(F × value/10000, max_discount)`; `FIXED`: `P = min(value, F)`.
- Conditions: validity window, city, eligible categories, min fare, first-trip-only, per-user limit, total limit.
- Redemption is **reserved** at booking (counts toward limits), **redeemed** at completion, **released** on cancellation/no-driver.
- Promo never reduces driver earning or commission base.

## 7. Cancellation fees (customer)
| Scenario | Condition | Fee [BASELINE] | Driver receives |
|---|---|---|---|
| C0 | Cancelled while `SEARCHING` | 0 | — |
| C1 | Within grace period (120 s) after assignment | 0 | — |
| C2 (`CUSTOMER_AFTER_GRACE`) | After grace, before driver arrival | 50 ETB; **waived** if driver is > 10 min later than ETA at assignment | Fee − commission |
| C3 (`CUSTOMER_AFTER_ARRIVAL`) | After driver arrived at pickup | 20 % of quoted transport fare, min = base fare | Fee − commission |
| C4 (`CUSTOMER_NO_SHOW`) | Driver waited ≥ 15 min after arrival and ≥ 2 call attempts logged | Same as C3 | Fee − commission |
| Driver cancels | Any time before pickup | 0 to customer; trip re-dispatched | Performance penalty (DOC-15 §19) |
| Admin cancels | Any | Override 0…C3 amount, reason mandatory | Per override |
Collection: the fee becomes an **outstanding balance** (`CUSTOMER_RECEIVABLE`); a customer with an outstanding balance must pay it (digital) before the next booking, or it is added to the next cash trip total with explicit display. After pickup, cancellation is not possible (exception flows only).

## 8. Payment rules (D-06)
1. Payment method chosen at booking: `CASH` or `DIGITAL`.
2. **Digital:** payment requested after status `DELIVERED`. Customer has 24 h [BASELINE] to pay; reminders at 1 h, 6 h, 23 h. Until paid, customer cannot book. After 24 h, case auto-escalated to support; driver earning is still credited (platform bears collection risk) — [DECISION D-06].
3. **Cash:** driver collects `T` at delivery and confirms the amount in app; trip → `COMPLETED` with `payment_status = PAID`.
4. Customer may switch DIGITAL → CASH until `DELIVERED` (driver notified); CASH → DIGITAL any time before driver confirms cash.
5. A payment is `SUCCEEDED` only after server-side verification with the provider (never on client redirect alone).
6. Duplicate successful payments are auto-refunded.

## 9. Cash commission settlement (D-07)
- On a cash trip the driver holds `T`; platform posts: driver owes `K + S − P` (if promo applied, platform compensates `P`).
- Driver wallet balance may go negative. Thresholds [BASELINE]: warning at **−1,500 ETB**; **blocking at −2,000 ETB** (driver cannot go online, FR-DRV-05).
- Driver settles by digital top-up (Chapa), or earnings from digital trips net off automatically.
- Finance can apply manual adjustments with maker-checker (FR-ADM-FIN-03).

## 10. Driver payouts (D-12)
- Weekly automatic batch every Monday 06:00 EAT for wallets with balance ≥ **500 ETB** minimum [BASELINE], to the default payout method (24 h cooling period after change).
- On-demand payout request: max 1 per day, min 500 ETB.
- **Holds:** earnings linked to trips with an open dispute/incident are held (excluded from payable balance) until resolved.
- Payout execution: Chapa Transfers API where available for the destination (bank/wallet), otherwise manual bank transfer file with confirmation upload. Failed payouts reverse to wallet with notification.

## 11. Ledger postings (ADR-011)
Convention: **positive = debit, negative = credit**. Driver wallet is credit-normal: displayed balance = −Σ entries (positive means Telalaki owes the driver).

| Event | Entries |
|---|---|
| Digital trip paid (`T`, `F`, `K`, `S`, `P`, `E = F − K`) | Dr PROVIDER_CLEARING `T`; Dr PROMO_EXPENSE `P`; Cr DRIVER_WALLET `E`; Cr PLATFORM_REVENUE `K + S` |
| Cash trip completed | Dr DRIVER_WALLET `K + S − P`; Dr PROMO_EXPENSE `P`; Cr PLATFORM_REVENUE `K + S` |
| Cancellation fee charged (fee `C`, commission `Kc`) | Dr CUSTOMER_RECEIVABLE `C`; Cr DRIVER_WALLET `C − Kc`; Cr PLATFORM_REVENUE `Kc` |
| Cancellation fee paid digitally | Dr PROVIDER_CLEARING `C`; Cr CUSTOMER_RECEIVABLE `C` |
| Digital trip unpaid at completion | Dr CUSTOMER_RECEIVABLE `T`… replaced by PROVIDER_CLEARING when paid (same structure as cancellation fee) |
| Driver top-up `X` | Dr PROVIDER_CLEARING `X`; Cr DRIVER_WALLET `X` |
| Payout initiated `Y` | Dr DRIVER_WALLET `Y`; Cr PAYOUT_CLEARING `Y` |
| Payout confirmed | Dr PAYOUT_CLEARING `Y`; Cr PLATFORM_BANK (or PROVIDER_CLEARING) `Y` |
| Payout failed | Reverse "initiated" entries |
| Refund `R` (platform fault) | Dr REFUND_EXPENSE `R`; Cr PROVIDER_CLEARING `R` |
| Refund `R` (driver fault, decided in incident) | Dr DRIVER_WALLET `R`; Cr PROVIDER_CLEARING `R` |
| Provider settles to bank `Z` | Dr PLATFORM_BANK `Z`; Cr PROVIDER_CLEARING `Z` (fees: Dr payment-fee expense via ADJUSTMENT account until a dedicated account is approved) |
Nightly job verifies: Σ entries per transaction = 0; cached balances = Σ entries; PROVIDER_CLEARING reconciles with provider reports.

## 12. Taxes [OPEN Q-04]
The system supports a `TAX` line and `TAX_PAYABLE` account, driven by settings `tax.vat_rate_bps` (default **0** until tax advice) and `tax.vat_base` (`FULL_FARE` | `PLATFORM_FEE_ONLY`). Ethiopia's VAT Proclamation No. 1341/2024 (standard rate 15 %, with marketplace/electronic-platform rules) must be assessed by a tax advisor before launch, including withholding obligations on driver payouts. Receipt layout (DOC-11 §5) reserves TIN and VAT fields.

## 13. Rounding
All intermediate values in santim as integers (multiplications use integer arithmetic with half-up rounding at each line). `T` rounded half-up to `rounding_santim` (default 100 = 1 ETB); rounding difference goes to the `MINIMUM_FARE_ADJUSTMENT`/`ROUNDING` line so the breakdown sums exactly.

## 14. Worked example [BASELINE values]
Light truck, d = 9.45 km, construction materials (+10 %), 2 helpers, digital, promo 50 ETB fixed, commission 15 %, service fee 0.
| Line | Calculation | ETB |
|---|---|---|
| Base fare | | 400.00 |
| Distance | (9.45 − 0) × 45.00 | 425.25 |
| trip_fare_raw | | 825.25 |
| Cargo surcharge | 825.25 × 10 % | 82.53 |
| transport_fare | max(500, 907.78) | 907.78 |
| Helpers | 2 × 150 | 300.00 |
| **F** | | **1,207.78** |
| Promo | | −50.00 |
| **T** (rounded) | 1,157.78 → | **1,158.00** (rounding +0.22) |
| K | 907.78 × 15 % | 136.17 |
| E | F − K = 1,207.78 − 136.17 | 1,071.61 |
| Platform revenue | K + rounding 0.22 | 136.39 |
Rounding differences are assigned to platform revenue, never to the driver. Ledger check: T (1,158.00) + P (50.00) = 1,208.00 = E (1,071.61) + platform revenue (136.39) ✓.

## 15. Baseline parameter table (approved launch values — D-09, Q-03 resolved)
Values are loaded as price rule set **v1** for Addis Ababa by the seed migration. Changes are made as new rule-set versions in Admin (maker-checker); they never require a code change.

| Category | Base | Per km | Min fare | Helper fee |
|---|---|---|---|---|
| THREE_WHEELER | 150 | 20 | 200 | 150 |
| PICKUP | 300 | 35 | 400 | 150 |
| LIGHT_TRUCK | 400 | 45 | 500 | 150 |
| MEDIUM_TRUCK | 800 | 70 | 1,000 | 150 |
| HEAVY_TRUCK | 1,500 | 110 | 2,000 | 150 |
Other: commission 15 %, service fee 0, free waiting 30/20 min, waiting 5 ETB/min, cancel C2 50 ETB, C3 20 %, return fare 50 % of distance fare, blocking −2,000 ETB, min payout 500 ETB.

## 16. Acceptance criteria
1. Pricing engine unit tests reproduce §14 exactly and property tests confirm Σ breakdown = T.
2. Changing a rule set never changes existing quotes/trips.
3. Ledger invariants hold for every scenario in §11 (automated tests).
4. Admin simulator (FR-ADM-PRC-06) output equals customer quote for identical inputs.
