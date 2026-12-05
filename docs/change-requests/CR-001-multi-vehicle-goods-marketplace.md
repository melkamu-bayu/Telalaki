# CR-001 — Multi-Vehicle Goods Delivery and Transportation Marketplace

| Field | Value |
|---|---|
| Change request ID | CR-001 |
| Target documentation version | 1.2.0 |
| Baseline being changed | 1.1.0 (approved 2026-12-05) |
| Date | 2026-12-05 |
| Status | **APPROVED by the Project Owner on 2026-12-05.** Implemented in documentation v1.2.0. |
| Requested by | Project Owner ("Final business scope clarification", 2026-12-05) |
| Prepared by | Solution Architect (Claude) |
| Change type | Scope and business-rule change (DOC-01 §11 change control) |

## Table of contents
1. Summary · 2. Reason for change · 3. New scope statement · 4. Service types · 5. Vehicle categories and recommended MVP rollout · 6. Goods model (multiple items) · 7. Goods-to-vehicle fit and matching · 8. Pricing changes and placeholder control · 9. Merchant and business customers · 10. Changes to existing approved rules · 11. New register entries (assumptions, decisions, questions) · 12. Document impact matrix · 13. Implementation and roadmap impact · 14. New and changed risks · 15. Items needing Owner input · 16. Approval

---

## 1. Summary
Telalaki is repositioned from a truck-oriented cargo-transport platform into an **on-demand, multi-vehicle goods delivery and transportation marketplace**. It moves anything from a single document to furniture, for individuals and businesses, with the vehicle that fits the goods. Motorcycles to medium trucks are covered, and ordinary passenger cars can deliver goods that fit safely inside them.

> **Objective:** Telalaki connects people and businesses with the right vehicle to move their goods from any pickup location to any destination.
> Telalaki is a goods transportation and delivery platform. It is **not** a passenger ride-hailing platform: no passenger is ever transported.

Most of the approved architecture is **unchanged**:
- modular monolith, trip state machine (13 statuses)
- sequential offers and race-safe acceptance
- double-entry ledger, payments, delivery-code proof of delivery
- tracking, security, admin, DevOps

The change touches the **catalogue, goods model, fit rules, pricing structure, onboarding by vehicle type and the business documents**.

## 2. Reason for change
| Baseline v1.1.0 | Owner's intended business |
|---|---|
| "Uber-like experience for goods transport" with five vehicle classes from cargo three-wheeler to 15 t heavy truck (DOC-09 §12, DOC-16 §15) | Multi-vehicle marketplace from motorcycle to medium truck; heavy vehicles are a future expansion |
| Segments: traders, household movers, construction SMEs (DOC-27) | Individuals, supermarkets, retail shops, furniture stores, hotels, businesses and merchants |
| One cargo declaration per trip with "largest item" dimensions (`trip_cargo`) | Multiple items with weight and dimensions; services from documents to furniture |
| Vehicle eligibility by declared weight and largest item against category maximums | Explicit goods-to-vehicle fit: category, pieces, weight, dimensions, cargo space, configuration, handling |
| Fares marked [BASELINE] "approved launch values" (D-09) | **Placeholders until real pilot prices are approved; never production prices** |
| Helpers "S", deferred to R1.1 | Loading/unloading assistance needed for furniture and larger goods |
| Merchants out of scope until corporate accounts (R3) | Architecture must support merchant accounts; must not delay the MVP |

## 3. New scope statement (replaces DOC-01 §2–§3 wording, DOC-02 BR-01/BR-02)
**In scope:** on-demand transport of eligible goods between any two points inside active service areas. The vehicle is chosen by the customer from the categories the system marks suitable, or the system recommends one.

**Out of scope (unchanged unless stated):**
- passenger transport of any kind
- prohibited goods (REG-01 Q-10 list, unchanged)
- refrigerated or hazardous cargo
- intercity / long-haul freight
- bidding and negotiation
- scheduled and multi-stop bookings (R2)
- corporate credit and invoicing (R3)

## 4. Service types (new concept)
A **service type** is the customer's entry point ("What are you sending?"). It sets defaults and suggestions, never hard rules. The hard rules come from the goods and the fit check (§7). Service types are **data** (new table `service_types`), editable in Admin.

All waiting minutes below are **[PLACEHOLDER — NOT FOR PRODUCTION]**.

| Code | Service (en) | Typical goods | Suggested vehicle classes | Loading help offered | Free waiting pickup / drop-off |
|---|---|---|---|---|---|
| `EXPRESS` | Express delivery | Documents, envelopes, parcels, small packages | Motorcycle, sedan | No | 5 / 5 min |
| `SHOPPING` | Shopping delivery | Supermarket, grocery and market purchases | Motorcycle, sedan, SUV/wagon | No | 15 / 5 min |
| `SHOP_TO_CUSTOMER` | Shop to customer | Retail products from a shop to a customer | Motorcycle → pickup (by size) | Optional | 10 / 10 min |
| `FURNITURE` | Furniture delivery | Sofas, beds, tables, chairs | Cargo three-wheeler, pickup, trucks | Yes (suggested) | 30 / 20 min |
| `APPLIANCE` | Appliance delivery | TVs, refrigerators, washing machines | Sedan/SUV (small items), three-wheeler, pickup | Yes (suggested for large) | 20 / 20 min |
| `HOUSEHOLD_ITEMS` | Household items | Moving **selected** household items (not full house moves at MVP) | SUV/wagon, three-wheeler, pickup | Yes | 30 / 20 min |
| `BUSINESS` | Business-to-business | Stock between shops, warehouses, offices | Any suitable | Optional | 20 / 20 min |
| `GENERAL` | Other goods | Any eligible goods | Any suitable | Optional | 15 / 15 min |

Each service type defines:
- default cargo categories and size presets
- whether item dimensions are mandatory
- whether helpers are offered or suggested
- free waiting minutes and stuck-trip alert thresholds
- an optional price adjustment (§8)
- an active flag per city

## 5. Vehicle categories and recommended MVP rollout
### 5.1 Vehicle category model (extends `vehicle_categories`)
Each category gains:
- `vehicle_class`: `TWO_WHEELER`, `PASSENGER_CAR`, `SUV_WAGON`, `THREE_WHEELER`, `PICKUP`, `TRUCK_SMALL`, `TRUCK_MEDIUM` or `TRUCK_LARGE`
- `cargo_space_type`: `CARRIER_BOX`, `TRUNK_AND_SEAT`, `ENCLOSED_CABIN`, `OPEN_BED` or `CLOSED_BOX`
- `is_weather_protected`
- `max_pieces`
- `max_single_item_weight_kg`
- `max_load_height_cm` (open beds)
- `required_documents` and `required_photos` (per class)
- `required_licence_classes` (existing column)
- `is_active` (existing; per city via the new `city_vehicle_categories`)

**Per-vehicle values:** each vehicle also stores its own measured cargo space (`cargo_length_cm`, `cargo_width_cm`, `cargo_height_cm`, `capacity_kg`, existing columns, now **mandatory**). These are checked by the verification officer against photos and must be ≤ the category maximums.

### 5.2 Proposed categories
All capacity figures are **[PLACEHOLDER — to be replaced by field measurement of common Addis Ababa models, Q-20]**.

| Code | Name (en) | Class | Cargo space | Max kg | Max item L×W×H (cm) | Max pieces | Weather-protected | Proposed rollout |
|---|---|---|---|---|---|---|---|---|
| `MOTORCYCLE` | Motorcycle courier | TWO_WHEELER | Carrier box | 15 | 50×40×40 | 3 | Yes (closed box required) | **Pilot**, gated by legal confirmation Q-18 |
| `SEDAN` | Car (sedan/hatchback) | PASSENGER_CAR | Trunk + rear seat | 150 | 100×80×45 | 10 | Yes | **Pilot**, gated by Q-17 |
| `SUV_WAGON` | SUV / station wagon | SUV_WAGON | Enclosed cabin (seats folded) | 250 | 160×100×80 | 20 | Yes | **Pilot**, gated by Q-17 |
| `CARGO_THREE_WHEELER` | Cargo three-wheeler | THREE_WHEELER | Open bed or closed box | 500 | 180×130×120 | 40 | Per vehicle | **Pilot** |
| `PICKUP` | Pickup truck | PICKUP | Open bed | 1,000 | 190×150×150 | 60 | Per vehicle (cover) | **Pilot** |
| `TRUCK_SMALL` | Small truck (≈3.5 t) | TRUCK_SMALL | Closed box / open | 3,500 | 400×200×200 | — | Per vehicle | Built and seeded **inactive**; activated by configuration when supply and demand justify |
| `TRUCK_MEDIUM` | Medium truck (≈7 t) | TRUCK_MEDIUM | Closed box / open | 7,000 | 550×230×230 | — | Per vehicle | Built and seeded **inactive** |
| `TRUCK_LARGE` | Large commercial vehicle | TRUCK_LARGE | — | — | — | — | — | **Future** (class reserved; not seeded) |

### 5.3 Why this rollout
- **Motorcycles and cars** cover the highest-frequency jobs: express, shopping, shop-to-customer and small appliances. They need no helpers and are the most widely available supply.
- **Cargo three-wheelers and pickups** cover furniture, large appliances and selected household items with helpers, which completes the "document to furniture" promise at launch.
- **Trucks** add little to the pilot and split scarce driver supply across more categories. Because categories are data, activating them later needs **no code change**.
- The pilot launches with **whichever pilot categories pass their legal gate**. If Q-18 blocks motorcycles, sedans carry express jobs.

## 6. Goods model — multiple items (replaces single `trip_cargo` declaration)
- A booking contains **1–20 item lines [PLACEHOLDER limit]**. Each line has:
  - cargo category
  - short description
  - quantity
  - approximate weight per piece
  - dimensions (L×W×H cm)
  - handling flags: fragile, keep upright, keep dry, two-person lift
- **Size presets** avoid typing for small goods: Envelope (≤ 35×25×2 cm, ≤ 0.5 kg), Small box (≤ 30×30×30 cm, ≤ 5 kg), Medium box (≤ 50×40×40 cm, ≤ 15 kg), Large box (≤ 80×60×60 cm, ≤ 30 kg) [PLACEHOLDER].
- Choosing a preset fills dimensions and maximum weight. Free dimensions are **mandatory** for categories flagged `requires_dimensions` (furniture, large appliances, household items).
- **Weight precision:** documents weigh under 1 kg, so weight is stored in **grams** (integer, 1 g – 40,000,000 g). This replaces "1–40,000 kg integer" (DOC-05 §6) and the `trip_cargo.weight_kg` check.
- The booking keeps one booking-level description, photos (0–5; **≥ 1 mandatory** when any item's cargo category is flagged `requires_photo`, seeded for furniture and large appliances) and the prohibited-goods declaration.
- **New cargo categories [seed, editable]:** `DOCUMENTS`, `SMALL_PARCEL`, `GROCERIES`, `RETAIL_GOODS`, `SMALL_ELECTRONICS`, `LARGE_APPLIANCE`, `FURNITURE`, `HOUSEHOLD_ITEMS`, `BUSINESS_STOCK`, `CONSTRUCTION_MATERIALS`, `GENERAL`, plus the existing prohibited entries (unchanged).

## 7. Goods-to-vehicle fit and matching
### 7.1 Fit rules
The rules are deterministic and explainable. They run on the server, twice:
- at **quote time**, against each vehicle category's maximums
- at **offer time**, against each candidate driver's **own registered vehicle**

A category or vehicle is suitable only if **all** rules pass.

| Rule | Check | Reason code if failed |
|---|---|---|
| F1 Category allowed | Every item's cargo category is allowed for the vehicle category (admin-editable allow matrix, §7.2) | `CATEGORY_NOT_ALLOWED` |
| F2 Total weight | Σ(weight × quantity) ≤ capacity | `WEIGHT_EXCEEDED` |
| F3 Single item weight | Heaviest piece ≤ `max_single_item_weight_kg` | `ITEM_TOO_HEAVY` |
| F4 Item dimensions | Each item fits the cargo space allowing rotation (sorted item dimensions ≤ sorted space dimensions). If **keep upright**, the item's height must fit the space height without rotation. Open beds use `max_load_height_cm`. | `ITEM_TOO_LARGE` |
| F5 Total volume | Σ(item volume × quantity) ≤ cargo volume × fill factor (0.6 [PLACEHOLDER]) | `VOLUME_EXCEEDED` |
| F6 Pieces | Σ quantity ≤ `max_pieces` | `TOO_MANY_PIECES` |
| F7 Handling | **Keep dry** requires a weather-protected space or a vehicle with a declared cover. **Two-person lift** requires helpers ≥ 1 or a vehicle class that allows helpers. | `HANDLING_NOT_SUPPORTED` |

**What this guarantees:** a motorcycle can never receive a furniture job (F1, F4), and a sedan can never receive goods that cannot fit safely inside (F2–F6).

**Known limitation:** F5 is a conservative volume heuristic, not full 3-D packing. Three safety nets back it up:
1. Mandatory photos for large goods.
2. The driver's existing right to decline at pickup with `CARGO_MISMATCH` without penalty (DOC-15 §8).
3. The existing re-pricing exception E3 (DOC-16 §4).

### 7.2 Default allow matrix (F1) [seed, editable in Admin]
| Cargo category | Motorcycle | Sedan | SUV/wagon | Three-wheeler | Pickup | Trucks |
|---|---|---|---|---|---|---|
| Documents, small parcel, groceries, retail goods, small electronics | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| Business stock, general, household items | ✗ | ✓ (if fits) | ✓ | ✓ | ✓ | ✓ |
| Large appliances | ✗ | ✗ | ✓ (if fits) | ✓ | ✓ | ✓ |
| Furniture | ✗ | ✗ | ✓ (small pieces, if fits) | ✓ | ✓ | ✓ |
| Construction materials | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ |

### 7.3 Customer flow
1. The customer selects a service type, then pickup and destination, then items.
2. The quote evaluates **all active categories in one route call** (unchanged cost rule, DOC-17 §2) and returns each category as suitable or unsuitable with a reason.
3. The **recommended** category is the cheapest suitable one; ties go to the smallest class.
4. The customer may pick any suitable category. Unsuitable categories are shown disabled with a plain-language reason ("Too large for a motorcycle").

### 7.4 Matching changes (DOC-15 §6)
- **Candidate filter:** add "driver's own vehicle passes F1–F7". Category equality is kept by default.
- **New optional upgrade:** setting `dispatch.allow_category_upgrade` (default **off**) lets the matcher offer the job, **at the booked price**, to drivers of a larger suitable category. This happens only after the first radius round fails and only if the driver accepts the shown earning. It mitigates thin supply.
- **Per-category radii:** the setting may hold an override per vehicle class (e.g. motorcycles 2 → 4 → 7 km) [PLACEHOLDER].
- **Routing mode:** motorcycle quotes and ETAs use Google Routes `TWO_WHEELER` travel mode **if supported for Ethiopia [TO VERIFY]**, otherwise `DRIVE`.
- **Offer screen** (driver, DS-14) adds: service type, item count, largest item dimensions, heaviest piece, handling flags, helpers.

## 8. Pricing changes and placeholder control
### 8.1 Extended fare formula (extends DOC-16 §3; integer santim, half-up rounding unchanged)
```
transport_fare_raw = base_fare[cat] + max(0, d − included_km[cat]) × per_km[cat] + t × per_minute[cat]
weight_surcharge   = max(0, total_weight_kg − included_weight_kg[cat]) × per_extra_kg[cat]
size_surcharge     = Σ oversize_item_fee[cat] for each piece whose longest side > oversize_threshold_cm[cat]
service_adjustment = transport_fare_raw × service_type.adjustment_bps / 10000      (may be 0)
cargo_surcharge    = transport_fare_raw × max(cargo_category.surcharge_bps) / 10000  (existing)
night_surcharge    = existing rule
transport_fare     = max(minimum_fare[cat], sum of the lines above)
handling_fees      = Σ handling_fee[flag][cat] (e.g. FRAGILE, KEEP_UPRIGHT) once per booking
helpers_fee        = helpers × helper_fee[cat]                                         (existing)
floor_carry_fee    = floors_without_lift × floor_fee[cat]  (pickup and drop-off; optional input; R1 if feature flag on)
approved_fees      = Σ admin-defined fee items applicable to the booking (new fee catalogue)
waiting_fee        = existing rule, free minutes now per service type × category
FARE (F)           = transport_fare + handling_fees + helpers_fee + floor_carry_fee + approved_fees
```

- **Commission base:** commission applies to `transport_fare` plus handling fees. Labour fees (helpers, floor carry) stay **excluded**, extending D-09.
- **Approved fee items:** each has code, en/am label, amount, applicability (category, service type) and a commission-applicable flag. They appear as named lines in the quote breakdown and the receipt. Customers never pay a fee they did not see before confirming.
- **Driver earnings:** the driver's net earning continues to be shown on every offer.

### 8.2 Placeholder control
This enforces "never treat placeholder prices as production prices".
1. A new label, **[PLACEHOLDER — NOT FOR PRODUCTION]**, applies to every fare, fee, capacity and timing value introduced or changed by this CR. **All fare values in DOC-16 §15 are reclassified from [BASELINE] to [PLACEHOLDER]**, as the Owner requested.
2. `price_rule_sets` gains `is_placeholder BOOLEAN NOT NULL DEFAULT TRUE`. Seed migrations only create placeholder rule sets.
3. **Enforced in code:** when `TELALAKI_ENV=production`, the system **refuses to activate** a placeholder rule set and **refuses to issue quotes** if the active set for the city is a placeholder (`PRICING_NOT_APPROVED`, 503). Admin shows a red "Placeholder prices — not for production" banner in all other environments, and receipts outside production carry a "TEST" watermark.
4. Real prices enter only as a new rule set with `is_placeholder = false`, through the existing maker-checker publish flow, with the Owner's approval recorded in the audit log.
5. **Commission rate (15 %) and service fee (0):** kept as approved in D-09 unless the Owner decides otherwise (§15).

### 8.3 Placeholder fare table for development and testing only [PLACEHOLDER — NOT FOR PRODUCTION]
| Category | Base ETB | Per km | Min fare | Included kg | Per extra kg | Helper fee |
|---|---|---|---|---|---|---|
| MOTORCYCLE | 60 | 12 | 80 | 5 | 2 | — |
| SEDAN | 120 | 20 | 150 | 30 | 1 | — |
| SUV_WAGON | 160 | 25 | 200 | 60 | 1 | 150 |
| CARGO_THREE_WHEELER | 150 | 20 | 200 | 200 | 0.5 | 150 |
| PICKUP | 300 | 35 | 400 | 400 | 0.5 | 150 |
| TRUCK_SMALL / TRUCK_MEDIUM | v1.1 values | v1.1 values | v1.1 values | 2,000 / 4,000 | 0.2 | 150 |

These numbers exist only so developers and testers can exercise the engine. They carry no commercial meaning and are replaced by the market survey (ACT-06).

## 9. Merchant and business customers
The approach is phased so the MVP is not delayed.

| Phase | Capability | Data / architecture |
|---|---|---|
| **R1 (MVP)** | A business uses a normal customer account. Optional **order reference** (≤ 64 chars) per booking, shown to the driver and on history, receipts and admin search. Saved places already cover shop locations. | `trips.customer_order_reference`. Nothing else is built. Design rule: `trips.customer_id` always identifies the booking **user**, so a merchant can be added later without migration of history. |
| **R1.2** (proposed) | **Merchant accounts:** registration with business profile (legal name, trade licence, TIN, business type: supermarket, retail, furniture, hotel, restaurant-supply, other), verification by ops, multiple staff users with roles (owner/manager/staff), multiple pickup locations with opening hours, delivery history and business reports (CSV export, monthly spend, on-time rate). Booking from the customer app in a "business mode". | New `merchants` module: `merchants`, `merchant_members`, `merchant_locations`, `merchant_documents`; `trips.merchant_id` (nullable, expand-only migration); admin screens for merchant verification |
| **R2** | Merchant web portal and **API integration** (API keys, order creation, status webhooks) for supermarkets and stores with their own systems; bulk/batched orders | API-key auth surface `/v1/merchant/*`; outbound webhooks via the outbox |
| **R3** (unchanged) | Corporate accounts, invoicing, credit terms, monthly statements | Existing DOC-28 plan |

## 10. Changes to existing approved rules
| # | Approved rule (v1.1.0) | Proposed (v1.2.0) | Documents |
|---|---|---|---|
| 1 | Helpers optional, priority S, R1.1 (FR-CUS-08, BR-20, F-08) | **M** for FURNITURE, APPLIANCE, HOUSEHOLD_ITEMS service types; max per category | DOC-02, DOC-03, DOC-05, DOC-16, DOC-28 |
| 2 | One cargo declaration, largest-item dimensions (FR-CUS-05) | Multiple item lines with presets (§6) | DOC-05, DOC-09, DOC-10, DOC-11 |
| 3 | Weight 1–40,000 kg integer (DOC-05 §6) | Grams, 1 g – 40,000,000 g; must pass fit rules | DOC-05, DOC-09 |
| 4 | Suitability = weight/dimension vs category max (FR-CUS-07) | Fit rules F1–F7 at quote **and** offer time (§7) | DOC-05, DOC-15, DOC-16 |
| 5 | Matching: category equality only (DOC-15 §6) | Plus own-vehicle fit; optional category upgrade; per-class radii | DOC-15, DOC-13 §11 |
| 6 | Free waiting 30 min pickup / 20 min drop-off for all | Per service type × category (§4) | DOC-15, DOC-16 §5, DOC-13 §11 |
| 7 | Stuck alerts: ASSIGNED 45, LOADING 90, IN_TRANSIT 180 min | Per service type | DOC-13 §11 |
| 8 | Mandatory vehicle documents same for all (libre, insurance, inspection) | Per vehicle class (`required_documents`), e.g. motorcycle: licence class for motorcycles, libre, insurance and a photo of the closed carrier box | DOC-15 §2/§4, DOC-12 DS-08/09, DOC-25 |
| 9 | Vehicle photo angles include `CARGO_AREA` | Add `CARRIER_BOX`, `TRUNK`, `INTERIOR_SEATS_FOLDED`; required set per class | DOC-09, DOC-12 |
| 10 | Fare numbers [BASELINE], approved launch values (D-09, Q-03) | [PLACEHOLDER — NOT FOR PRODUCTION] with technical guard (§8.2) | REG-01, DOC-16, DOC-13 |
| 11 | Delivery code stored only as HMAC (`trips.delivery_code_hash`) | Store encrypted (for display to customer during the trip) **and** HMAC (for verification). Fixes the v1.1.0 inconsistency found in the Phase 0 audit. | DOC-09, DOC-18 |
| 12 | Tracking link: "expires when trip ends" vs "+1 h" vs "photo 7 days" | Link valid until terminal status + 1 h; proof of delivery remains in the customer app (audit fix) | DOC-05, DOC-10, DOC-11, DOC-15 |
| 13 | Rating window 100 (FR-SYS-11) vs 50 (DOC-12, DOC-15) | Displayed average = last 100; performance thresholds = last 50; both labelled (audit fix) | DOC-05, DOC-12, DOC-15 |
| 14 | Payment-method switch: FRS vs DOC-16 §8.4 | Follow DOC-16 §8.4 (audit fix) | DOC-05 |
| 15 | Wording "cargo transportation and ride-hailing platform" | "Goods delivery and transportation marketplace — not passenger ride-hailing" | README, DOC-01 |
| 16 | Domain term "trip" | Kept as the internal/API entity name (`trips`, `/v1/trips`) to limit churn; **user-facing copy says "delivery" / "order"** (Amharic wording chosen by the professional translators, ACT-04) | GLOSSARY, DOC-11, DOC-12, DOC-14 |

## 11. New register entries (REG-01)
**Assumptions**
- **A-19:** Ordinary passenger cars, SUVs and station wagons may deliver goods that pass the fit rules; no passengers are carried.
- **A-20:** Service types are data; adding or removing one requires no code change.
- **A-21:** Customers' item declarations are estimates; the driver's check at pickup and photos are the control.

**Decisions** (proposed, approved together with this CR)
- **D-13:** Scope — multi-vehicle goods delivery and transportation marketplace (§3).
- **D-14:** Service types and multi-item goods model (§4, §6).
- **D-15:** Goods-to-vehicle fit rules F1–F7 at quote and offer time (§7).
- **D-16:** Placeholder pricing label and production guard (§8.2).
- **D-17:** Pilot rollout categories (§5.2) and helpers promoted to MVP for large-goods service types.
- **D-18:** Merchant phasing R1 / R1.2 / R2 / R3 (§9).

**Open questions** (external; pilot launch gate, not development blockers)
- **Q-17 (Legal):** Can privately registered passenger cars, SUVs and station wagons carry goods for payment through a platform? Which plate type, licence or operator permit is required? Working position: categories are built; activation per city is gated by configuration until counsel confirms.
- **Q-18 (Legal):** Is motorcycle delivery permitted in Addis Ababa, and under which conditions (areas, hours, permits)? City authorities have reportedly restricted motorcycle use in recent years, so this must be verified. Working position: MOTORCYCLE is built but inactive until confirmed; sedans serve express jobs meanwhile.
- **Q-19 (Business):** Real pilot prices for every category, fee and service type. **Supersedes the Q-03 resolution for fares.** Working position: placeholders with the production guard.
- **Q-20 (Operations):** Field-measured cargo space and practical load limits of the most common vehicle models per category in Addis Ababa. Working position: placeholder capacities (§5.2).

## 12. Document impact matrix
Every listed document is updated to **v1.2.0** after approval. Documents not listed keep their content and receive only a version/status bump.

| Document | Sections affected | Nature of change |
|---|---|---|
| `README.md` (root) and `docs/README.md` | Intro, §1, §5, §6 | New positioning, service types, vehicle range, new decisions |
| `CHANGELOG.md` | New 1.2.0 entry | Record of CR-001 |
| `INDEX.md`, `GLOSSARY.md` | Index; new terms | Add change-requests folder; service type, fit rule, vehicle class, placeholder, merchant, order reference; "trip" vs "delivery" wording |
| REG-01 Assumptions/Decisions/Questions | §2, §3, §4, §5 | A-19…A-21, D-13…D-18, Q-17…Q-20; Q-03 fares reopened as Q-19; new label [PLACEHOLDER] |
| DOC-01 Charter | §2, §3, §4, §5, §6 | Background, vision, objectives (OBJ-1 wording), scope, stakeholders (merchants) |
| DOC-02 BRD | BR-01, BR-02, BR-20; new BR-24 (service types), BR-25 (merchant readiness) | Scope and priorities |
| DOC-03 PRD | §2 personas, §4 features, §5 stories, §6 release plan | New personas (supermarket manager, furniture store, express sender, sedan driver, motorcycle courier); F-05/F-06/F-08 changes; new features (service type, multi-item, size presets, order reference) |
| DOC-04 SRS | §2 overall description, §5 data requirements | Product perspective; new data entities |
| **DOC-05 FRS** | FR-CUS-05, 06, 07, 08, 10, 13; new FR-CUS-31 (service type), FR-CUS-32 (items), FR-CUS-33 (order reference); FR-DRV-03, 07, 10; FR-ADM-PRC-01, 02, 06; FR-ADM-CFG-02, 03; new FR-ADM-CFG-07 (service types), FR-ADM-CFG-08 (fit matrix), FR-ADM-PRC-07 (fee catalogue); FR-SYS-01, 02; §6 validation | Core functional changes |
| DOC-06 NFR | §1 capacity | Peak profiles for express (more, shorter jobs); quote latency unchanged |
| DOC-07 Architecture | §6.1 modules, §14 evolution | `catalog` owns `service_types` and the fit matrix; `fleet` owns class attributes; `pricing` owns the fee catalogue; reserved `merchants` module (R1.2) |
| DOC-08 ADRs | New ADR-016, ADR-017, ADR-018 | Fit engine; placeholder guard; merchant model and phasing |
| **DOC-09 + `schema.sql`** | catalog, fleet, pricing, bookings tables; §12 seed | New: `service_types`, `city_vehicle_categories`, `vehicle_category_cargo_rules`, `price_fee_items`, `trip_items`. Changed: `vehicle_categories`, `vehicles`, `vehicle_photos`, `price_rules`, `price_rule_sets.is_placeholder`, `quotes`, `trips` (`service_type_id`, `customer_order_reference`, encrypted delivery code). `trip_cargo` keeps booking-level fields only. New seed. |
| `diagrams/database-erd.md` | Catalog, bookings views | New tables |
| **DOC-10 API + inventory** | §10.2 quote, §10.3 create trip, §10.5 offer payload | `service_type`, `items[]`, reason codes; new API-029 `GET /v1/catalog/service-types`, admin endpoints for service types, fit matrix, fee catalogue |
| **DOC-11 Customer app** | §2, §3, CS-06…CS-11, CS-13, CS-19 | New CS-30 "What are you sending?"; item list editor with presets; suitability reasons; order reference |
| **DOC-12 Driver app** | DS-08, DS-09, DS-14, DS-16 | Class-specific onboarding; richer offer; item checklist at pickup |
| **DOC-13 Admin** | §2, §9, §11 | Service types screen, fit matrix editor, fee catalogue, placeholder banner, per-service settings |
| DOC-14 UI/UX | §6, §7 | Service tiles and vehicle illustrations (motorcycle → truck); item editor and size-preset components |
| **DOC-15 Workflows** | §2, §4, §5, §6, §8 | Onboarding per class; fit in quoting and matching; pickup item check |
| **DOC-16 Pricing** | §2, §3, §5, §14, §15, §16 | Extended formula, fee catalogue, placeholder control, new worked example (motorcycle express + pickup furniture with helpers) |
| DOC-17 Integrations | §2 | Routes `TWO_WHEELER` mode [TO VERIFY] |
| DOC-18 Security | §11 legal | Q-17, Q-18 |
| DOC-19 + test plans | DOC-19 §7; TEST-CASES-PLATFORM (TC-MCH, new TC-FIT, TC-PRC); TEST-PLAN-CUSTOMER/DRIVER/ADMIN | Fit-rule table tests, placeholder-guard tests, multi-item quote tests, class-specific onboarding tests |
| DOC-20 DevOps | §7 | `TELALAKI_ENV` drives the placeholder guard (documented) |
| DOC-21 Roadmap | §3, §4 | Added scope and effort (§13 below) |
| DOC-22 Risks | Register | R-LEG-05, R-LEG-06, R-BUS-06, R-OPS-03 (§14) |
| DOC-23/24/25 Manuals | Ops procedures, user manuals, admin manual | Service types, vehicle classes, fit mismatches at pickup, placeholder pricing procedure |
| DOC-27 Business model | Segments, revenue, competitor scan | Individuals plus merchants; express vs freight economics |
| DOC-28 MVP scope | §2, §3, §4 | Pilot categories, helpers in MVP, merchant phasing |
| RTM (generated) | All | Regenerate; must report zero gaps |

## 13. Implementation and roadmap impact
- **No code exists yet**, so there is no rework cost; changes land directly in the first implementation.
- **Milestone mapping:**
  - M1 (foundation): schema includes the new tables.
  - M3 (catalog/onboarding): service types, vehicle classes, class-specific documents.
  - M4 (pricing and trips): fit engine, extended formula, fee catalogue, placeholder guard.
  - M5 (matching): own-vehicle fit, upgrade option.
  - Merchant accounts are **not** in the MVP milestones (R1.2).
- **Added effort, rough estimate:**
  - multi-item model, fit engine and tests: +2–3 person-weeks
  - pricing extensions and guard: +1–2
  - app UI (service tiles, item editor, richer offer): +2–3
  - admin configuration screens: +1–2
  - documentation update: about 1
- **Testing additions:**
  - table-driven tests for every fit rule and reason code
  - property tests: a suitable category's vehicle never fails F2–F6 for the same goods
  - tests that the placeholder guard blocks quotes in production mode
  - an updated worked example reproduced exactly by the pricing engine

## 14. New and changed risks (DOC-22)
| ID | Risk | Mitigation |
|---|---|---|
| R-LEG-05 | Passenger cars carrying goods for payment may need licences or commercial plates (Q-17) | Per-city activation by configuration; legal opinion before pilot |
| R-LEG-06 | Motorcycle delivery restricted in Addis Ababa (Q-18) | Category built but inactive; sedans cover express jobs |
| R-BUS-06 | Driver supply split across many categories → lower match rate | Pilot with five categories at most; optional category upgrade; supply-first onboarding per category |
| R-OPS-03 | Wrong declarations → items don't fit at pickup | Presets, mandatory photos for large goods, driver mismatch flow without penalty, E3 adjustment, customer education |
| R-BUS-02 (changed) | Customers keep using brokers | Now also: placeholder prices replaced by surveyed prices before the pilot (Q-19) |

## 15. Items needing Owner input
1. **Approve or amend** this CR (scope, service types, fit rules, placeholder guard, pilot categories, merchant phasing).
2. **Commission:** keep 15 % and service fee 0 (D-09) for all categories, or treat them as placeholders too?
3. **Express economics:** should a minimum fare apply to motorcycle and sedan jobs, or may a promotion bring them below it? (Default: minimum fare always applies before promotions, as in v1.1.0.)
4. Confirm the pilot categories (§5.2): motorcycle\*, sedan\*, SUV/wagon\*, cargo three-wheeler, pickup (\* subject to Q-17/Q-18).

## 16. Approval
| Role | Decision | Date |
|---|---|---|
| Project Owner | ☑ Approved | 2026-12-05 |

**Resolution of §15 items.** The Owner approved the CR without amending the open items, so the defaults stated in this CR apply:
1. Commission 15 % and service fee 0 remain as approved in D-09; they are not placeholders.
2. The minimum fare always applies before promotions (unchanged DOC-16 §3/§6 order of calculation).
3. Pilot categories are MOTORCYCLE, SEDAN, SUV_WAGON, CARGO_THREE_WHEELER and PICKUP, subject to the legal gates Q-17 and Q-18.

Either value can be changed later through the normal change-control process.

On approval:
1. The documents in §12 are updated to v1.2.0 on this branch.
2. The RTM is regenerated with zero gaps.
3. The updated `schema.sql` is validated on PostgreSQL 16 + PostGIS.
4. The change is submitted for the Owner's review before commit and pull request.
