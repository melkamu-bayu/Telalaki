# Telalaki — Assumptions, Decisions and Open Questions Register

| Field | Value |
|---|---|
| Document ID | REG-01 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | **Approved — development baseline**. Living document, reviewed at every phase gate |
| Owner | Product Manager (business items), Solution Architect (technical items) |
| Approval | Sponsor approval 2026-12-05; sponsor delegated the decisions to the documentation team, to be made according to recognised standards. v1.2.0: change request CR-001 (multi-vehicle goods marketplace) approved by the Project Owner 2026-12-05 |

This register is the **single place** where assumptions (A-xx), decisions (D-xx) and questions (Q-xx) are recorded. Every other document references these IDs instead of restating them.

## 1. Labelling convention (used in all documents)

| Label | Meaning |
|---|---|
| **[CONFIRMED]** | Stated in the original project brief or verified against a primary/public source cited in the document. |
| **[PROPOSED]** | Recommended solution. Since v1.1.0 every [PROPOSED] item tied to an approved D-xx is binding for development. |
| **[ASSUMPTION]** | Accepted working assumption (A-xx); development proceeds on it; invalidation triggers change control. |
| **[OPEN]** | Item that only an external party (legal counsel, tax advisor, regulator, provider) can close; tracked as Q-xx with a gate. |
| **[DECISION]** | Formal decision (D-xx). All D-01…D-12 are **Approved** (v1.1.0); D-13…D-18 approved with CR-001 (v1.2.0). |
| **[BASELINE]** | Approved launch value for a number (price, fee, limit, timeout). Stored as data and editable in Admin → Pricing/Configuration without code change; recalibrated from pilot data. (Replaces the v1.0.0 label [BASELINE].) |
| **[PLACEHOLDER]** | Written in full as **[PLACEHOLDER — NOT FOR PRODUCTION]**. A development/test value with no commercial or operational meaning (v1.2.0, D-16). It must be replaced by an approved value before the pilot. Placeholder prices are blocked in production by the system itself (DOC-16 §17). |

## 2. Assumptions (accepted as development baseline)

| ID | Assumption | Impact if false | Validation owner | Validate by |
|---|---|---|---|---|
| A-01 | The product name is **Telalaki** (Amharic ተላላኪ), renamed from "DRY-Cargo". Domains `telalaki.et` / `telalaki.com` and package IDs `et.telalaki.customer`, `et.telalaki.driver` are used. Registration is action ACT-01. | Rebranding of apps, domains, package IDs | Sponsor / Legal | Phase 1 |
| A-02 | Pilot launches in **Addis Ababa** only; other Ethiopian cities follow after pilot KPIs are met. | Service-area config, ops staffing | Product Manager | Phase 1 |
| A-03 | **Android first.** iOS builds from the same Flutter code, published in R2. | Store accounts, QA scope | Sponsor | — (D-10) |
| A-04 | Telalaki acts as a **technology intermediary** (marketplace) connecting customers with independent drivers/owner-operators; it is not itself the carrier. | Licensing, liability, tax, insurance | Legal | Before pilot (Q-01/Q-02) |
| A-05 | MVP supports **on-demand bookings with one pickup and one drop-off**. Scheduled and multi-stop trips are R2. | Booking model, pricing | Product Manager | — |
| A-06 | Single currency **ETB**; all amounts stored as integer **santim**. | Multi-currency later requires currency column (already designed) | Architect | — |
| A-07 | Digital payments are collected **after delivery** (no pre-authorisation assumed from local providers). Cash collected by the driver at delivery. | Payment flow, credit risk | Finance / Architect | — (D-06) |
| A-08 | Revenue = **percentage commission** on the transport fare plus an optional fixed service fee. Commission **15 % [BASELINE]**. | Financial model | Finance | Pilot review |
| A-09 | Customers are individuals and businesses (supermarkets, retail shops, furniture stores, hotels, other merchants). At MVP a business books through a normal customer account with an optional order reference; merchant accounts follow in R1.2, merchant API in R2, corporate invoicing and credit in R3 (D-18). | Merchants module | Product Manager | — |
| A-10 | Admin web is internal; MVP admin language English (i18n-ready). Customer and driver apps ship in **English and Amharic**. | Translation budget | Product Manager | — |
| A-11 | Drivers use Android smartphones (Android 8.0+, GPS, camera, mobile data); connectivity is intermittent. | Offline design of driver app | Mobile Architect | Phase 4 field test |
| A-12 | One driver operates **one active vehicle** at a time; owner may differ from driver; fleet-owner accounts are R3. | Data model already supports owner ≠ driver | Product Manager | — |
| A-13 | Loading/unloading **helpers** are supplied by the driver and priced per helper. | Pricing | Operations | Pilot review |
| A-14 | Telalaki does **not** insure cargo at MVP; liability limited by Terms of Service (see Q-05 resolution). | Claims handling | Legal | Before pilot |
| A-15 | Personal data of Ethiopian users is stored in Ethiopia (PDPP 1321/2024). Hosting is **in-country** (D-03). | Hosting choice, cost | Legal / Architect | — |
| A-16 | Development team of 8–11 people (DOC-21). | Timeline | Sponsor | — |
| A-17 | The **receiver** may differ from the customer and can receive SMS. | POD flow | Product Manager | — |
| A-18 | Users identify by **Ethiopian mobile number** (`+2519…` Ethio telecom, `+2517…` Safaricom Ethiopia). | Validation rules | Architect | — |
| A-19 | Ordinary passenger cars (sedans/hatchbacks), SUVs and station wagons may deliver goods that pass the fit rules (D-15). **No passenger is ever transported**; Telalaki is not a ride-hailing service. | Vehicle categories, legal gate Q-17 | Legal / Product Manager | Before pilot |
| A-20 | Service types (express, shopping, furniture…) are configuration data; adding, changing or deactivating one needs no code change. | Catalog design | Architect | — |
| A-21 | Customers' item weights and dimensions are estimates; size presets, photos and the driver's check at pickup are the controls (DOC-15 §8). | Fit rules, mismatch handling | Operations | Pilot review |

## 3. Decisions — all APPROVED 2026-12-05

| ID | Decision | Standard / rationale | Reference | Status |
|---|---|---|---|---|
| D-01 | Technology stack: Flutter (mobile), Next.js + TypeScript (admin, public web), Python FastAPI (backend), PostgreSQL 16 + PostGIS, Redis 7, Celery, S3-compatible storage. | Weighted evaluation (cost, maintainability, performance, security, scalability, local fit) in DOC-07 §2; mature, open-source, widely skilled stacks | DOC-07, ADR-002…006 | **Approved** |
| D-02 | **Modular monolith** deployed as 4 process types (api, realtime, worker, scheduler); single DB, module-owned tables, outbox events. | Avoid premature microservices; clear extraction path | ADR-001, ADR-014 | **Approved** |
| D-03 | Hosting **in Ethiopia**: Tier III (or equivalent) data centre/cloud with Kubernetes, S3-compatible storage and a second site for backups/DR; provider chosen by RFP (ACT-03). International cloud only with written legal approval. | PDPP 1321/2024 data localisation; ISO/IEC 27001-certified provider preferred | ADR-008, DOC-18 L1 | **Approved** |
| D-04 | Payments: **Chapa** (NBE-licensed gateway) at MVP for trip payments, top-ups and payouts; **direct telebirr** in R1.1; M-PESA evaluated later. Hosted checkout only. | Single integration for most local methods; PCI DSS scope minimised (no card data) | ADR-009, DOC-17 §4 | **Approved** |
| D-05 | **Upfront, locked pricing** with the five re-pricing exceptions E1–E5. | Price transparency (OBJ-4); reproducible fares | ADR-007, DOC-16 §4 | **Approved** |
| D-06 | Digital payment **after delivery**; 24 h grace; customer with unpaid trip cannot book; driver earning credited regardless (platform bears collection risk). | Driver trust; no pre-auth available | DOC-16 §8 | **Approved** |
| D-07 | Cash commission via driver **wallet**: warning −1,500 ETB, blocking −2,000 ETB [BASELINE]. | Bounded credit exposure per driver | DOC-16 §9 | **Approved** |
| D-08 | Matching: sequential exclusive offers, 20 s timeout, radii 3 → 6 → 10 km, 5 offers/round, 3 rounds, 5 min max, scoring weights 0.60/0.15/0.15/0.10 [BASELINE]. | Fairness + speed; tunable in Admin | DOC-15 §6 | **Approved** |
| D-09 | Commission 15 %, service fee 0, labour fees (helpers, floor carrying) excluded from the commission base, cancellation rules [BASELINE]. **Amended by D-16 (v1.2.0): all fare, fee and waiting values are [PLACEHOLDER — NOT FOR PRODUCTION]** until the Owner approves pilot prices (Q-19); commission and service fee stay approved. | Launch values; recalibrated after Phase 1 market survey and pilot via versioned rule sets | DOC-16 | **Approved (amended v1.2.0)** |
| D-10 | Android-first launch; iOS in R2. | Market device share; budget | A-03 | **Approved** |
| D-11 | Proof of delivery = 4-digit receiver code (primary) + ≥ 1 photo (mandatory) + optional signature; admin override with evidence. | Non-repudiation with low-tech receivers | DOC-15 §10 | **Approved** |
| D-12 | Driver payouts **weekly (Monday)** plus on-request (1/day), minimum 500 ETB [BASELINE], 24 h cooling period on new payout methods. | Cash-flow for drivers; fraud control | DOC-16 §10 | **Approved** |
| D-13 | **Scope:** Telalaki is an on-demand, **multi-vehicle goods delivery and transportation marketplace** serving individuals and businesses, for goods from a single document to furniture. Not passenger ride-hailing; not heavy freight at MVP. | Owner's business scope clarification | CR-001, DOC-01 §3 | **Approved** |
| D-14 | **Service types** (EXPRESS, SHOPPING, SHOP_TO_CUSTOMER, FURNITURE, APPLIANCE, HOUSEHOLD_ITEMS, BUSINESS, GENERAL) as configurable entry points, and a **multi-item goods model** (1–20 item lines with size presets, weight in grams). | Simple entry for very different jobs; accurate fit and pricing | CR-001 §4, §6; DOC-05; DOC-09 | **Approved** |
| D-15 | **Goods-to-vehicle fit rules F1–F7** (allowed category, total weight, heaviest item, item dimensions with rotation, volume with fill factor, pieces, handling), evaluated at quote time per vehicle category and at offer time per driver's own vehicle. Optional category upgrade at the booked price (default off). | Deterministic, explainable, testable; no unsafe assignments | CR-001 §7; DOC-15 §6; ADR-016 | **Approved** |
| D-16 | **Placeholder pricing control:** new label [PLACEHOLDER — NOT FOR PRODUCTION]; rule sets carry `is_placeholder`; in production the system refuses to activate placeholder rule sets or to quote with them. Real prices only via maker-checker with Owner approval. | Owner requirement: placeholder prices never treated as production prices | DOC-16 §17; ADR-017 | **Approved** |
| D-17 | **Pilot vehicle categories:** MOTORCYCLE (gated by Q-18), SEDAN and SUV_WAGON (gated by Q-17), CARGO_THREE_WHEELER, PICKUP. TRUCK_SMALL/TRUCK_MEDIUM built and seeded inactive; TRUCK_LARGE reserved for the future. **Loading helpers are MVP** for FURNITURE, APPLIANCE and HOUSEHOLD_ITEMS. | Highest-frequency jobs plus furniture at launch without splitting driver supply | CR-001 §5; DOC-28 | **Approved** |
| D-18 | **Merchant phasing:** R1 order reference on bookings; R1.2 merchant accounts (business profile, staff, locations, reports); R2 merchant portal + API; R3 corporate invoicing/credit. | Merchants served early without delaying the MVP | CR-001 §9; ADR-018 | **Approved** |

## 4. Questions — resolution status

### 4.1 Resolved by decision (development proceeds)
| ID | Question | Resolution (2026-12-05) |
|---|---|---|
| Q-03 | Commission, service fee and fare parameters | Commission 15 % and service fee 0 approved (D-09). **v1.2.0: fare and fee values reopened as Q-19** and marked [PLACEHOLDER] (D-16). |
| Q-05 | Cargo insurance / maximum declared value | No insurance product at MVP. Declared cargo value is optional; **maximum declared value 200,000 ETB [BASELINE]**; goods of higher value, cash, jewellery and precious metals are not accepted. Liability cap and claims process defined in Terms of Service (drafted by counsel, ACT-02). Partner insurance evaluated R3. |
| Q-07 | Electronic national-ID (Fayda) verification | MVP uses **manual verification** (DOC-25 §4) with duplicate checks. Fayda integration evaluated in R2 through the reserved `IdentityVerificationProvider` port. |
| Q-08 | Hosting provider | Approach decided (D-03). RFP criteria: in-country location, two physically separate sites, Kubernetes (managed or VMs for k3s), S3-compatible storage, ISO/IEC 27001 certification, 99.9 % SLA, 24/7 NOC. Provider selected in Phase 1 (ACT-03); architecture is provider-independent. |
| Q-09 | Support channels and hours | **In-app tickets + phone hotline**, 06:00–22:00 EAT daily; **24/7** SOS escalation and engineering on-call. Telegram channel for announcements only (no personal data). |
| Q-10 | Prohibited goods | Final MVP list: explosives & fireworks; flammable liquids/gases and fuel in non-approved containers; toxic, corrosive or radioactive materials; weapons, ammunition and parts; illegal drugs and controlled substances; live animals; human remains; cash, jewellery, precious metals; stolen, counterfeit or contraband goods; goods needing refrigeration; any item exceeding the vehicle's legal load. Shown in app (cargo categories with `is_prohibited`) and Terms. |
| Q-11 | Data retention | Baseline retention in DOC-04 §5.3 adopted (financial 10 y, raw GPS 180 d, driver documents engagement + 2 y, OTP 30 d, logs 90 d / security 1 y, tickets 3 y). Implemented as configurable purge jobs; counsel confirms periods against PDPP and tax law before pilot (ACT-02). |
| Q-12 | Police clearance / background checks | Document type `POLICE_CLEARANCE` supported and **optional** at MVP; made mandatory by configuration if counsel or regulator requires it. |
| Q-13 | Brand | "Telalaki" and the DOC-14 colour palette are approved. Native-speaker marketing review of the name and Amharic strings is part of the translation task (ACT-04). |
| Q-14 | Ethiopian calendar display | Gregorian dates with Amharic month names at MVP; optional Ethiopian-calendar display for Amharic users in R2 (formatting layer only; storage stays UTC). |
| Q-15 | Masked calling | Native dialer at MVP; masked calling / in-app calling evaluated in R2 subject to provider availability. |
| Q-16 | SMS sender ID | Register sender ID **"TELALAKI"** with the SMS provider (ACT-05). |

### 4.2 Open — external confirmation required (launch gate, not a development blocker)
These cannot be decided by the project team because they depend on Ethiopian law, tax rules or third-party contracts. Development proceeds on the stated working position; each must be closed before the **pilot launch gate** (DOC-21 Phase 8).

| ID | Question | Working position for development | Owner | Gate |
|---|---|---|---|---|
| Q-01 | Legal entity and trade-licence category for an app-based freight intermediary | Telalaki operates as a technology/marketplace company (A-04); licence fields and documents are configurable | Legal counsel | Before pilot |
| Q-02 | Whether drivers need a freight transport operator licence (Road Transport Proclamation No. 1274/2022 and directives; Addis Ababa Transport Bureau) | Document type `OPERATOR_LICENCE` exists and can be made mandatory by configuration; vehicle categories carry `required_licence_classes` | Legal counsel | Before pilot |
| Q-04 | VAT base (full fare vs platform fee), invoicing and withholding on driver payouts (VAT Proclamation No. 1341/2024) | Tax engine configurable (`tax.vat_rate_bps`, `tax.vat_base`); default `PLATFORM_FEE_ONLY` at 0 until advice; receipts reserve TIN/VAT fields | Tax advisor | Before pilot |
| Q-06 | Merchant agreements and fees (Chapa, later telebirr) | Integrate against Chapa test mode; fee amounts configured when contracted | Finance | Phase 6 |
| Q-17 | May privately registered passenger cars, SUVs and station wagons carry goods for payment through a platform? Which plate type, licence or operator permit applies? | SEDAN and SUV_WAGON are built; activation per city is a configuration switch kept off in production until counsel confirms (A-19) | Legal counsel | Before pilot |
| Q-18 | Is motorcycle delivery permitted in Addis Ababa, and under which conditions (areas, hours, permits)? City authorities have reportedly restricted motorcycle use in recent years — **to be verified**. | MOTORCYCLE is built but inactive until confirmed; SEDAN serves express jobs meanwhile | Legal counsel | Before pilot |

### 4.3 Open — Owner and operations input required before the pilot (not development blockers)
| ID | Question | Working position for development | Owner | Gate |
|---|---|---|---|---|
| Q-19 | Real pilot prices for every vehicle category, service type, handling fee, helper fee, floor-carry fee and waiting rate (supersedes the Q-03 fare resolution) | [PLACEHOLDER] values in DOC-16 §15; the production guard (D-16) prevents their use in production | Project Owner + Finance (ACT-06) | Before pilot |
| Q-20 | Field-measured cargo space (L×W×H), practical load limit and piece limits of the most common vehicle models per category in Addis Ababa | [PLACEHOLDER] capacities in DOC-09 §12 | Operations (ACT-07) | Before pilot |

## 5. Action items
| ID | Action | Owner | Due |
|---|---|---|---|
| ACT-01 | Register company name/trademark "Telalaki", domains `telalaki.et` and `telalaki.com`, Google Play developer account | Sponsor | Phase 1 |
| ACT-02 | Engage Ethiopian legal counsel and tax advisor: Q-01, Q-02, Q-04, retention periods, Terms of Service, Privacy Notice, DPIA | Sponsor | Phase 1 start |
| ACT-03 | Hosting RFP per D-03 criteria and contract | DevOps + Sponsor | Phase 1 |
| ACT-04 | Professional English↔Amharic translation and native review | UX | Phases 3–5 |
| ACT-05 | Contracts: Chapa merchant, AfroMessage (+ secondary SMS), Google Maps billing with budget alerts, sender ID | Finance | Phase 1–6 |
| ACT-06 | Market price survey per vehicle category and service type (closes Q-19); Owner approves pilot prices, entered as a non-placeholder rule set through Admin | Product Manager / Project Owner | Phase 1 |
| ACT-07 | Measure cargo space and practical load of common vehicle models per category in Addis Ababa (closes Q-20) | Operations | Phase 1 |
| ACT-08 | Legal opinion on passenger cars carrying goods (Q-17) and motorcycle delivery in Addis Ababa (Q-18); add to the ACT-02 engagement | Sponsor / Legal counsel | Phase 1 |
