# DOC-01 — Project Charter and Business Overview

| Field | Value |
|---|---|
| Document ID | DOC-01 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Product Manager |
| Approvers | Project Sponsor, Solution Architect |

## Table of contents
1. Purpose · 2. Background · 3. Vision and mission · 4. Objectives · 5. Scope · 6. Stakeholders · 7. Deliverables · 8. Milestones · 9. Constraints · 10. Success criteria · 11. Governance · 12. Assumptions and open items · 13. Approval

## 1. Purpose
This charter authorises the Telalaki project, defines its scope and objectives, and is the entry point to the documentation package (see `docs/INDEX.md`).

> **Name change.** The project was originally specified as "DRY-Cargo". It is now named **Telalaki** (ተላላኪ). All documents, package identifiers and domains use the new name. See A-01, Q-13.

## 2. Background
In Ethiopian cities, sending goods typically relies on personal contacts, street-side brokers, informal vehicle parks and phone calls. This applies to a document across town, a supermarket order to a hotel, a sofa from a furniture shop to a home, or stock between shops. Prices are negotiated ad hoc, vehicle suitability is unknown in advance, and there is no tracking or proof of delivery. Shops and other businesses have no simple, reliable way to deliver to their customers. **[CONFIRMED]** The brief positions Telalaki as an "Uber-like" experience for goods.

> **Scope (D-13, v1.2.0).** Telalaki is an on-demand, **multi-vehicle goods delivery and transportation marketplace**. It serves individuals and businesses (supermarkets, retail shops, furniture stores, hotels and other merchants), for goods from a single document to furniture and household items. Vehicles range from motorcycles and ordinary passenger cars (when the goods fit safely inside) to SUVs/station wagons, cargo three-wheelers, pickups and, later, trucks. **Telalaki is not a passenger ride-hailing platform.**

## 3. Vision and mission
- **Vision:** Make moving any goods in Ethiopia, from a document to a sofa, as simple, transparent and trusted as tapping a button.
- **Mission:** Connect people and businesses with the right vehicle to move their goods from any pickup location to any destination, with upfront prices, live tracking, digital proof of delivery and flexible payment.

## 4. Business objectives **[CONFIRMED]**
| ID | Objective | Measurable target (pilot, 6 months after launch) **[PROPOSED]** |
|---|---|---|
| OBJ-1 | Simplify sending goods with the right vehicle | Median booking creation time < 3 min (express < 2 min) |
| OBJ-2 | Connect customers with available drivers | Match rate ≥ 80 % of requests in service area |
| OBJ-3 | Real-time tracking | ≥ 95 % of active trips with location update ≤ 30 s old |
| OBJ-4 | Transparent pricing | ≥ 90 % of trips charged exactly the upfront price |
| OBJ-5 | Digital and cash payments | ≥ 30 % of trips paid digitally |
| OBJ-6 | Trust through verification | 100 % of active drivers verified; average rating ≥ 4.5 |
| OBJ-7 | Efficient administration | Driver application decision ≤ 48 h |
| OBJ-8 | Sustainable revenue | Contribution margin positive per completed trip |
| OBJ-9 | Scalability | Architecture supports 10× pilot volume without redesign (DOC-06) |

## 5. Scope
### 5.1 In scope
1. **Customer Mobile App** (Android first, iOS-ready) — DOC-11.
2. **Driver Mobile App** (Android first, iOS-ready) — DOC-12.
3. **Admin Web Portal** — DOC-13.
4. **Backend platform & APIs** (REST + WebSocket) — DOC-07, DOC-10.
5. **Database** (PostgreSQL + PostGIS) — DOC-09.
6. **Integrations**: maps, payments, SMS/OTP, push, email, object storage, monitoring — DOC-17.
7. Infrastructure, CI/CD, monitoring, backup/DR — DOC-20, DOC-26.
8. Operational manuals and user manuals — DOC-23…DOC-25.

### 5.2 Out of scope for MVP (see DOC-28)
**Passenger transport of any kind (permanently out of scope)**, scheduled and multi-stop bookings, merchant accounts (R1.2) and merchant API (R2), corporate accounts and invoicing (R3), fleet-owner portal, cargo insurance product, refrigerated/hazardous cargo, full household moves needing trucks (trucks are built but activated later), intercity/long-haul freight, bidding/negotiation, in-app chat (MVP uses phone call), public website beyond a landing page.

### 5.3 Service types and vehicles at MVP (D-14, D-17)
Service types: express delivery, shopping delivery, shop to customer, furniture, appliances, selected household items, business-to-business and other eligible goods. Pilot vehicle categories: motorcycle (legal gate Q-18), sedan and SUV/station wagon (legal gate Q-17), cargo three-wheeler and pickup. Small and medium trucks are built and activated by configuration later; large commercial vehicles are a future expansion.

## 6. Stakeholders
| Stakeholder | Interest | Involvement |
|---|---|---|
| Project Sponsor / Founders | Business success, funding | Approves D-xx, phase gates |
| Customers (individuals, SMEs) | Fast, fair, safe delivery of goods | Pilot users, UAT |
| Merchants (supermarkets, retail shops, furniture stores, hotels) | Reliable delivery to their customers, order references, history and reports | Pilot users via customer accounts; merchant accounts R1.2 (D-18) |
| Drivers / owner-operators | Income, fair commission, quick payouts | Pilot users, UAT |
| Operations & support staff | Efficient tools | Admin users, UAT |
| Finance | Correct money flows, reconciliation | Approves pricing/commission |
| Legal / compliance advisor | Regulatory compliance | Closes Q-01, Q-02, Q-04; confirms retention periods (Q-11) |
| Payment providers (Chapa, telebirr, M-PESA) | Merchant compliance | Integration partners |
| Regulators (Ministry of Transport and Logistics, Addis Ababa Transport Bureau, Ethiopian Communications Authority, National Bank of Ethiopia, Ministry of Revenues) | Compliance | Consulted via Legal |
| Delivery team | Clear requirements | Implements |

## 7. Deliverables
The 28 documents DOC-01…DOC-28 and supporting artefacts listed in `docs/INDEX.md`, followed by the software deliverables defined in DOC-21.

## 8. High-level milestones **[PROPOSED]** (details in DOC-21)
| Milestone | Target (weeks from kick-off) |
|---|---|
| M1 Requirements & architecture sign-off | W4 |
| M2 Backend core APIs (auth, users, drivers, vehicles, booking, pricing) | W12 |
| M3 Customer & driver apps feature-complete (sandbox payments) | W20 |
| M4 Admin portal feature-complete | W22 |
| M5 Integrations live in staging; security test passed | W26 |
| M6 Pilot launch (Addis Ababa, limited users) | W28 |
| M7 Public launch | W34–W36 |

## 9. Constraints
- **Regulatory:** Personal Data Protection Proclamation No. 1321/2024 (in force 24 July 2024, enforced by the Ethiopian Communications Authority) including data-localisation obligations; road-transport licensing; payment regulation by the National Bank of Ethiopia; VAT Proclamation No. 1341/2024. See DOC-18 §11.
- **Technical:** Intermittent mobile connectivity; weak street-address coverage (pin + landmark addressing required); low-to-mid range Android devices.
- **Commercial:** Payment provider fees and settlement times not yet contracted (Q-06).
- **Organisational:** Team size (A-16).

## 10. Success criteria
1. All three applications operate end-to-end against one backend in production.
2. Pilot KPIs in §4 measured on the Admin dashboard.
3. Zero critical/high open security findings at launch (DOC-18, DOC-19).
4. Legal sign-off on all [OPEN] regulatory items marked "Before pilot".

## 11. Governance
- **Phase gates** at the end of each phase (DOC-21) with sign-off by Sponsor, PM and Architect.
- **Change control:** Changes to scope, price model or architecture are raised as a change request, assessed for impact, and recorded as a new ADR or D-xx.
- **Document control:** Semantic versioning per document; status values: Draft → In review → Approved → Superseded. Documents live in Git; changes via pull request with one technical and one business reviewer.

## 12. Assumptions and open items
See `ASSUMPTIONS-DECISIONS-OPEN-QUESTIONS.md` (A-01…A-21; D-01…D-18 approved; Q-01…Q-16 resolved except the external confirmations Q-01, Q-02, Q-04, Q-06).

## 13. Approval
| Role | Decision | Date |
|---|---|---|
| Project Sponsor | Approved the documentation package and delegated decisions D-01…D-12 and the resolution of internal questions to the documentation team, to be made according to recognised standards | 2026-12-05 |
| Documentation team (Solution Architect, Product Manager) | Decisions D-01…D-18 approved (D-13…D-18 via CR-001); Q-03, Q-05, Q-07…Q-16 resolved (REG-01 §3–§4) | 2026-12-05 |

Signature table for the company's formal records:

| Role | Name | Signature | Date |
|---|---|---|---|
| Project Sponsor | | | |
| Product Manager | | | |
| Solution Architect | | | |
