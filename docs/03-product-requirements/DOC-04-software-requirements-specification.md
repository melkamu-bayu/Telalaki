# DOC-04 — Software Requirements Specification (SRS)

| Field | Value |
|---|---|
| Document ID | DOC-04 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Solution Architect / Business Analyst |
| Standard | Structure adapted from ISO/IEC/IEEE 29148 |

## Table of contents
1. Introduction · 2. Overall description · 3. External interface requirements · 4. System features (reference) · 5. Data requirements · 6. Non-functional requirements (reference) · 7. Constraints · 8. Verification approach

## 1. Introduction
### 1.1 Purpose
Defines the software system Telalaki at a level that allows design, implementation and verification. Functional requirements are enumerated in **DOC-05**, non-functional in **DOC-06**; this SRS ties them to system boundaries, interfaces and data.

### 1.2 Scope
Software products: Customer App, Driver App, Admin Portal, Backend Platform (API, Realtime gateway, Worker, Scheduler), Public tracking page, Database. Infrastructure is specified in DOC-20.

### 1.3 Definitions
See `docs/GLOSSARY.md`.

## 2. Overall description
### 2.1 Product perspective
Telalaki is a new, self-contained system integrating with external services. See `diagrams/system-context.md`.

### 2.2 User classes
| Class | Interface | Frequency | Technical skill |
|---|---|---|---|
| Customer (individual or business, e.g. supermarket, shop, furniture store, hotel) | Customer App, SMS, public tracking page | Occasional to daily | Low–medium |
| Receiver | SMS, public tracking page | Per trip | Low |
| Driver | Driver App | Daily, hours online | Low–medium; Amharic-preferring |
| Admin staff (7 roles) | Admin Portal | Daily | Medium |

### 2.3 Operating environment
| Component | Environment |
|---|---|
| Mobile apps | Android 8.0 (API 26)+; iOS 15+ (post-MVP); screen 4.7"–6.9"; 2 GB RAM minimum target |
| Admin portal | Latest 2 versions of Chrome, Edge, Firefox, Safari; ≥ 1280 px desktop primary; tablet usable |
| Backend | Linux containers (Docker), Python 3.12, PostgreSQL 16 + PostGIS 3.4, Redis 7 |

### 2.4 Design and implementation constraints
- Modular monolith (ADR-001); REST JSON + WebSocket (ADR-004).
- All money as integer santim; all timestamps stored UTC (`timestamptz`), displayed in `Africa/Addis_Ababa`.
- Data residency per D-03.
- Third-party SDKs in mobile apps limited to: Google Maps, Firebase Cloud Messaging, Firebase Crashlytics **or** Sentry (choose one, ADR-010), payment SDKs where required.

### 2.5 Assumptions and dependencies
A-01…A-21 in REG-01; scope and goods-to-vehicle matching per D-13…D-18 (CR-001).

## 3. External interface requirements
### 3.1 User interfaces
DOC-11 (customer), DOC-12 (driver), DOC-13 (admin), DOC-14 (design system).

### 3.2 Software interfaces
| Interface | Direction | Protocol | Spec |
|---|---|---|---|
| Telalaki REST API v1 | Apps → Backend | HTTPS/JSON | DOC-10 |
| Telalaki Realtime | Apps ↔ Backend | WSS (JSON messages) | DOC-10 §11 |
| Google Maps Platform (Places, Geocoding, Routes, Maps SDK/JS) | Apps/Backend → Google | HTTPS | DOC-17 §2 |
| Chapa | Backend ↔ Chapa | HTTPS + webhooks | DOC-17 §4 |
| telebirr (Phase 2) | Backend/App ↔ Ethio telecom | HTTPS H5/In-App SDK | DOC-17 §4 |
| SMS provider (AfroMessage primary) | Backend → provider | HTTPS | DOC-17 §5 |
| FCM | Backend → Google | HTTPS (HTTP v1 API) | DOC-17 §6 |
| Email provider | Backend → provider | HTTPS/SMTP | DOC-17 §7 |
| Object storage | Backend/Apps (pre-signed) | S3-compatible API | DOC-17 §8 |

### 3.3 Hardware interfaces
GPS/GNSS, camera, phone dialer, network state, (optional) biometrics for app unlock.

### 3.4 Communications interfaces
TLS 1.2+ (TLS 1.3 preferred) everywhere; HSTS on web; certificate pinning in mobile apps is **not** used at MVP (operational risk) — instead strict TLS validation (DOC-18 §6).

## 4. System features
Feature-to-requirement mapping is maintained in DOC-03 §4 and the RTM. Each feature's stimulus/response behaviour is specified in DOC-15 workflows.

## 5. Data requirements
### 5.1 Logical data model
DOC-09 and `diagrams/database-erd.md`.

### 5.2 Data classification
| Class | Examples | Controls |
|---|---|---|
| Restricted | ID/licence images, payout account numbers, OTP hashes, tokens | Encrypted at rest + field-level encryption for account numbers; access via RBAC + audit |
| Confidential | Names, phones, precise GPS history, addresses, payments | Encrypted at rest; RBAC; masked in lists |
| Internal | Pricing rules (incl. placeholder status), fit matrix, aggregated reports | RBAC |
| Public | Vehicle category and service type names, capacity guides, public tracking page data (plate, approximate ETA) | — |

Customer order references (FR-CUS-33) are Confidential: a business's order number can identify its customer.

### 5.3 Retention [DECISION Q-11 — baseline adopted; legal confirmation of periods before pilot]
| Data | Retention |
|---|---|
| Trip records & financial ledger | 10 years (assumed commercial/tax record keeping — legal to confirm) |
| Raw GPS points | 180 days, then down-sampled track kept with trip |
| Driver documents | Duration of engagement + 2 years |
| OTP records | 30 days |
| Application logs | 90 days (security logs 1 year) |
| Support tickets | 3 years |

## 6. Non-functional requirements
DOC-06.

## 7. Constraints summary
Regulatory (DOC-18 §11), budget, team, connectivity, address quality.

## 8. Verification approach
| Requirement type | Verification method |
|---|---|
| FR | Automated tests (unit/integration/API/E2E) + UAT (DOC-19) |
| NFR performance | Load tests with k6 (DOC-19 §8) |
| Security | SAST, DAST, dependency scanning, penetration test (DOC-18, DOC-19) |
| Usability | Moderated usability tests with 5+ users per persona in Amharic and English |
| Compliance | Legal review checklist (DOC-18 §11) |
