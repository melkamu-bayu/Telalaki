# DOC-16 — Pricing and Commission Business Rules

| Field | Value |
|---|---|
| Document ID | DOC-16 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved (D-05, D-06, D-07, D-09, D-12, D-16) — commission 15 % and service fee 0 approved; **all fare, fee, capacity and waiting values are [PLACEHOLDER — NOT FOR PRODUCTION]** (§17), editable as versioned data |
| Owner | Product Manager / Finance |
| Implemented by | `pricing`, `ledger`, `payments` modules (DOC-07); tables in DOC-09 |

## Table of contents
1. Principles · 2. Inputs · 3. Fare formula · 4. Price lock and re-pricing exceptions · 5. Waiting charges · 6. Promotions · 7. Cancellation fees · 8. Payment rules · 9. Cash commission settlement · 10. Driver payouts · 11. Ledger postings · 12. Taxes · 13. Rounding · 14. Worked examples · 15. Placeholder parameter table · 16. Acceptance criteria · 17. Placeholder price control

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
| Helpers `h` | Customer input (0…`max_helpers` of the category; offered for service types with helpers) |
| Items | Item lines: quantity, weight per piece (g), dimensions, handling flags (FR-CUS-05) |
| Service type `st` | `price_service_adjustments` of the active rule set: `adjustment_bps`, free waiting minutes (versioned with the rule set) |
| Weight and size rule | `price_rules.included_weight_kg`, `per_extra_kg_santim`, `oversize_threshold_cm`, `oversize_item_fee_santim` |
| Handling fees | `price_rules.handling_fees` (JSON per flag, e.g. FRAGILE, KEEP_UPRIGHT) |
| Floors without lift | Customer input (pickup + drop-off), × `price_rules.floor_fee_santim` (feature `features.floor_carry`) |
| Approved fees | Active `price_fee_items` whose applicability matches the booking |
| Night window | `price_rules.night_start/night_end` evaluated at booking time in local time |
| Commission `k` (bps), service fee `S` | Active `commission_rules` (category-specific overrides default) |
| Promo | Validated promotion |
If the Routes API is unavailable: fall back to straight-line distance × **1.35** [BASELINE detour factor] and flag the quote `distance_source = ESTIMATED`; the quote is still honoured.

## 3. Fare formula
```
distance_fare   = max(0, d − r.included_km) × r.per_km
time_fare       = t × r.per_minute                       (0 by default)
trip_fare_raw   = r.base_fare + distance_fare + time_fare
weight_surcharge   = max(0, W_kg − r.included_weight_kg) × r.per_extra_kg       (W = total weight of all pieces)
size_surcharge     = Σ r.oversize_item_fee for each piece whose longest side > r.oversize_threshold_cm
service_adjustment = trip_fare_raw × st.adjustment_bps / 10000                 (may be negative or 0)
cargo_surcharge    = trip_fare_raw × max(s_c over all items) / 10000
night_surcharge    = trip_fare_raw × r.night_surcharge_bps / 10000              (if in night window)
transport_fare     = max(r.minimum_fare, trip_fare_raw + weight_surcharge + size_surcharge
                         + service_adjustment + cargo_surcharge + night_surcharge)
handling_fees      = Σ r.handling_fees[flag] for each distinct handling flag present in the booking
helpers_fee        = h × r.helper_fee
floor_carry_fee    = floors_without_lift (pickup + drop-off) × r.floor_fee
approved_fees      = Σ amount of each applicable approved fee item
FARE  (F)          = transport_fare + handling_fees + helpers_fee + floor_carry_fee + approved_fees   ← quoted fare
SERVICE FEE (S) = commission_rule.service_fee            (customer-paid platform fee, default 0)
DISCOUNT (P)    = promotion discount (≤ F, see §6)
TOTAL (T)       = round(F + S − P)                        ← amount customer pays
```
Breakdown line codes: `BASE_FARE`, `DISTANCE`, `TIME`, `WEIGHT_SURCHARGE`, `SIZE_SURCHARGE`, `SERVICE_ADJUSTMENT`, `CARGO_SURCHARGE`, `NIGHT_SURCHARGE`, `MINIMUM_FARE_ADJUSTMENT`, `HANDLING`, `HELPERS`, `FLOOR_CARRY`, `FEE:<code>` (approved fee item), `SERVICE_FEE`, `PROMO`, `WAITING`, `ADJUSTMENT`, `ROUNDING`, `TAX` (reserved, §12). Every fee a customer pays appears as a named line in the quote **before** confirmation and on the receipt.

**Commission and driver earning**
```
COMMISSION (K)  = round(commission_base × k / 10000)
                  commission_base = transport_fare_final + handling_fees + approved fees flagged commission-applicable
                  ← labour fees (helpers, floor carry) excluded from commission [DECISION D-09]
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
- Each has free waiting minutes set **per service type** in the rule set (`price_service_adjustments.free_wait_pickup_min` / `free_wait_dropoff_min`), e.g. EXPRESS 5/5, SHOPPING 15/5, FURNITURE 30/20 [PLACEHOLDER — NOT FOR PRODUCTION]; the waiting rate per minute comes from the vehicle category's price rule.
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

## 14. Worked examples [PLACEHOLDER — NOT FOR PRODUCTION] values from §15
The examples fix the calculation method; their numbers have no commercial meaning. The pricing engine tests must reproduce every line exactly (§16).

### 14.1 Example A — Express document by motorcycle
EXPRESS, 1 envelope (0.3 kg), d = 6.2 km, digital, no promo, commission 15 %, service fee 0.
| Line | Calculation | ETB |
|---|---|---|
| Base fare | | 60.00 |
| Distance | (6.2 − 0) × 12.00 | 74.40 |
| trip_fare_raw | | 134.40 |
| Weight surcharge | 0.3 kg ≤ 5 kg included | 0.00 |
| transport_fare | max(80, 134.40) | 134.40 |
| **F** | | **134.40** |
| **T** (rounded) | 134.40 → | **134.00** (rounding −0.40) |
| K | 134.40 × 15 % | 20.16 |
| E | F − K = 134.40 − 20.16 | 114.24 |
| Platform revenue | K + rounding (−0.40) | 19.76 |
Ledger check: T (134.00) + P (0.00) = 134.00 = E (114.24) + platform revenue (19.76) ✓.

### 14.2 Example B — Furniture by pickup with helpers
FURNITURE, d = 9.45 km. Items: 1 sofa 60 kg, 180×85×80 cm, two-person lift; 1 refrigerator 70 kg, 70×70×170 cm, keep upright, two-person lift. 2 helpers, 3 floors without lift at drop-off (`features.floor_carry` on), digital, promo 50 ETB fixed, commission 15 %, service fee 0. Cargo surcharge: FURNITURE and LARGE_APPLIANCE 5 % each → max 5 %.

Fit (DOC-15 §6.1): MOTORCYCLE and SEDAN fail F1 (`CATEGORY_NOT_ALLOWED`); SUV_WAGON fails F4 (sofa longer than 160 cm); CARGO_THREE_WHEELER fails F4 (upright refrigerator 170 cm > 120 cm height); PICKUP passes. Its open-bed load height is 180 cm, and the volume is 1.224 + 0.833 = 2.057 m³ ≤ 3.5 × 0.6 = 2.10 m³.
| Line | Calculation | ETB |
|---|---|---|
| Base fare | | 300.00 |
| Distance | (9.45 − 0) × 35.00 | 330.75 |
| trip_fare_raw | | 630.75 |
| Weight surcharge | 130 kg ≤ 400 kg included | 0.00 |
| Size surcharge | 2 pieces longer than 150 cm × 75.00 | 150.00 |
| Cargo surcharge | 630.75 × 5 % | 31.54 |
| transport_fare | max(400, 812.29) | 812.29 |
| Handling | KEEP_UPRIGHT | 50.00 |
| Helpers | 2 × 150.00 | 300.00 |
| Floor carry | 3 × 50.00 | 150.00 |
| **F** | | **1,312.29** |
| Promo | | −50.00 |
| **T** (rounded) | 1,262.29 → | **1,262.00** (rounding −0.29) |
| K | (812.29 + 50.00) × 15 % | 129.34 |
| E | F − K = 1,312.29 − 129.34 | 1,182.95 |
| Platform revenue | K + rounding (−0.29) | 129.05 |
Ledger check: T (1,262.00) + P (50.00) = 1,312.00 = E (1,182.95) + platform revenue (129.05) ✓. Rounding differences are assigned to platform revenue, never to the driver.

## 15. Placeholder parameter table [PLACEHOLDER — NOT FOR PRODUCTION]
The seed migration loads these values as price rule set **v1** for Addis Ababa with `is_placeholder = true`. They exist only so that development and testing can exercise the engine; they carry **no commercial meaning**. Real pilot prices (Q-19, ACT-06) are entered as a new rule set with `is_placeholder = false`, through maker-checker with the Owner's approval (§17). No code change is required.

All amounts in ETB. Included km = 0 for all categories.
| Category | Base | Per km | Min fare | Included kg | Per extra kg | Oversize threshold (cm) | Oversize fee / piece | Handling FRAGILE / KEEP_UPRIGHT | Helper fee (max) | Floor fee | Waiting / min |
|---|---|---|---|---|---|---|---|---|---|---|---|
| MOTORCYCLE | 60 | 12 | 80 | 5 | 2.00 | — | — | 20 / 0 | — (0) | — | 2 |
| SEDAN | 120 | 20 | 150 | 30 | 1.00 | 80 | 30 | 20 / 0 | — (0) | — | 3 |
| SUV_WAGON | 160 | 25 | 200 | 60 | 1.00 | 120 | 40 | 20 / 0 | 150 (2) | 50 | 4 |
| CARGO_THREE_WHEELER | 150 | 20 | 200 | 200 | 0.50 | 150 | 50 | 20 / 50 | 150 (2) | 50 | 5 |
| PICKUP | 300 | 35 | 400 | 400 | 0.50 | 150 | 75 | 20 / 50 | 150 (4) | 50 | 5 |
| TRUCK_SMALL (inactive) | 400 | 45 | 500 | 2,000 | 0.20 | 300 | 100 | 20 / 50 | 150 (4) | 50 | 5 |
| TRUCK_MEDIUM (inactive) | 800 | 70 | 1,000 | 4,000 | 0.20 | 400 | 150 | 20 / 50 | 150 (6) | 50 | 5 |

Cargo-category surcharges [PLACEHOLDER — NOT FOR PRODUCTION]: FURNITURE and LARGE_APPLIANCE 5 %, CONSTRUCTION_MATERIALS 10 %, all others 0 %. Service-type price adjustments: 0 % for all service types. Approved-fee catalogue: empty.

Other values: commission 15 % and service fee 0 (**approved**, D-09); cancellation C2 50 ETB, C3 20 %, return fare 50 % of distance fare, wallet blocking −2,000 ETB, min payout 500 ETB ([BASELINE], unchanged).

## 16. Acceptance criteria
1. Pricing engine unit tests reproduce both §14 examples exactly and property tests confirm Σ breakdown = T for random multi-item bookings.
2. Changing a rule set never changes existing quotes/trips.
3. Ledger invariants hold for every scenario in §11 (automated tests).
4. Admin simulator (FR-ADM-PRC-06) output equals customer quote for identical inputs.
5. The placeholder guard (§17) blocks activation and quoting in production in automated tests.

## 17. Placeholder price control (D-16)
1. `price_rule_sets.is_placeholder` defaults to `true` and covers everything versioned with the rule set (price rules, service-type adjustments, fee items); seed data is always placeholder.
2. When `TELALAKI_ENV = production`, the backend **refuses to publish or activate** a placeholder rule set or fee item (`PRICING_NOT_APPROVED`, 409). It also **refuses to issue quotes** while the active rule set of the pickup city is a placeholder (`PRICING_NOT_APPROVED`, 503); the customer app shows "Booking is not yet available in this city".
3. In non-production environments, Admin shows a persistent red banner "Placeholder prices — not for production" on all pricing screens, and receipts carry a "TEST" watermark.
4. Marking a rule set `is_placeholder = false` requires permission `pricing.approve`, a reason referencing the Owner's approval, and a checker different from the maker; the action is audited.
5. The guard can be relaxed only by a code change reviewed by two approvers; there is no configuration switch to disable it.
