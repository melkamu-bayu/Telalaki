# DOC-06 — Non-Functional Requirements Specification

| Field | Value |
|---|---|
| Document ID | DOC-06 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Solution Architect |

Targets marked **[LT]** must be validated by load testing (DOC-19 §8) before launch. All targets are **[PROPOSED]** and sized for the pilot and the first 12 months.

## 1. Capacity planning baseline [ASSUMPTION]
| Dimension | Pilot (month 1–3) | Year 1 target | Design headroom |
|---|---|---|---|
| Registered customers | 5,000 | 100,000 | 1,000,000 |
| Registered drivers | 500 | 5,000 | 50,000 |
| Concurrently online drivers | 150 | 1,500 | 10,000 |
| Trips per day | 300 | 5,000 | 50,000 |
| Peak booking requests per minute | 20 | 200 | 2,000 |
| Location updates per second (peak) | 15 | 150–300 | 2,000 |
| Concurrent WebSocket connections | 400 | 4,000 | 30,000 |

> **v1.2.0 (CR-001):** small-goods deliveries (Express, Shopping, shop-to-customer) are expected to raise trip counts compared with a cargo-only service. The figures above stay the planning baseline; the load test (DOC-19 §8) uses a mix of 60 % small-goods and 40 % large-goods trips [ASSUMPTION], and a quote with 20 item lines evaluated against all active categories must meet the quote latency target. Figures are revised after the pilot.

## 2. Performance
| ID | Requirement | Target |
|---|---|---|
| NFR-PERF-01 | REST API latency (server-side, excluding external calls) | p95 ≤ 300 ms, p99 ≤ 800 ms [LT] |
| NFR-PERF-02 | Quote endpoint (includes Google Routes call) | p95 ≤ 1.5 s [LT] |
| NFR-PERF-03 | Location update ingestion to customer display | p95 ≤ 2 s end-to-end on 4G [LT] |
| NFR-PERF-04 | Offer delivery to driver after candidate selection | p95 ≤ 3 s (WebSocket) / ≤ 10 s (push fallback) |
| NFR-PERF-05 | Admin list pages (≤ 50 rows, filtered) | p95 ≤ 1 s |
| NFR-PERF-06 | Reports for 12-month range | ≤ 10 s (pre-aggregated tables) |
| NFR-PERF-07 | Mobile cold start on reference device (2 GB RAM Android) | ≤ 3 s |
| NFR-PERF-08 | Mobile app download size | ≤ 40 MB per ABI split APK/AAB |
| NFR-PERF-09 | Driver app data usage while online (location only) | ≤ 15 MB/hour |
| NFR-PERF-10 | Driver app battery drain while online | ≤ 8 %/hour on reference device |

## 3. Scalability
| ID | Requirement |
|---|---|
| NFR-SCAL-01 | API, realtime and worker processes are stateless and horizontally scalable behind a load balancer. |
| NFR-SCAL-02 | System supports Year-1 targets on the initial production footprint (DOC-20 §5) and design headroom by adding replicas and DB read replicas without code change. [LT] |
| NFR-SCAL-03 | Module boundaries allow extraction of `tracking` and `notifications` into separate services if needed (ADR-001). |
| NFR-SCAL-04 | Multi-country readiness: country, currency, timezone, phone format and tax settings are data-driven (tables `countries`, `cities`, `service_areas`). |

## 4. Availability and reliability
| ID | Requirement | Target |
|---|---|---|
| NFR-AVL-01 | Monthly availability of customer/driver APIs (excluding planned maintenance) | ≥ 99.5 % pilot; ≥ 99.9 % after year 1 |
| NFR-AVL-02 | Planned maintenance window | Sun 02:00–04:00 EAT, announced 48 h ahead; zero-downtime deploys are the norm |
| NFR-REL-01 | No trip state is lost if a process crashes; all state persisted in PostgreSQL within the request transaction. |
| NFR-REL-02 | Webhooks and offline driver actions are processed **idempotently** (idempotency keys). |
| NFR-REL-03 | External provider failure degrades gracefully (DOC-17 failure handling). |
| NFR-REL-04 | Mean time to recovery for P1 incidents ≤ 1 h. |

## 5. Disaster recovery and backup
| ID | Requirement | Target |
|---|---|---|
| NFR-DR-01 | Recovery Point Objective (database) | ≤ 5 min (continuous WAL archiving) |
| NFR-DR-02 | Recovery Time Objective (full production) | ≤ 4 h |
| NFR-DR-03 | Full database backup frequency | Daily full + continuous WAL; retained 35 days; monthly kept 12 months |
| NFR-DR-04 | Object storage | Versioning enabled; replicated to second site/bucket daily |
| NFR-DR-05 | Restore test | Monthly automated restore to staging; DR drill twice per year |

## 6. Security (summary — full spec DOC-18)
| ID | Requirement |
|---|---|
| NFR-SEC-01 | OWASP ASVS 4.0 Level 2 for API and admin portal; OWASP MASVS L1 for mobile apps. |
| NFR-SEC-02 | No critical/high findings open at release. |
| NFR-SEC-03 | All admin actions audited; audit records immutable (append-only, hash-chained). |
| NFR-SEC-04 | TLS 1.2+ in transit; AES-256 at rest. |

## 7. Maintainability
| ID | Requirement |
|---|---|
| NFR-MNT-01 | Backend unit+integration test coverage ≥ 80 % lines for domain modules; mobile ≥ 60 %; admin ≥ 60 %. |
| NFR-MNT-02 | Static analysis gates: ruff + mypy (strict for domain), dart analyze (no warnings), ESLint + tsc strict. |
| NFR-MNT-03 | Module dependency rules enforced in CI (import-linter). |
| NFR-MNT-04 | Every API change reflected in OpenAPI; breaking changes only in a new major version. |
| NFR-MNT-05 | Database changes only via Alembic migrations, backward-compatible (expand/contract). |

## 8. Usability and accessibility
| ID | Requirement |
|---|---|
| NFR-USE-01 | A first-time customer completes a booking in ≤ 3 minutes in moderated tests (80 % of participants). |
| NFR-USE-02 | A driver completes onboarding data entry in ≤ 20 minutes (excluding document gathering). |
| NFR-ACC-01 | WCAG 2.2 AA for admin portal; mobile apps follow equivalent criteria: contrast ≥ 4.5:1, touch targets ≥ 48 dp, dynamic font scaling up to 200 % without loss of function, screen-reader labels on all interactive elements. |

## 9. Compatibility
Android 8.0+ (≈ the vast majority of active devices — verify with current Play Console distribution at kick-off), iOS 15+, browsers per DOC-04 §2.3.

## 10. Localization
| ID | Requirement |
|---|---|
| NFR-L10N-01 | English and Amharic complete at launch; no hard-coded user-facing strings (lint rule). |
| NFR-L10N-02 | Ethiopic script rendering with bundled font (Noto Sans Ethiopic) to avoid device font gaps. |
| NFR-L10N-03 | Adding a language requires only translation files and a DB language row (no code change). |
| NFR-L10N-04 | Numbers, currency and dates formatted per locale; Gregorian dates with Amharic month names at MVP; Ethiopian-calendar display option in R2 (Q-14). |

## 11. Data consistency
| ID | Requirement |
|---|---|
| NFR-DATA-01 | Trip status transitions and financial postings occur in single ACID transactions. |
| NFR-DATA-02 | Driver assignment uses row-level locking / conditional update to guarantee **one driver per trip** and **one active trip per driver**. |
| NFR-DATA-03 | Ledger is double-entry; sum of entries per transaction = 0; daily reconciliation job verifies invariants. |
| NFR-DATA-04 | Redis holds only reconstructable data (positions, caches, rate-limit counters, offer timers); loss of Redis must not lose business data. |

## 12. Observability
| ID | Requirement |
|---|---|
| NFR-OBS-01 | Structured JSON logs with correlation ID across API, worker and realtime. |
| NFR-OBS-02 | RED metrics (rate, errors, duration) per endpoint; business metrics (active trips, online drivers, match time). |
| NFR-OBS-03 | Alerting for SLO burn, error spikes, queue backlog, payment failures, DB replication lag. |
