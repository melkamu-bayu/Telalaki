# DOC-21 — Project Development Roadmap

| Field | Value |
|---|---|
| Document ID | DOC-21 |
| Version | 1.1.0 |
| Date | 2026-12-05 |
| Status | Approved — estimates ±30 % until Phase 1 completes |
| Owner | Product Manager / Delivery Lead |

## 1. Team (A-16) [PROPOSED]
| Role | FTE | Phases |
|---|---|---|
| Product Manager | 1 | All |
| Business Analyst | 0.5 | 1–5, 9 |
| Solution Architect / Tech Lead | 1 | All |
| Backend engineers (Python) | 2 (+1 from Phase 6) | 2–9 |
| Flutter engineers | 2 | 3–9 |
| Frontend engineer (Next.js) | 1 | 5–9 |
| UI/UX designer | 1 | 1, 3–5 (0.5 later) |
| QA / automation engineer | 1 (+1 manual from Phase 7) | 2–9 |
| DevOps engineer | 0.5 → 1 | 1, 6–9 |
| Security specialist | Consultant | 1, 7, 9 |
| Operations lead (business) | 1 | 5–9 |
| Legal / tax advisor | External | 1, 7–8 |

## 2. Timeline overview (weeks from kick-off)
```mermaid
gantt
    dateFormat YYYY-MM-DD
    axisFormat %d %b
    title Telalaki delivery plan (indicative; kick-off assumed 2027-01-04 = W0)
    section Foundation
    Phase 1 Foundation :p1, 2027-01-04, 28d
    section Build
    Phase 2 Backend core :p2, 2027-01-25, 84d
    Phase 3 Customer app :p3, 2027-03-01, 84d
    Phase 4 Driver app :p4, 2027-03-01, 91d
    Phase 5 Admin portal :p5, 2027-03-15, 84d
    Phase 6 Integrations :p6, 2027-03-29, 70d
    section Harden & launch
    Phase 7 Testing & security :p7, 2027-05-24, 49d
    Phase 8 Deployment & pilot :p8, 2027-07-05, 42d
    Phase 9 Launch & improvement :p9, 2027-08-16, 56d
```

## 3. Phases
### Phase 1 — Foundation (W0–W4)
| Item | Detail |
|---|---|
| Objectives | Validate requirements, approve architecture & decisions, design UX, set up engineering foundation |
| Deliverables | Approved DOC-01…DOC-28 (v1.x); decisions D-01…D-12 closed or scheduled; market price survey; competitor scan; Figma prototype (key flows en/am); monorepo skeleton; CI; dev environment; staging cluster plan; legal engagement started |
| Tasks | Stakeholder workshops; field research at vehicle parks/markets; device survey; external confirmations with counsel/tax advisor (REG-01 §4.2, ACT-02); hosting RFP (D-03, ACT-03); provider sandbox accounts (Chapa, AfroMessage, Google Maps, FCM); brand/domain registration (A-01) |
| Dependencies | Sponsor availability; legal advisor |
| Acceptance | Sign-off of architecture & MVP scope; prototype test NFR-USE targets met; CI green on skeleton |
| Risks | Regulatory uncertainty (R-LEG-01/02); scope creep |
| Effort | ≈ 28 person-weeks |
| Roles | PM, BA, Architect, UX, DevOps, Legal |

### Phase 2 — Backend core (W3–W15)
| Item | Detail |
|---|---|
| Objectives | Implement core modules and APIs |
| Deliverables | identity (OTP, JWT, sessions), customers, drivers & onboarding, fleet, catalog, pricing engine, bookings state machine, dispatch/matching, tracking (WS + Redis GEO), notifications (fake providers), media uploads, ledger core, admin auth/RBAC, audit, outbox; OpenAPI; seed data; driver simulator tool |
| Dependencies | Phase 1 decisions; DB design |
| Acceptance | API inventory endpoints for MVP implemented with tests; unit coverage ≥ 80 % domain; TC-API/TC-DB/TC-MCH P1 passing in CI |
| Risks | Matching complexity; concurrency bugs |
| Effort | ≈ 30 person-weeks |
| Roles | 2 Backend, Architect, QA |

### Phase 3 — Customer app (W8–W20)
Objectives: CS-01…CS-29 with en/am. Deliverables: shared `telalaki_core`/`telalaki_ui`, booking flow, tracking, payments (sandbox), history, support. Acceptance: TP-CUS P1 cases pass on reference devices; accessibility checks. Effort ≈ 22 person-weeks. Roles: 1–2 Flutter, UX, QA. Risks: map/places quality (R-TEC-03).

### Phase 4 — Driver app (W8–W21)
Objectives: DS-01…DS-31. Deliverables: onboarding with document capture, online/offline, offers, offline-first trip execution, background location, earnings/wallet/payouts. Acceptance: TP-DRV P1 cases pass incl. offline (TC-DRV-030) and battery tests. Effort ≈ 24 person-weeks. Risks: OEM background restrictions (R-TEC-02).

### Phase 5 — Admin portal (W10–W22)
Objectives: AS-01…AS-34. Deliverables: dashboard, live map, verification queue, trips, pricing with maker-checker, finance, configuration, reports, support, audit. Acceptance: TP-ADM P1 cases pass; RBAC tests 100 %. Effort ≈ 14 person-weeks. Roles: Frontend, Backend support, UX, QA.

### Phase 6 — Third-party integrations (W12–W22)
Objectives: replace fakes with real adapters. Deliverables: Google Maps (Places proxy, Routes, SDK keys), GPS hardening, Chapa payments/top-ups/transfers + webhooks + reconciliation, AfroMessage SMS + secondary provider, FCM, email, MinIO/S3 + ClamAV, monitoring stack. Acceptance: TC-PAY, TC-GPS P1 pass in staging with sandboxes; provider failure fallbacks demonstrated. Dependencies: merchant contracts (Q-06), sender ID (Q-16). Effort ≈ 16 person-weeks. Risks: provider onboarding delays (R-EXT-01).

### Phase 7 — Testing & security (W20–W27)
Objectives: system, E2E, performance, security assurance. Deliverables: full regression suite, load test report, pen-test report & fixes, ASVS/MASVS checklists, DPIA, UAT plan. Acceptance: DOC-19 exit criteria; DOC-18 §17. Effort ≈ 18 person-weeks. Roles: QA ×2, Security, all devs (fixes).

### Phase 8 — Deployment & pilot launch (W26–W32)
Objectives: production go-live for closed pilot in Addis Ababa. Deliverables: production infrastructure, DR tested, Play Store closed testing → production, 150–300 verified drivers onboarded, ops team trained (DOC-23, DOC-25), user manuals (DOC-24), support processes live, legal launch gate closed. Acceptance: pilot readiness review; DR drill passed; first 100 trips completed with no P1 defects. Effort ≈ 16 person-weeks (tech) + operations team. Risks: driver supply (R-BUS-01).

### Phase 9 — Production launch & continuous improvement (W32→)
Objectives: public launch, measure KPIs, iterate. Deliverables: R1.1 (helpers, promos, direct telebirr), performance tuning, analytics review cadence, roadmap R2. Acceptance: MVP exit criteria (DOC-28 §5). Effort: steady-state team.

## 4. Effort summary [ESTIMATE]
| Phase | Person-weeks |
|---|---|
| 1 Foundation | 28 |
| 2 Backend | 30 |
| 3 Customer app | 22 |
| 4 Driver app | 24 |
| 5 Admin | 14 |
| 6 Integrations | 16 |
| 7 Testing & security | 18 |
| 8 Pilot | 16 |
| **Total to pilot** | **≈ 168** (plus operations staff and external advisors) |

## 5. MVP definition
DOC-28 §2. Must-have features only in Phases 2–6; "S" items scheduled for R1.1 unless ahead of plan.

## 6. Governance cadence
2-week sprints; sprint review with demo on staging; monthly steering (Sponsor) with KPI/risk review; phase gates with checklists above; RTM updated each sprint.
