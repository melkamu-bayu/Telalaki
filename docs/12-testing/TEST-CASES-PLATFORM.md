# Test Cases — Platform (API, Database, Payments, GPS, Security, Performance)

| Field | Value |
|---|---|
| Document ID | TC-PLT |
| Version | 1.2.0 · 2026-12-05 |
| Owner | QA Engineer / Backend leads |

Status for all cases: **Not run**.

## API (TC-API)
| ID | Scenario | Preconditions | Steps | Expected results | Priority | Req |
|---|---|---|---|---|---|---|
| TC-API-001 | OpenAPI conformance | Staging | Run Schemathesis on all endpoints | No schema violations or 5xx | P1 | DOC-10 §13 |
| TC-API-002 | Problem Details on errors | — | Trigger 401, 403, 404, 409, 422, 429 | RFC 9457 body with stable `code`, localized `detail`, `request_id` | P1 | DOC-10 §6, FR-SYS-12 |
| TC-API-003 | IDOR protection | Users A, B | A requests B's trip, file, ticket | 404 (not 403, to avoid enumeration) | P1 | DOC-18 §4, FR-SYS-10 |
| TC-API-004 | App claim separation | Customer token | Call driver endpoint | 403 | P1 | DOC-10 §3, FR-AUTH-03 |
| TC-API-005 | Idempotency replay | — | POST /trips twice same key/body; then different body | Same response; then 409 IDEMPOTENCY_KEY_REUSED | P1 | DOC-10 §8, FR-CUS-13 |
| TC-API-006 | Refresh token reuse detection | Valid refresh token used once | Reuse old token | 401; whole session family revoked | P1 | ADR-013, FR-AUTH-03 |
| TC-API-007 | Unknown fields rejected | — | POST with extra field | 422 | P3 | DOC-10 §5 |
| TC-API-008 | App version gate | min version 1.2.0 | Call with X-App-Version 1.0.0 | 426 APP_VERSION_UNSUPPORTED | P2 | DOC-10 §2, FR-SYS-14 |
| TC-API-009 | State machine — all forbidden transitions | Trips in each status | Send every event type | Only DOC-15 §3 transitions succeed; others 409 | P1 | FR-SYS-04 |
| TC-API-010 | WebSocket auth & subscriptions | Ticket from user A | Subscribe to B's trip topic | Error; no data | P1 | DOC-10 §11, FR-SYS-03 |

## Database (TC-DB)
| ID | Scenario | Steps | Expected | Priority | Req |
|---|---|---|---|---|---|
| TC-DB-001 | Migrations clean | `alembic upgrade head` on empty DB; `downgrade -1`; `upgrade` | Success; `alembic check` no drift | P1 | NFR-MNT-05 |
| TC-DB-002 | One active trip per customer | Insert second active trip | Unique violation | P1 | FR-CUS-14 |
| TC-DB-003 | One successful payment per trip | Insert second SUCCEEDED | Unique violation | P1 | FR-SYS-05 |
| TC-DB-004 | Maker ≠ checker | Approve refund by requester | Check violation | P1 | FR-ADM-FIN-02 |
| TC-DB-005 | Ledger balance invariant | Insert unbalanced transaction | Rejected by constraint trigger | P1 | NFR-DATA-03 |
| TC-DB-008 | Item and order-reference constraints | Insert item line 21; dimension partially set; order reference with `;` | Each rejected by a check constraint | P2 | FR-CUS-05, FR-CUS-33 |
| TC-DB-006 | Partition maintenance | Run job | Next 3 monthly partitions exist | P2 | DOC-09 §8 |
| TC-DB-007 | Backup restore | Restore last night's backup + WAL to timestamp | Data consistent to target time; RPO ≤ 5 min | P1 | NFR-DR-01 |

## Payments (TC-PAY)
| ID | Scenario | Steps | Expected | Priority | Req |
|---|---|---|---|---|---|
| TC-PAY-001 | Webhook signature invalid | Send forged webhook | 401/400; stored with `signature_valid=false`; no state change | P1 | FR-SYS-05 |
| TC-PAY-002 | Webhook duplicate | Send same event twice | Processed once | P1 | FR-SYS-05 |
| TC-PAY-003 | Webhook success but verify fails | Mock verify returns failed | Payment not SUCCEEDED; alert | P1 | FR-SYS-05 |
| TC-PAY-004 | Amount mismatch | Provider verify amount ≠ expected | Payment FAILED; finance alert | P1 | FR-SYS-05 |
| TC-PAY-005 | Abandoned checkout | Do not pay | Payment EXPIRED after TTL; trip still PENDING payment | P2 | FR-SYS-05 |
| TC-PAY-006 | Duplicate success auto-refund | Two successful payments (simulated) | Second auto-refunded | P2 | FR-SYS-05 |
| TC-PAY-007 | Ledger postings per scenario | Run DOC-16 §11 scenarios | Entries match table; balances correct | P1 | FR-SYS-05 |
| TC-PAY-008 | Daily reconciliation | Seed provider report vs ledger with 1 mismatch | Mismatch reported | P2 | FR-ADM-FIN-01 |

## GPS & tracking (TC-GPS)
| ID | Scenario | Steps | Expected | Priority | Req |
|---|---|---|---|---|---|
| TC-GPS-001 | Ingest & fan-out | Simulator sends 1 pt/5 s | Customer receives within 2 s p95 | P1 | FR-SYS-03 |
| TC-GPS-002 | Accuracy filter | Send points accuracy 300 m | Discarded | P2 | FR-SYS-03 |
| TC-GPS-003 | Teleport detection | Jump 5 km in 5 s | Flagged | P2 | FR-SYS-03 |
| TC-GPS-004 | Batch upload ordering | Upload 50 buffered points out of order | Stored ordered by recorded_at; no duplicates | P1 | FR-SYS-03 |
| TC-GPS-005 | Presence expiry | Stop heartbeats 70 s | Driver removed from matching | P1 | FR-SYS-03 |
| TC-GPS-006 | Route deviation alert | Drive 3 km off route for 6 min | Ops alert | P3 | FR-SYS-07 |

## Matching (TC-MCH)
| ID | Scenario | Expected | Priority | Req |
|---|---|---|---|---|
| TC-MCH-001 | Only eligible drivers offered (status, category, own-vehicle fit, wallet, docs, busy) | Ineligible never receive offers | P1 | FR-SYS-01, FR-SYS-16 |
| TC-MCH-002 | Radius expansion | Offers proceed 3 → 6 → 10 km | P1 | FR-SYS-01 |
| TC-MCH-003 | No driver found after max time | NO_DRIVER_FOUND within 5 min | P1 | FR-SYS-01 |
| TC-MCH-004 | Score ordering | Highest score offered first | P2 | FR-SYS-01 |
| TC-MCH-005 | Driver cancellation re-dispatch | Trip back to SEARCHING; cancelled driver excluded | P1 | FR-SYS-01 |
| TC-MCH-006 | Category upgrade | Off: only booked category offered. On: after round 1 fails, larger suitable category offered at booked price with `is_category_upgrade` | P2 | FR-SYS-01, FR-SYS-16 |

## Goods-to-vehicle fit (TC-FIT)
| ID | Scenario | Expected | Priority | Req |
|---|---|---|---|---|
| TC-FIT-001 | F1 category not allowed (FURNITURE on SEDAN) | `CATEGORY_NOT_ALLOWED`; never overridable | P1 | FR-SYS-16 |
| TC-FIT-002 | F2 total weight above capacity (boundary: equal passes, +1 g fails) | `WEIGHT_EXCEEDED` | P1 | FR-SYS-16 |
| TC-FIT-003 | F3 heaviest piece above single-item limit | `ITEM_TOO_HEAVY` | P1 | FR-SYS-16 |
| TC-FIT-004 | F4 rotation allowed vs keep upright (item 40×50×45 in 50×40×40 box passes only when rotation allowed) | Rotated fit passes; upright with height > space height fails `ITEM_TOO_LARGE`; open bed uses load height | P1 | FR-SYS-16 |
| TC-FIT-005 | F5 volume with fill factor (DOC-16 §14.2: 2.057 ≤ 2.10 m³ passes; add one 0.05 m³ box fails) | `VOLUME_EXCEEDED` at the boundary | P1 | FR-SYS-16 |
| TC-FIT-006 | F6 pieces above `max_pieces` | `TOO_MANY_PIECES` | P2 | FR-SYS-16 |
| TC-FIT-007 | F7 keep dry on open bed without cover | `HANDLING_NOT_SUPPORTED`; passes with `has_weather_cover` | P1 | FR-SYS-16 |
| TC-FIT-008 | Property test: a vehicle within its category limits never passes goods its category fails | Holds for 10,000 random item sets | P1 | FR-SYS-16 |
| TC-FIT-009 | Offer-time check uses the driver's own vehicle | Pickup with registered bed 150 cm does not receive a 180 cm sofa although the category does | P1 | FR-SYS-16, FR-SYS-01 |
| TC-FIT-010 | Reason codes complete and localized | Every failed rule returns its code; apps show en/am text | P2 | FR-SYS-16, FR-SYS-12 |

## Security (TC-SEC)
| ID | Scenario | Expected | Priority | Req |
|---|---|---|---|---|
| TC-SEC-001 | SQL injection payloads on search/filter params | No injection; 422 or safe results | P1 | NFR-SEC-01 |
| TC-SEC-002 | XSS in ticket message / template | Escaped in admin UI; CSP blocks inline | P1 | NFR-SEC-01 |
| TC-SEC-003 | CSRF on admin BFF | Cross-origin POST rejected | P1 | NFR-SEC-01 |
| TC-SEC-004 | File upload: EXE renamed .jpg | Rejected by magic-byte check | P1 | FR-SYS-10 |
| TC-SEC-005 | Signed URL expiry | Access after 5 min fails | P2 | FR-SYS-10 |
| TC-SEC-006 | OTP brute force across IPs | Phone-level limits hold | P1 | FR-SYS-08 |
| TC-SEC-007 | Security headers | All headers present (DOC-18 §5) | P2 | NFR-SEC-01 |
| TC-SEC-008 | Secrets scan | gitleaks clean | P1 | NFR-SEC-02 |
| TC-SEC-009 | Container scan | No critical vulnerabilities | P1 | NFR-SEC-02 |
| TC-SEC-010 | Payout method change protections | OTP + cooling + notification enforced | P1 | FR-DRV-19 |

## Performance (TC-PERF) — see DOC-19 §8
| ID | Scenario | Pass criteria | Priority | Req |
|---|---|---|---|---|
| TC-PERF-001 | Baseline pilot load | NFR-PERF-01…05 | P1 | NFR-PERF |
| TC-PERF-002 | Year-1 load | p95 targets, errors < 0.5 % | P1 | NFR-SCAL-02 |
| TC-PERF-003 | Stress 3× | Graceful degradation | P2 | NFR-SCAL-02 |
| TC-PERF-004 | Soak 8 h | Stable memory & latency | P2 | NFR-REL |
| TC-PERF-005 | Spike 10× bookings | Backlog clears < 5 min | P2 | NFR-SCAL-01 |
| TC-PERF-006 | Failover drills | No lost trips; recovery within targets | P1 | NFR-AVL-01 |

## End-to-end (TC-E2E)
| ID | Scenario | Expected | Priority | Req |
|---|---|---|---|---|
| TC-E2E-001 | Full digital trip customer→driver→admin→payout | All states, money and notifications correct | P1 | BR-01…BR-09 |
| TC-E2E-002 | Full cash trip with commission settlement via top-up | Wallet negative then settled | P1 | BR-22 |
| TC-E2E-003 | Delivery failed → return → completed | Return fare charged; statuses correct | P1 | FR-DRV-14 |
| TC-E2E-004 | Incident → refund (driver fault) → driver wallet debit | Ledger & notifications correct | P2 | FR-ADM-SUP-02 |
| TC-E2E-005 | Express envelope by motorcycle, cash, with order reference | Fit, offer, single pickup action, delivery code, cash settlement; reference on receipt | P1 | BR-24, BR-25 |
| TC-E2E-006 | Furniture by pickup with 2 helpers and floor carry, digital | Fit excludes small vehicles; fare equals DOC-16 §14.2; ledger balanced | P1 | BR-02, BR-20, BR-26 |

## Pricing engine & jobs (TC-PRC, TC-JOB, TC-RPT)
| ID | Scenario | Preconditions | Steps | Expected results | Priority | Req |
|---|---|---|---|---|---|---|
| TC-PRC-001 | Worked example B reproduction | Placeholder rule set v1 loaded | Quote DOC-16 §14.2 inputs | Every line, total, K, E and platform revenue equal the documented values | P1 | FR-SYS-02 |
| TC-PRC-002 | Breakdown sums to total (property test) | — | 10,000 random valid inputs | Σ lines = total; no negative totals; rounding ≤ 1 ETB | P1 | FR-SYS-02 |
| TC-PRC-003 | Rule version immutability | Quote created on v1 | Publish v2; complete trip | Trip priced with v1 | P1 | FR-SYS-02 |
| TC-PRC-004 | Routes API down fallback | Mock failure | Request quote | Straight-line × 1.35 with `distance_source=ESTIMATED` | P2 | FR-SYS-02 |
| TC-PRC-005 | Worked example A reproduction | Placeholder rule set v1 loaded | Quote DOC-16 §14.1 inputs | Every line and total equal the documented values (negative rounding to platform revenue) | P1 | FR-SYS-02 |
| TC-PRC-006 | Placeholder guard | `TELALAKI_ENV=production`; active set placeholder | Publish placeholder set; request quote | Publish 409 and quote 503 `PRICING_NOT_APPROVED`; no configuration switch disables the guard | P1 | FR-SYS-17 |
| TC-PRC-007 | Service-type adjustments and fees are versioned | Quote on v1 | Publish v2 with new adjustment and fee item; complete trip | Trip priced with v1 adjustment and fees | P1 | FR-SYS-02, FR-ADM-PRC-07 |
| TC-JOB-001 | Scheduler single instance | 2 scheduler pods | Run 10 min | Each periodic job executes once per schedule | P1 | FR-SYS-07 |
| TC-JOB-002 | Unpaid trip reminders | Delivered unpaid trip | Advance time 1 h, 6 h, 23 h | Reminders sent per DOC-16 §8 | P2 | FR-SYS-07 |
| TC-JOB-003 | Retention purge | Data older than retention | Run purge | Only eligible data purged/anonymised; ledger untouched | P2 | FR-SYS-07, FR-AUTH-09 |
| TC-RPT-001 | Analytics events & daily metrics | Seeded trips/events | Run aggregation | `report_daily_metrics` equals reference SQL; client events stored | P2 | FR-SYS-13 |
| TC-AUD-001 | Audit entries for admin mutations | — | Perform 20 different admin actions | Each has audit row with actor, reason, before/after; hash chain valid | P1 | FR-SYS-09 |
