# DOC-03 — Product Requirements Document (PRD)

| Field | Value |
|---|---|
| Document ID | DOC-03 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Product Manager |
| Related | DOC-02, DOC-05, DOC-11, DOC-12, DOC-13, DOC-28 |

## Table of contents
1. Product overview · 2. Personas · 3. Product principles · 4. Feature catalogue · 5. User stories with acceptance criteria · 6. Release plan · 7. Product metrics · 8. Out of scope

## 1. Product overview
Telalaki consists of three client applications sharing one backend:
| Product | Users | Platform |
|---|---|---|
| **Telalaki** (customer app) | Customers | Android (MVP), iOS (post-MVP) — Flutter |
| **Telalaki Driver** | Drivers | Android (MVP), iOS (post-MVP) — Flutter |
| **Telalaki Admin** | Internal staff | Web (desktop-first, responsive) — Next.js |

## 2. Personas
| Persona | Profile | Goals | Frustrations |
|---|---|---|---|
| **Hanna — small shop owner** (Merkato) | 34, buys and sells stock daily, Android mid-range phone, uses telebirr | Send products to customers and bring stock (up to a pickup load) from suppliers quickly at a fair price | Brokers, haggling, unreliable drivers |
| **Selam — supermarket / furniture store manager** | 38, manages deliveries for a store | Deliver customers' orders the same day with an order reference and a delivery record | Own staff used as couriers, no proof of delivery |
| **Tigist — office worker sending documents** | 31, sends contracts and parcels across the city | Express delivery in under an hour with a delivery code | Paying someone to travel, no tracking |
| **Dawit — moving selected household items** | 29, first-time user | Move a sofa, bed and fridge to a new apartment with 2 helpers | Doesn't know which vehicle fits or a fair price |
| **Abebe — owner-operator driver** | 41, owns a pickup, basic smartphone skills, prefers Amharic | More jobs, fast payment, fewer empty trips | Commission, waiting at vehicle parks, late payment |
| **Kebede / Yonas — motorcycle courier / sedan driver** | 26 / 33, earn from small deliveries in their own vehicle | Many short jobs that fit their vehicle; never asked to carry what cannot fit | Unsuitable requests, low earnings per job |
| **Meron — operations officer** | 27, works in Telalaki office | Verify drivers fast, resolve trip issues | Manual document checks, no visibility |
| **Samuel — finance officer** | 38 | Reconcile cash and digital, pay drivers correctly | Mismatched records |

## 3. Product principles
1. **Simple first:** a booking in ≤ 5 steps; large tap targets; minimal typing.
2. **Amharic-first parity:** every string, notification and SMS available in Amharic.
3. **Works on weak networks:** graceful offline states; driver actions queue and sync.
4. **Trust by design:** verified badges, plate number, photos, delivery code.
5. **Transparent money:** fare breakdown, commission visible to drivers, receipts.

## 4. Feature catalogue
| Feature ID | Feature | App | Priority |
|---|---|---|---|
| F-01 | Phone + OTP sign-up/login | C, D | M |
| F-02 | Profile, language selection | C, D | M |
| F-03 | Saved places (Home, Shop, custom) | C | M |
| F-04 | Pickup/drop-off selection (search, pin, current location, landmark note) | C | M |
| F-05 | Goods details: one or more items (category, description, quantity, weight, dimensions or size preset, handling flags) and photos | C | M |
| F-06 | Vehicle category selection: suitable categories with capacity guide, unsuitable ones disabled with the reason, recommended category | C | M |
| F-07 | Upfront fare estimate with breakdown | C | M |
| F-08 | Helpers option (furniture, appliance, household items) | C | M |
| F-09 | Payment method selection (cash / digital) | C | M |
| F-10 | Promo code | C | S |
| F-11 | Matching progress, cancellation | C | M |
| F-12 | Driver & vehicle card, call driver | C | M |
| F-13 | Live tracking with ETA | C | M |
| F-14 | Receiver SMS with tracking link and delivery code | System | M |
| F-15 | Proof of pickup/delivery viewing | C | M |
| F-16 | Payment after delivery, receipts (PDF) | C | M |
| F-17 | History, ratings & reviews | C, D | M |
| F-18 | Support tickets & complaints | C, D | M |
| F-19 | Push notifications & notification inbox | C, D | M |
| F-20 | Driver onboarding (identity, licence, vehicle, documents) | D | M |
| F-21 | Online/offline toggle | D | M |
| F-22 | Job offers (accept/decline with timer) | D | M |
| F-23 | Trip execution (navigate, arrive, load, pickup photos, deliver, POD) | D | M |
| F-24 | Background location sharing | D | M |
| F-25 | Earnings, wallet, cash settlement, payouts | D | M |
| F-26 | Document expiry alerts | D | M |
| F-27 | Admin dashboard and live map | A | M |
| F-28 | Customer, driver, vehicle management | A | M |
| F-29 | Trip management, reassignment, cancellation | A | M |
| F-30 | Pricing, commission, service areas, promotions | A | M |
| F-31 | Finance: transactions, refunds, cash reconciliation, payouts | A | M |
| F-32 | Support desk: tickets, disputes, incidents | A | M |
| F-33 | Reports & exports | A | M |
| F-34 | RBAC, admin MFA, audit log viewer | A | M |
| F-35 | Notification templates, cargo/vehicle categories, system settings | A | M |
| F-36 | Scheduled bookings, multi-stop | C, D | C |
| F-37 | In-app chat, masked calls | C, D | C |
| F-38 | Corporate accounts & invoicing | C, A | C |
| F-39 | Service type selection ("What are you sending?") | C | M |
| F-40 | Goods-to-vehicle fit check at quote and offer time | System | M |
| F-41 | Order reference on bookings | C, D, A | M |
| F-42 | Service types, fit matrix, fee catalogue, placeholder-price guard | A, System | M |
| F-43 | Merchant accounts (business profile, staff, locations, reports) | C, A | C (R1.2) |
| F-44 | Merchant portal and API integration | Web, API | C (R2) |

## 5. User stories (representative; complete list traced in RTM)
Format: *As a … I want … so that …* + acceptance criteria (Given/When/Then).

**US-C01 — Book a delivery (Customer).** As Hanna, I want to send a customer's order from my shop so that it arrives today.
- Given I am logged in and inside the service area, when I choose "Shop to customer", set pickup and drop-off, add two items and confirm a suitable vehicle, then a booking is created with status `SEARCHING` and I see the upfront fare.
- Given the goods do not fit a vehicle category, then that category is disabled with the reason and the app recommends a suitable one.

**US-C05 — Express document (Customer).** As Tigist, I want to choose "Express", pick "Envelope" and get a motorcycle or car quote in a few taps.
- Given I choose the Envelope preset, then no dimensions need typing and the cheapest suitable category is recommended.

**US-C06 — Furniture with helpers (Customer).** As Dawit, I want to move a sofa (200×90×85 cm) and a fridge (keep upright) with 2 helpers.
- Given these items, then motorcycle, sedan and SUV/wagon are disabled ("Too large"), and three-wheeler and pickup are offered with the helper fee shown.

**US-C07 — Order reference (Merchant at MVP).** As Selam, I want to enter my store's order number on each booking so that I can match deliveries to orders.
- The reference appears in history, on the receipt, in the driver's trip details and in admin search.

**US-C02 — Track.** As a customer I want to see the driver on a map with ETA so that I know when to be ready. *Given* status ∈ {DRIVER_ASSIGNED … ARRIVED_AT_DROPOFF}, the marker updates at least every 10 s while the driver app is online; if no update for 60 s a "Location delayed" banner appears.

**US-C03 — Receiver delivery code.** As a customer sending goods to someone else, I want the receiver to get an SMS with a code so that only the right person can confirm delivery.

**US-C04 — Pay digitally.** As a customer I want to pay with telebirr after delivery and receive a receipt.

**US-D01 — Onboard.** As Abebe I want to register with my phone, upload my ID, licence, vehicle libre, insurance and photos, and see my approval status.

**US-D02 — Receive offer.** As a driver online, I want a loud, full-screen offer with pickup distance, route distance, service type, item summary (count, largest item, heaviest piece, handling), helpers and my net earning, and 20 s to accept. I never receive goods that do not fit my registered vehicle.

**US-D03 — Offline-tolerant trip actions.** As a driver with poor network, my "Arrived", "Picked up" and "Delivered" actions are saved locally with time and location and synced when the network returns.

**US-D04 — Settle cash commission.** As a driver whose wallet is negative, I want to top up via telebirr/Chapa so I can go online again.

**US-A01 — Verify driver.** As Meron I want a queue of pending driver applications with document images side-by-side, checklist and approve/reject-with-reason actions.

**US-A02 — Reassign trip.** As a dispatcher I want to reassign a trip whose driver is unresponsive, with a mandatory reason recorded in the audit log.

**US-A03 — Reconcile cash.** As Samuel I want to see each driver's cash collected, commission owed, settlements and balance.

## 6. Release plan
| Release | Content |
|---|---|
| R0 Internal alpha | F-01…F-07, F-11…F-13, F-20…F-24, F-27…F-29 (sandbox) |
| R1 Pilot (MVP) | All "M" features with Chapa + cash payments, including service types, multi-item goods, fit rules, helpers and order reference; pilot vehicle categories per D-17 |
| R1.1 | "S" features: promo codes, direct telebirr; truck categories activated when supply and demand justify (configuration) |
| R1.2 | Merchant accounts (F-43) |
| R2 | iOS, scheduled bookings, multi-stop, in-app chat, merchant portal and API (F-44) |
| R3 | Corporate accounts, fleet owners, new cities/countries |

## 7. Product metrics
See DOC-02 §7. Instrumentation events (analytics): `booking_started`, `service_type_selected`, `items_entered`, `vehicle_unsuitable_shown`, `booking_quote_viewed`, `booking_confirmed`, `offer_shown`, `offer_accepted`, `offer_declined`, `trip_status_changed`, `payment_started`, `payment_succeeded`, `payment_failed`, `rating_submitted`, `ticket_created`. Events are stored server-side (table `analytics_events`, DOC-09) — no third-party analytics SDK at MVP to respect data localisation (A-15).

## 8. Out of scope (MVP)
See DOC-28 §3.
