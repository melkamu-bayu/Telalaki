# Telalaki — Assumptions, Decisions and Open Questions Register

| Field | Value |
|---|---|
| Document ID | REG-01 |
| Version | 1.0.0 |
| Date | 2026-12-05 |
| Status | Living document — reviewed at every phase gate |
| Owner | Product Manager (business items), Solution Architect (technical items) |

This register is the **single place** where assumptions (A-xx), decisions requiring approval (D-xx) and open questions (Q-xx) are recorded. Every other document references these IDs instead of restating them.

## 1. Labelling convention (used in all documents)

| Label | Meaning |
|---|---|
| **[CONFIRMED]** | Stated in the original project brief (Master Project Assignment) or verified against a primary/public source cited in the document. |
| **[PROPOSED]** | Recommended solution by the documentation team. Becomes binding once the related D-xx is approved. |
| **[ASSUMPTION]** | Believed true but not yet validated. Tracked as A-xx. |
| **[OPEN]** | Unresolved question; tracked as Q-xx with an owner and a needed-by phase. |
| **[DECISION]** | Requires formal approval by the sponsor; tracked as D-xx. |
| **[PLACEHOLDER]** | A numeric value (price, fee, limit) used only so that the system can be built and tested. It is **not** a business recommendation and must be replaced by an approved value through Admin → Pricing/Configuration. |

## 2. Assumptions

| ID | Assumption | Impact if false | Validation owner | Validate by |
|---|---|---|---|---|
| A-01 | The product name is **Telalaki** (Amharic ተላላኪ). The brand was renamed from "DRY-Cargo". Trademark, company registration and domain availability (`telalaki.et`, `telalaki.com`) are not yet verified. | Rebranding of apps, domains, package IDs | Sponsor / Legal | Phase 1 |
| A-02 | The pilot launches in **Addis Ababa** only; other Ethiopian cities follow after pilot KPIs are met. | Service-area config, ops staffing | Product Manager | Phase 1 |
| A-03 | **Android first.** iOS builds are produced from the same Flutter code but published after MVP. | Store accounts, QA scope | Sponsor | Phase 1 |
| A-04 | Telalaki acts as a **technology intermediary** (marketplace) connecting customers with independent drivers/owner-operators; it is not itself the carrier. | Licensing, liability, tax, insurance | Legal | Before pilot |
| A-05 | MVP supports **on-demand bookings with one pickup and one drop-off**. Scheduled bookings and multi-stop trips are post-MVP. | Booking model, pricing | Product Manager | Phase 1 |
| A-06 | Single currency **ETB**; all amounts stored as integer **santim** (1 ETB = 100 santim). | Multi-currency later requires currency column (already designed) | Architect | — |
| A-07 | Digital payments for a trip are collected **after delivery** (no card/wallet pre-authorisation is assumed to be available from local providers). Cash is collected by the driver at delivery. | Payment flow, credit risk | Finance / Architect | Phase 6 |
| A-08 | Revenue = **percentage commission** on the trip fare plus optional fixed service fee. Default commission **15 % [PLACEHOLDER]**. | Financial model | Sponsor / Finance | Phase 1 |
| A-09 | Customers are individuals and small businesses. Corporate accounts with credit terms/invoicing are post-MVP. | Billing module | Product Manager | Phase 1 |
| A-10 | Admin web is used by internal staff only; MVP admin UI language is English, built i18n-ready. Customer and driver apps ship in **English and Amharic**. | Translation budget | Product Manager | Phase 1 |
| A-11 | Drivers use Android smartphones (Android 8.0+, GPS, camera, mobile data). Connectivity is intermittent outside the city centre. | Offline design of driver app | Mobile Architect | Phase 1 field test |
| A-12 | One driver operates **one active vehicle** at a time. Vehicle owner may differ from the driver. Fleet-owner accounts managing several drivers are post-MVP. | Data model already supports owner ≠ driver | Product Manager | Phase 1 |
| A-13 | Loading/unloading **helpers** can be requested and are supplied by the driver; priced per helper. | Pricing | Operations | Phase 1 |
| A-14 | Telalaki does **not** insure cargo at MVP; liability limits are defined in Terms of Service. | Claims handling | Legal | Before pilot |
| A-15 | Personal data of Ethiopian users must be stored in Ethiopia unless cross-border transfer is legally permitted (see DOC-18 §11). Default hosting plan is therefore **in-country**. | Hosting choice, cost | Legal / Architect | Phase 1 |
| A-16 | Development team of 8–11 people (see DOC-21). | Timeline | Sponsor | Phase 1 |
| A-17 | The **receiver** at the drop-off may be a different person than the customer; the receiver has a phone number that can receive SMS. | POD flow | Product Manager | Phase 1 |
| A-18 | Customers and drivers identify by **Ethiopian mobile number** (Ethio telecom `+2519…` or Safaricom Ethiopia `+2517…`). | Validation rules | Architect | Phase 1 |

## 3. Decisions requiring approval

| ID | Decision (proposed) | Rationale reference | Status |
|---|---|---|---|
| D-01 | Technology stack: Flutter (mobile), Next.js + TypeScript (admin), Python FastAPI (backend), PostgreSQL + PostGIS, Redis, Celery. | DOC-07, ADR-001…ADR-006 | Pending |
| D-02 | Architecture style: **modular monolith** deployed as 4 process types (api, realtime, worker, scheduler). | ADR-001 | Pending |
| D-03 | Hosting: **in-country data centre / cloud** as default; international cloud only with written legal approval. | ADR-008, DOC-18 | Pending |
| D-04 | Payment integration: **Chapa** (licensed payment gateway aggregating telebirr, CBE Birr, cards, etc.) at MVP; **direct telebirr** integration as Phase 2 to reduce fees. | DOC-17 §4 | Pending |
| D-05 | **Upfront (locked) pricing** with defined re-pricing exceptions. | DOC-16 §4 | Pending |
| D-06 | Digital payment **after delivery**; customers with an unpaid completed trip cannot create a new booking. | DOC-16 §8 | Pending |
| D-07 | Cash commission settlement through driver **wallet with negative-balance limit** (default −2,000 ETB [PLACEHOLDER]). | DOC-16 §9 | Pending |
| D-08 | Matching: sequential offers, 20 s offer timeout, expanding radius (3 → 6 → 10 km) [PLACEHOLDER values]. | DOC-15 §6 | Pending |
| D-09 | Commission rate and all fare parameters (see DOC-16 placeholders). | DOC-16 | Pending |
| D-10 | Android-first launch; iOS after MVP. | A-03 | Pending |
| D-11 | Proof of delivery = **receiver 4-digit delivery code** (primary) + photo (mandatory) + optional signature. | DOC-15 §11 | Pending |
| D-12 | Driver payouts **weekly** (and on request above a minimum balance) via Chapa transfer / bank transfer. | DOC-16 §10 | Pending |

## 4. Open questions

| ID | Question | Owner | Needed by |
|---|---|---|---|
| Q-01 | Which legal entity operates Telalaki, and what business/trade licence category applies to an app-based freight intermediary? | Legal | Phase 1 |
| Q-02 | Do individual owner-operator drivers need a **freight transport operator licence** from the Ministry of Transport and Logistics (Road Transport Proclamation No. 1274/2022 and its directives) or the Addis Ababa Transport Bureau, or can the platform onboard them as individuals? | Legal | Before pilot |
| Q-03 | Approved commission rate, service fee and all fare parameters. | Sponsor / Finance | Phase 2 |
| Q-04 | VAT treatment: is VAT charged on the whole fare, only on the platform commission, or on neither (depending on driver VAT registration)? Withholding-tax obligations on driver payouts? | Tax advisor | Phase 2 |
| Q-05 | Cargo insurance: partner insurer or none? Maximum declared cargo value accepted? | Sponsor / Legal | Before pilot |
| Q-06 | Merchant agreements: Chapa merchant account; telebirr merchant (developer portal) account; Safaricom M-PESA merchant. Fees and settlement times. | Finance | Phase 6 |
| Q-07 | Can driver identity be verified electronically against the **Fayda national ID** system? What access/approval is needed? Until then, verification is manual. | Legal / Architect | Phase 4 |
| Q-08 | Final hosting provider (in-country data centre vs international cloud with legal approval). | Sponsor / Legal / DevOps | Phase 1 |
| Q-09 | Customer support channels and hours (in-app chat, phone call centre, Telegram?). | Operations | Phase 5 |
| Q-10 | Prohibited and restricted goods list (final). | Legal / Operations | Phase 2 |
| Q-11 | Data-retention periods for GPS history, documents, chat/call metadata. | Legal | Phase 2 |
| Q-12 | Are driver police clearance / background checks required, and how are they obtained? | Legal / Operations | Phase 4 |
| Q-13 | Brand: confirm the meaning, connotation and Amharic spelling of "Telalaki" with native-speaker marketing review. | Marketing | Phase 1 |
| Q-14 | Should the apps display dates in the **Ethiopian calendar** when Amharic is selected? | Product Manager | Phase 1 (UX) |
| Q-15 | Is in-app masked calling required (number privacy between customer and driver), and which provider supports it in Ethiopia? | Product / Architect | Phase 6 |
| Q-16 | Will SMS sender ID "TELALAKI" be registered with the SMS provider/operators? | Operations | Phase 6 |
