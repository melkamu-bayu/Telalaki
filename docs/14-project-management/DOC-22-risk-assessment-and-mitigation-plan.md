# DOC-22 — Risk Assessment and Mitigation Plan

| Field | Value |
|---|---|
| Document ID | DOC-22 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — living register, reviewed monthly at steering |
| Owner | Product Manager (business), Architect (technical) |

Scoring: Likelihood (L) and Impact (I) 1–5; Score = L × I; ≥ 15 Critical, 10–14 High, 5–9 Medium, < 5 Low.

| ID | Risk | L | I | Score | Mitigation | Contingency | Owner |
|---|---|---|---|---|---|---|---|
| R-LEG-01 | Platform or drivers require transport licences not yet identified (Q-01/Q-02) | 4 | 5 | 20 | Early legal opinion; engage Ministry of Transport and Logistics / Addis Ababa Transport Bureau; design for licence fields in data model (`OPERATOR_LICENCE` doc type) | Limit pilot to licensed operators/fleet partners | Sponsor/Legal |
| R-LEG-02 | Data localisation (PDPP 1321/2024) constrains hosting & SaaS tools | 4 | 4 | 16 | In-country hosting default (ADR-008); self-hosted monitoring; DPIA | Legal approval for specific transfers | Architect/Legal |
| R-LEG-03 | Tax treatment (VAT/withholding) unclear → wrong receipts/pricing | 3 | 4 | 12 | Tax advice before pilot; configurable tax engine | Adjust settings; corrective invoices | Finance |
| R-LEG-05 | Passenger cars/SUVs not permitted to carry goods for hire (Q-17, L13) | 3 | 3 | 9 | Categories inactive in production until legal answer; pilot relies on three-wheelers and pickups | Keep categories off; recruit cargo vehicles | Legal |
| R-LEG-06 | Motorcycle courier restrictions in Addis Ababa (Q-18, L14) | 3 | 3 | 9 | Category inactive in production until legal answer | Express via cars/three-wheelers only | Legal |
| R-LEG-04 | Holding driver balances interpreted as regulated payment activity | 2 | 5 | 10 | Provider-held funds, frequent payouts, legal review | Move to provider split-payments | Finance/Legal |
| R-BUS-01 | Insufficient driver supply at launch → low match rate | 4 | 5 | 20 | Supply-first onboarding campaign, incentives, vehicle-park desks | Manual dispatch, partner fleets | Ops |
| R-BUS-06 | Placeholder prices reach production or approved prices are not ready for pilot (Q-19) | 2 | 5 | 10 | Code-enforced guard (ADR-017, TC-PRC-006); price survey started in Phase 1 | Delay pilot of affected categories | PM/Finance |
| R-BUS-02 | Customers keep using brokers/negotiation | 3 | 4 | 12 | Fair baseline pricing from survey, promos, trust features | Price adjustments by category | PM |
| R-BUS-03 | Off-platform leakage (drivers & customers deal directly) | 4 | 3 | 12 | Number privacy roadmap, driver benefits (payouts, volume), ratings | Loyalty incentives | PM |
| R-BUS-04 | Cash commission not settled by drivers | 3 | 4 | 12 | Wallet blocking limit, digital nudges | Collections process; deactivate | Finance |
| R-BUS-05 | Price war by competitors | 3 | 3 | 9 | Differentiate on trust & reliability | Promotions budget | Sponsor |
| R-TEC-01 | Mobile connectivity issues break real-time flows | 4 | 4 | 16 | Offline-first driver app, push fallback, REST polling | Ops manual intervention | Mobile lead |
| R-TEC-02 | Android OEM battery optimisation kills background location | 4 | 4 | 16 | Foreground service, OEM guides, field tests on popular devices | Commercial geolocation plugin | Mobile lead |
| R-TEC-03 | Weak address/POI data in maps | 4 | 3 | 12 | Pin + landmark UX, saved places, reverse-geocode caching | OSM-based geocoder enrichment | UX/Backend |
| R-TEC-04 | Matching race conditions/double assignment | 2 | 5 | 10 | DB conditional updates, unique indexes, concurrency tests | Admin correction tools | Backend lead |
| R-TEC-05 | Ledger errors → wrong payouts | 2 | 5 | 10 | Double-entry, invariants, property tests, maker-checker, reconciliation | Hold payouts, corrective entries | Finance/Backend |
| R-TEC-06 | Google Maps costs exceed budget | 3 | 3 | 9 | Cost controls (DOC-17 §2), quotas, budget alerts | Switch geocoding/routing to OSM stack | Architect |
| R-TEC-07 | In-country hosting lacks managed services → ops burden | 3 | 3 | 9 | Kubernetes + proven OSS (Patroni, pgBackRest), DevOps hire | Managed partner contract | DevOps |
| R-EXT-01 | Payment/SMS provider onboarding delays | 3 | 4 | 12 | Start contracts in Phase 1; cash-only fallback; secondary SMS | Launch with cash + Chapa later | Finance |
| R-EXT-02 | Provider outage during operations | 3 | 3 | 9 | Fallbacks, circuit breakers, status banners | Manual processes | Ops |
| R-SEC-01 | Account takeover / OTP abuse / SMS pumping | 3 | 4 | 12 | DOC-18 §3, §9 controls | Incident playbook | Security |
| R-SEC-02 | Data breach of driver documents | 2 | 5 | 10 | Encryption, access control, audit, pen test | Breach response & notification | Security |
| R-SEC-03 | Fraudulent drivers / stolen goods | 2 | 5 | 10 | Verification, delivery code, photos, GPS, incident process | Police cooperation procedure | Ops |
| R-OPS-03 | Wrong vehicle dispatched (goods do not fit, damage) because declared sizes or vehicle space are inaccurate | 3 | 3 | 9 | Fit engine F1–F7, measured cargo space verified against photos, mandatory photos for large goods, item checklist at pickup | Driver may refuse (no penalty); re-dispatch; tune fill factor | Ops/Architect |
| R-OPS-01 | Support team overwhelmed at launch | 3 | 3 | 9 | Staffing plan, FAQs, canned responses, SLAs | Temporary staff | Ops |
| R-OPS-02 | Verification backlog delays driver activation | 3 | 3 | 9 | Queue SLA alerts, extra officers in launch month | Weekend shifts | Ops |
| R-PRJ-01 | Scope creep delays MVP | 4 | 3 | 12 | MVP scope (DOC-28), change control | Re-plan R1.1 | PM |
| R-PRJ-02 | Key-person dependency (architect/backend) | 3 | 4 | 12 | Documentation (this package), pair programming, code ownership rotation | Contract support | Delivery lead |
| R-PRJ-03 | Translation quality issues (Amharic) | 3 | 3 | 9 | Professional translators + native review | Hotfix strings | UX |

## Top risks (Critical) and response plan
1. **R-LEG-01** — legal opinion is a Phase 1 deliverable; pilot gate blocks launch until resolved.
2. **R-BUS-01** — driver onboarding starts in Phase 8 minus 6 weeks with a target of 150–300 verified drivers before customer marketing.
3. **R-LEG-02** — hosting decision D-03 in Phase 1; no personal data in tools outside approved locations.
4. **R-TEC-01/02** — field test of driver app on 6+ popular devices at Phase 4 mid-point.
