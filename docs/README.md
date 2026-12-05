# Telalaki — Documentation Package

**Telalaki** (ተላላኪ) is an on-demand, **multi-vehicle goods delivery and transportation marketplace** for Ethiopia. It connects individuals and businesses (supermarkets, retail shops, furniture stores, hotels and other merchants) with verified drivers whose vehicle fits the goods: motorcycles, passenger cars, SUVs/station wagons, cargo three-wheelers, pickups and, later, trucks. Customers move anything from a single document to furniture, get an upfront price, track the delivery live, confirm it digitally and pay by cash or local digital methods. Operations, finance and support run from a central admin portal.

> **Telalaki connects people and businesses with the right vehicle to move their goods from any pickup location to any destination.** It is a goods platform. It is **not** a passenger ride-hailing service.

> This project was originally specified as **"DRY-Cargo"** and has been renamed **Telalaki**. All documents use the new name. Brand and domain checks: A-01, Q-13.

| Package version | 1.2.0 |
|---|---|
| Date | 2026-12-05 |
| Status | **Approved — development baseline** (decisions D-01…D-18 approved 2026-12-05; v1.2.0 implements change request [CR-001](change-requests/CR-001-multi-vehicle-goods-marketplace.md)) |
| Single source of truth | This `docs/` directory (Git). Changes by pull request only. |

## 1. What is in the platform
| Component | Technology (proposed, D-01) | Spec |
|---|---|---|
| Customer Mobile App "Telalaki" | Flutter (Android first) | DOC-11 |
| Driver Mobile App "Telalaki Driver" | Flutter (Android first) | DOC-12 |
| Admin Web Portal "Telalaki Admin" | Next.js + TypeScript (BFF) | DOC-13 |
| Public web (landing + receiver tracking page) | Next.js | DOC-11 §10 |
| Backend | Python FastAPI modular monolith — api, realtime (WebSocket), worker, scheduler | DOC-07, DOC-10 |
| Data | PostgreSQL 16 + PostGIS, Redis 7, S3-compatible storage | DOC-09 |
| Integrations | Google Maps Platform, Chapa (telebirr/CBE Birr/cards), direct telebirr (Phase 2), AfroMessage SMS, FCM, email | DOC-17 |
| Infrastructure | Docker + Kubernetes (Helm), in-country hosting by default, GitHub Actions, Prometheus/Grafana/Loki, self-hosted Sentry-compatible error tracking | DOC-20, DOC-26 |

## 2. Architecture at a glance
```mermaid
flowchart LR
    CA[Customer App] & DA[Driver App] -->|REST + WebSocket| API[(Telalaki Backend<br/>modular monolith)]
    AW[Admin Portal] -->|BFF| API
    PW[Tracking page] --> API
    API --> PG[(PostgreSQL + PostGIS)]
    API --> RD[(Redis)]
    API --> S3[(Object storage)]
    API --> EXT[Maps · Chapa/telebirr · SMS · FCM · Email]
```
Full diagrams: [`diagrams/`](diagrams/README.md).

## 3. How to read this package
| If you are… | Start with |
|---|---|
| Sponsor / business | DOC-01 → DOC-02 → DOC-27 → DOC-28 → REG-01 (decisions & open questions) |
| Product / design | DOC-03 → DOC-05 → DOC-15 → DOC-14 → DOC-11/12/13 |
| Backend developer | DOC-07 → DOC-08 → DOC-09 (+ `schema.sql`) → DOC-10 (+ inventory) → DOC-15 → DOC-16 → DOC-17 |
| Mobile developer | DOC-11/12 → DOC-14 → DOC-10 → DOC-15 |
| Admin web developer | DOC-13 → DOC-14 → DOC-18 §4 → DOC-10 |
| QA | DOC-19 + test plans → RTM |
| DevOps / security | DOC-20 → DOC-26 → DOC-18 → DOC-23 |
| Operations staff | DOC-25 → DOC-23 → DOC-24 |

Complete list: [`INDEX.md`](INDEX.md). Terms: [`GLOSSARY.md`](GLOSSARY.md).

## 4. Labelling convention
Every document uses: **[CONFIRMED]** (from the brief or verified public source), **[PROPOSED]**, **[ASSUMPTION]** (A-xx), **[OPEN]** (Q-xx), **[DECISION]** (D-xx, all approved), **[BASELINE]** (approved launch values, editable as data in Admin), **[PLACEHOLDER — NOT FOR PRODUCTION]** (development/test values that must be replaced before the pilot; blocked in production by the system, D-16). Register: [`01-project-overview/ASSUMPTIONS-DECISIONS-OPEN-QUESTIONS.md`](01-project-overview/ASSUMPTIONS-DECISIONS-OPEN-QUESTIONS.md).

## 5. Key assumptions (summary)
Addis Ababa pilot · Android first · on-demand single pickup/drop-off with one or more items · service types from express documents to furniture · pilot vehicles: motorcycle, sedan, SUV/wagon, cargo three-wheeler, pickup (trucks later) · Telalaki is an intermediary, not a carrier · pay after delivery (cash or Chapa) · 15 % commission · all prices are placeholders until the Owner approves pilot prices · in-country hosting for data-protection compliance · English + Amharic.

## 6. Approved decisions (2026-12-05)
All decisions D-01…D-18 are **approved**: stack (D-01), modular monolith (D-02), in-country hosting (D-03), Chapa first then direct telebirr (D-04), upfront pricing (D-05), pay after delivery (D-06), cash wallet limits (D-07), matching policy (D-08), 15 % commission (D-09, fares amended by D-16), Android first (D-10), delivery-code proof of delivery (D-11), weekly payouts (D-12), multi-vehicle goods marketplace scope (D-13), service types and multi-item goods (D-14), goods-to-vehicle fit rules (D-15), placeholder pricing control (D-16), pilot vehicle categories and helpers in MVP (D-17), merchant phasing (D-18). **Development can start.** Change log: [`CHANGELOG.md`](CHANGELOG.md).

## 7. External confirmations required before the pilot launch (not development blockers)
Q-01/Q-02 licensing of platform and drivers (legal counsel) · Q-04 VAT and withholding (tax advisor) · Q-06 payment-provider contracts and fees (finance) · Q-17 passenger cars carrying goods and Q-18 motorcycle delivery in Addis Ababa (legal counsel) · Q-19 real pilot prices (Project Owner) · Q-20 measured vehicle cargo space (operations). Each has a working position built into the system as configuration (REG-01 §4.2–§4.3).

## 8. Document conventions
- Header table with Document ID, Version (SemVer), Date, Status, Owner.
- Diagrams in Mermaid (render on GitHub).
- Money in ETB, stored as santim; times UTC stored, EAT displayed.
- Requirement IDs: BR-xx, FR-<AREA>-xx, NFR-<AREA>-xx; screens CS/DS/AS/PW-xx; APIs API-xxx; tests TC-<AREA>-xxx; risks R-<AREA>-xx.
- Traceability is generated: `python3 14-project-management/tools/generate_rtm.py` (fails if a requirement has no API, screen or test).

## 9. Consistency review (performed for v1.0.0, repeated for v1.2.0)
| Check | Result |
|---|---|
| Every FR has API, screen and test (or documented N/A) | ✓ 120/120 (RTM, v1.2.0; v1.0.0: 112/112) |
| Reference DDL executes on PostgreSQL 16 (geo types validated separately with PostGIS at Phase 2 start) | v1.0.0: ✓ executed, 66 tables. v1.2.0: parsed with the PostgreSQL 16 parser (pglast), 72 tables + partitions, no forward references; **execution on PostgreSQL 16 + PostGIS pending** (Milestone 1 acceptance) |
| Tables named in DOC-07 module ownership exist in `schema.sql` | ✓ |
| Admin permissions in API inventory match RBAC matrix (DOC-18 §4) | ✓ |
| Trip statuses identical in DOC-09, DOC-10, DOC-15, DOC-11/12 | ✓ 13 statuses |
| Internal links resolve | ✓ (checked by script) |
| All Mermaid diagrams parse (Mermaid 11) | ✓ 27/27 |
| No unverified third-party capability stated as fact | ✓ marked [TO VERIFY] in DOC-17 |
