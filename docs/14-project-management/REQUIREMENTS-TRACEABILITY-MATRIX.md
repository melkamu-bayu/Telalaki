# Requirements Traceability Matrix (RTM)

| Field | Value |
|---|---|
| Document ID | RTM-01 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — generated; regenerate each sprint |
| Owner | Business Analyst / QA |
| Generator | `tools/generate_rtm.py` (fails CI if any gap appears) |

## 1. Business requirements → functional areas
| BR | Business requirement (short) | Functional requirements | Primary docs |
|---|---|---|---|
| BR-01 | Request delivery or transport of goods via app (service type, items) | FR-AUTH-01/04, FR-CUS-01…07, 13, 24, 31, 32 | DOC-11, DOC-15 §5 |
| BR-02 | Match with suitable nearby verified driver whose vehicle fits the goods | FR-CUS-07, 16, FR-DRV-06…08, FR-SYS-01, FR-SYS-16, FR-ADM-CFG-08 | DOC-15 §6/§6.1, DOC-12 |
| BR-03 | Upfront price | FR-CUS-10, FR-ADM-PRC-01/06, FR-SYS-02 | DOC-16 |
| BR-04 | Real-time tracking | FR-CUS-17/18, FR-DRV-06/09/16, FR-ADM-DSH-02, FR-SYS-03/04 | DOC-07 §8, DOC-17 §3 |
| BR-05 | Cash & digital payments | FR-CUS-11/14/21/22/25, FR-DRV-15, FR-SYS-05/15 | DOC-16 §8, DOC-17 §4 |
| BR-06 | Driver & vehicle verification | FR-DRV-01…05/21/23, FR-ADM-DRV-*, FR-ADM-VEH-01, FR-SYS-07 | DOC-15 §2/§4/§20 |
| BR-07 | Digital proof of pickup/delivery | FR-CUS-06/20, FR-DRV-10/11, FR-ADM-TRP-04 | DOC-15 §8/§10 |
| BR-08 | Ratings | FR-CUS-23, FR-DRV-20, FR-SYS-11 | DOC-11, DOC-12 |
| BR-09 | Commission, earnings, payouts | FR-DRV-17…19, FR-ADM-PRC-02, FR-ADM-FIN-01/03/04 | DOC-16 §9–§11 |
| BR-10 | Central admin | FR-ADM-*, FR-AUTH-10 | DOC-13 |
| BR-11 | Complaints, disputes, incidents | FR-CUS-26/27, FR-DRV-14/22, FR-ADM-SUP-* | DOC-15 §17/§18 |
| BR-12 | Reports | FR-ADM-DSH-01, FR-ADM-RPT-01, FR-ADM-FIN-05, FR-SYS-13 | DOC-13 §12 |
| BR-13 | Localization | FR-SYS-12, NFR-L10N-* | DOC-14 §10 |
| BR-14 | Security & privacy | FR-AUTH-*, FR-SYS-08/10, NFR-SEC-* | DOC-18 |
| BR-15 | Notifications | FR-CUS-28, FR-SYS-06, FR-ADM-CFG-04 | DOC-11 §6, DOC-12 §9 |
| BR-16 | Cancellation & refunds | FR-CUS-15/19, FR-DRV-12/13, FR-ADM-TRP-03, FR-ADM-PRC-03, FR-ADM-FIN-02 | DOC-16 §7 |
| BR-17 | Scalability & multi-market | NFR-SCAL-*, NFR-L10N-03 | DOC-06, DOC-07 |
| BR-18 | Auditability | FR-ADM-AUD-01, FR-ADM-CFG-01, FR-SYS-09 | DOC-18 §13 |
| BR-19 | Promotions | FR-CUS-12, FR-ADM-PRC-04 | DOC-16 §6 |
| BR-20 | Helpers and floor carry (MVP) | FR-CUS-08 | DOC-16 §3 |
| BR-21 | Receiver SMS & tracking | FR-CUS-09/29/30 | DOC-11 §10 |
| BR-22 | Cash commission blocking | FR-DRV-05/18 | DOC-16 §9 |
| BR-23 | Scheduled, multi-stop, corporate (later) | — (R2/R3) | DOC-28 |
| BR-24 | Service types | FR-CUS-31, FR-ADM-CFG-07 | DOC-11 CS-30, DOC-15 §5 |
| BR-25 | Business customers (order reference now, merchant accounts later) | FR-CUS-33 | DOC-28, ADR-018 |
| BR-26 | Configurable pricing; placeholders never in production | FR-ADM-PRC-01/06/07, FR-SYS-02, FR-SYS-17 | DOC-16 §15/§17, ADR-017 |

## 2. Functional requirements → API → screens → tests
Database coverage: every API is backed by the tables of its owning module (DOC-07 §6.1, DOC-09 §3).

| FR | BR | Priority | API (inventory IDs) | Screens | Test cases |
|---|---|---|---|---|---|
| FR-AUTH-01 | BR-01, BR-14 | M | API-001, API-002 | CS-03, CS-04, DS-03, DS-04 | TC-CUS-001, TC-CUS-002 |
| FR-AUTH-02 | BR-14 | M | API-001 | CS-04 | TC-CUS-003, TC-CUS-004, TC-CUS-005 |
| FR-AUTH-03 | BR-14 | M | API-002, API-003 | N/A (token handling) | TC-API-004, TC-API-006 |
| FR-AUTH-04 | BR-01 | M | API-030, API-060 | CS-05, DS-06 | TC-CUS-001 |
| FR-AUTH-05 | BR-14 | S | API-004, API-007, API-008 | CS-27, DS-30 | TC-CUS-043 |
| FR-AUTH-06 | BR-14 | M | API-200, API-201, API-202, API-203, API-208 | AS-01, AS-02 | TC-ADM-001, TC-ADM-002, TC-ADM-003, TC-ADM-004 |
| FR-AUTH-07 | BR-14 | M | API-204, API-205, API-289 | AS-03 | TC-ADM-041 |
| FR-AUTH-08 | BR-14 | S | API-010, API-011 | CS-27, DS-30 | TC-CUS-044 |
| FR-AUTH-09 | BR-14 | M | API-012 | CS-27 | TC-CUS-041, TC-JOB-003 |
| FR-AUTH-10 | BR-10 | M | API-005 | CS-29, DS-31 | TC-CUS-037, TC-DRV-041 |
| FR-CUS-01 | BR-01 | M | API-005, API-006, API-030, API-031, API-032 | CS-02, CS-05, CS-20, CS-21 | TC-CUS-001 |
| FR-CUS-02 | BR-01 | M | API-033, API-034, API-035, API-036 | CS-22 | TC-CUS-006 |
| FR-CUS-03 | BR-01 | M | API-018, API-019, API-020 | CS-06, CS-07 | TC-CUS-006, TC-CUS-007 |
| FR-CUS-04 | BR-01 | M | API-017 | CS-07 | TC-CUS-007 |
| FR-CUS-05 | BR-01, BR-24 | M | API-016 | CS-08 | TC-CUS-008, TC-CUS-047, TC-DB-008 |
| FR-CUS-06 | BR-07 | M | API-016, API-021, API-022 | CS-08 | TC-CUS-009, TC-CUS-048 |
| FR-CUS-07 | BR-02 | M | API-015, API-037 | CS-09 | TC-CUS-010, TC-CUS-049, TC-CUS-052 |
| FR-CUS-08 | BR-20 | M | API-037 | CS-09 | TC-CUS-045 |
| FR-CUS-09 | BR-21 | M | API-039 | CS-10 | TC-CUS-042 |
| FR-CUS-10 | BR-03, BR-26 | M | API-037 | CS-09 | TC-CUS-011, TC-CUS-012 |
| FR-CUS-11 | BR-05 | M | API-039 | CS-10 | TC-CUS-014 |
| FR-CUS-12 | BR-19 | S | API-037, API-038 | CS-10 | TC-CUS-013 |
| FR-CUS-13 | BR-01 | M | API-039 | CS-11 | TC-API-005, TC-CUS-014, TC-CUS-015 |
| FR-CUS-14 | BR-05 | M | API-039 | CS-28 | TC-CUS-016, TC-CUS-017, TC-DB-002 |
| FR-CUS-15 | BR-16 | M | API-043 | CS-12 | TC-CUS-018 |
| FR-CUS-16 | BR-02 | M | API-041 | CS-13 | TC-CUS-014 |
| FR-CUS-17 | BR-04 | M | API-041 | CS-13 | TC-CUS-023 |
| FR-CUS-18 | BR-04 | M | API-045 | CS-13 | TC-CUS-021, TC-CUS-022 |
| FR-CUS-19 | BR-16 | M | API-042, API-043 | CS-14 | TC-CUS-019, TC-CUS-020 |
| FR-CUS-20 | BR-07 | M | API-041 | CS-15 | TC-CUS-025 |
| FR-CUS-21 | BR-05 | M | API-046, API-047 | CS-16 | TC-CUS-026, TC-CUS-027 |
| FR-CUS-22 | BR-05 | S | API-044 | CS-13 | TC-CUS-029 |
| FR-CUS-23 | BR-08 | M | API-049 | CS-17 | TC-CUS-030 |
| FR-CUS-24 | BR-01 | M | API-040 | CS-18, CS-19 | TC-CUS-032 |
| FR-CUS-25 | BR-05 | M | API-048 | CS-19 | TC-CUS-031 |
| FR-CUS-26 | BR-11 | M | API-051, API-052, API-053, API-054 | CS-24, CS-25, CS-26 | TC-CUS-033 |
| FR-CUS-27 | BR-11 | M | API-050 | CS-25 | TC-CUS-034 |
| FR-CUS-28 | BR-15 | M | API-024, API-025, API-026 | CS-23 | TC-CUS-035 |
| FR-CUS-29 | BR-21 | M | API-055 | CS-13, PW-01 | TC-CUS-024, TC-CUS-042 |
| FR-CUS-30 | BR-21 | M | API-055 | PW-01 | TC-CUS-042 |
| FR-CUS-31 | BR-24 | M | API-029, API-037 | CS-06, CS-30 | TC-CUS-046 |
| FR-CUS-32 | BR-01, BR-24 | M | API-029, API-037 | CS-08 | TC-CUS-047 |
| FR-CUS-33 | BR-25 | M | API-039, API-040, API-250 | AS-13, CS-10, CS-19 | TC-CUS-050, TC-DB-008 |
| FR-DRV-01 | BR-06 | M | API-060, API-062 | DS-02, DS-06 | TC-DRV-001, TC-DRV-002 |
| FR-DRV-02 | BR-06 | M | API-064, API-065 | DS-07 | TC-DRV-003 |
| FR-DRV-03 | BR-06 | M | API-015, API-066, API-067, API-069, API-070 | DS-08, DS-09 | TC-DRV-004, TC-DRV-005, TC-DRV-046, TC-DRV-047 |
| FR-DRV-04 | BR-06 | M | API-061, API-063, API-071 | DS-05, DS-11, DS-12 | TC-DRV-006, TC-DRV-007 |
| FR-DRV-05 | BR-06, BR-22 | M | API-072 | DS-13 | TC-DRV-009, TC-DRV-010, TC-DRV-011 |
| FR-DRV-06 | BR-02, BR-04 | M | API-072, API-073 | DS-13 | TC-DRV-009, TC-DRV-033 |
| FR-DRV-07 | BR-02 | M | API-074 | DS-14 | TC-DRV-012, TC-DRV-013, TC-DRV-017, TC-DRV-048 |
| FR-DRV-08 | BR-02 | M | API-075, API-076 | DS-14 | TC-DRV-012, TC-DRV-014, TC-DRV-015 |
| FR-DRV-09 | BR-04 | M | API-077, API-079 | DS-15 | TC-DRV-012, TC-DRV-018 |
| FR-DRV-10 | BR-07 | M | API-080 | DS-16, DS-17 | TC-DRV-019, TC-DRV-020, TC-DRV-049 |
| FR-DRV-11 | BR-07 | M | API-080 | DS-18 | TC-DRV-023, TC-DRV-024 |
| FR-DRV-12 | BR-16 | M | API-080 | DS-21 | TC-DRV-028, TC-DRV-029 |
| FR-DRV-13 | BR-16 | M | API-080 | DS-16, DS-21 | TC-DRV-022 |
| FR-DRV-14 | BR-11 | M | API-080 | DS-21 | TC-DRV-027, TC-E2E-003 |
| FR-DRV-15 | BR-05 | M | API-081 | DS-19 | TC-DRV-025, TC-DRV-026 |
| FR-DRV-16 | BR-04 | M | API-080 | DS-15, DS-18 | TC-DRV-030, TC-DRV-031 |
| FR-DRV-17 | BR-09 | M | API-083 | DS-23 | TC-DRV-035 |
| FR-DRV-18 | BR-09, BR-22 | M | API-084, API-085, API-086, API-090, API-091 | DS-24, DS-25 | TC-DRV-036, TC-DRV-038 |
| FR-DRV-19 | BR-09 | M | API-087, API-088, API-089 | DS-10, DS-25 | TC-DRV-037, TC-SEC-010 |
| FR-DRV-20 | BR-08 | M | API-078, API-082, API-092 | DS-20, DS-22, DS-27 | TC-DRV-044 |
| FR-DRV-21 | BR-06 | M | API-065 | DS-26 | TC-DRV-010, TC-DRV-039 |
| FR-DRV-22 | BR-11 | M | API-093 | DS-29 | TC-DRV-040 |
| FR-DRV-23 | BR-06 | S | API-068 | DS-26 | TC-DRV-045 |
| FR-ADM-DSH-01 | BR-10, BR-12 | M | API-210 | AS-04 | TC-ADM-006 |
| FR-ADM-DSH-02 | BR-04 | M | API-207, API-211, API-212 | AS-05 | TC-ADM-007, TC-ADM-008 |
| FR-ADM-CUS-01 | BR-10 | M | API-220, API-221 | AS-06, AS-07 | TC-ADM-009 |
| FR-ADM-CUS-02 | BR-10 | M | API-222, API-223 | AS-07 | TC-ADM-010 |
| FR-ADM-DRV-01 | BR-06 | M | API-230, API-231, API-232, API-235 | AS-08, AS-09 | TC-ADM-011 |
| FR-ADM-DRV-02 | BR-06 | M | API-233, API-234 | AS-09 | TC-ADM-012, TC-ADM-013, TC-DRV-008 |
| FR-ADM-DRV-03 | BR-06 | M | API-236, API-237, API-238 | AS-10 | TC-ADM-014, TC-ADM-015 |
| FR-ADM-DRV-04 | BR-06 | M | API-239 | AS-10 | TC-ADM-042 |
| FR-ADM-VEH-01 | BR-06 | M | API-240, API-241, API-242, API-243, API-244 | AS-11, AS-12 | TC-ADM-016 |
| FR-ADM-TRP-01 | BR-10 | M | API-250, API-251, API-252 | AS-13, AS-14 | TC-ADM-017 |
| FR-ADM-TRP-02 | BR-10 | M | API-253 | AS-14 | TC-ADM-018, TC-ADM-019, TC-ADM-051 |
| FR-ADM-TRP-03 | BR-16 | M | API-254 | AS-14 | TC-ADM-020 |
| FR-ADM-TRP-04 | BR-07 | M | API-255 | AS-14 | TC-ADM-021 |
| FR-ADM-PRC-01 | BR-03, BR-26 | M | API-260, API-261, API-262, API-263, API-269 | AS-15 | TC-ADM-022, TC-ADM-023, TC-ADM-050 |
| FR-ADM-PRC-02 | BR-09 | M | API-265 | AS-16 | TC-ADM-043 |
| FR-ADM-PRC-03 | BR-16 | M | API-266 | AS-16 | TC-ADM-043 |
| FR-ADM-PRC-04 | BR-19 | S | API-268 | AS-19 | TC-ADM-026 |
| FR-ADM-PRC-05 | BR-01 | M | API-267 | AS-18 | TC-ADM-025 |
| FR-ADM-PRC-06 | BR-03 | S | API-264 | AS-17 | TC-ADM-024 |
| FR-ADM-PRC-07 | BR-26 | M | API-269 | AS-37 | TC-ADM-049, TC-PRC-007 |
| FR-ADM-FIN-01 | BR-09 | M | API-270, API-271 | AS-20 | TC-ADM-044, TC-PAY-008 |
| FR-ADM-FIN-02 | BR-16 | M | API-273, API-274, API-275 | AS-21 | TC-ADM-027, TC-ADM-028, TC-DB-004 |
| FR-ADM-FIN-03 | BR-09 | M | API-276, API-277, API-278, API-279 | AS-22, AS-23 | TC-ADM-029 |
| FR-ADM-FIN-04 | BR-09 | M | API-280, API-281, API-282, API-283 | AS-24 | TC-ADM-030 |
| FR-ADM-FIN-05 | BR-12 | M | API-301 | AS-22, AS-25 | TC-ADM-031 |
| FR-ADM-CFG-01 | BR-18 | M | API-206, API-290, API-291 | AS-29 | TC-ADM-032 |
| FR-ADM-CFG-02 | BR-10 | M | API-292 | AS-30 | TC-ADM-045 |
| FR-ADM-CFG-03 | BR-10 | M | API-293 | AS-30 | TC-ADM-033 |
| FR-ADM-CFG-04 | BR-15 | M | API-294, API-295 | AS-31 | TC-ADM-034 |
| FR-ADM-CFG-05 | BR-10 | M | API-296 | AS-32 | TC-ADM-035 |
| FR-ADM-CFG-06 | BR-14 | M | API-297 | AS-33 | TC-ADM-046 |
| FR-ADM-CFG-07 | BR-24 | M | API-298 | AS-35 | TC-ADM-047 |
| FR-ADM-CFG-08 | BR-02 | M | API-299 | AS-36 | TC-ADM-048 |
| FR-ADM-RPT-01 | BR-12 | M | API-300 | AS-25 | TC-ADM-036 |
| FR-ADM-SUP-01 | BR-11 | M | API-310, API-311, API-312 | AS-26, AS-27 | TC-ADM-037 |
| FR-ADM-SUP-02 | BR-11 | M | API-313 | AS-28 | TC-ADM-038, TC-E2E-004 |
| FR-ADM-AUD-01 | BR-18 | M | API-320 | AS-34 | TC-ADM-039 |
| FR-SYS-01 | BR-02 | M | API-039 | AS-14 | TC-CUS-014, TC-DRV-016, TC-FIT-009, TC-MCH-001, TC-MCH-002, TC-MCH-003, TC-MCH-004, TC-MCH-005, TC-MCH-006 |
| FR-SYS-02 | BR-03, BR-26 | M | API-037 | AS-17 | TC-ADM-024, TC-CUS-011, TC-PRC-001, TC-PRC-002, TC-PRC-003, TC-PRC-004, TC-PRC-005, TC-PRC-007 |
| FR-SYS-03 | BR-04 | M | API-013 | AS-05 | TC-API-010, TC-DRV-033, TC-GPS-001, TC-GPS-002, TC-GPS-003, TC-GPS-004, TC-GPS-005 |
| FR-SYS-04 | BR-04 | M | API-080 | AS-14 | TC-API-009, TC-DRV-030 |
| FR-SYS-05 | BR-05 | M | API-272 | CS-16 | TC-CUS-028, TC-DB-003, TC-PAY-001, TC-PAY-002, TC-PAY-003, TC-PAY-004, TC-PAY-005, TC-PAY-006, TC-PAY-007 |
| FR-SYS-06 | BR-15 | M | API-009 | AS-31, CS-23, DS-28 | TC-ADM-034, TC-CUS-035 |
| FR-SYS-07 | BR-06 | M | N/A (scheduled jobs) | AS-05 | TC-ADM-008, TC-DRV-039, TC-GPS-006, TC-JOB-001, TC-JOB-002, TC-JOB-003 |
| FR-SYS-08 | BR-14 | M | N/A (cross-cutting middleware) | AS-32 | TC-CUS-004, TC-SEC-006 |
| FR-SYS-09 | BR-18 | M | API-320 | AS-34 | TC-ADM-039, TC-AUD-001 |
| FR-SYS-10 | BR-14 | M | API-021, API-022, API-023 | N/A (used by upload components) | TC-API-003, TC-SEC-004, TC-SEC-005 |
| FR-SYS-11 | BR-08 | M | API-314 | AS-27 | TC-CUS-030 |
| FR-SYS-12 | BR-13 | M | N/A (cross-cutting, Accept-Language) | AS-31, CS-27 | TC-API-002, TC-CUS-039, TC-FIT-010 |
| FR-SYS-13 | BR-12 | M | API-028 | AS-25 | TC-RPT-001 |
| FR-SYS-14 | BR-10 | M | API-014 | AS-32, CS-01, DS-01 | TC-API-008, TC-CUS-038 |
| FR-SYS-15 | BR-05 | M | API-048 | CS-19 | TC-CUS-031 |
| FR-SYS-16 | BR-02 | M | API-037, API-074, API-253 | AS-17, AS-36, CS-09, DS-14 | TC-ADM-051, TC-CUS-010, TC-CUS-049, TC-FIT-001, TC-FIT-002, TC-FIT-003, TC-FIT-004, TC-FIT-005, TC-FIT-006, TC-FIT-007, TC-FIT-008, TC-FIT-009, TC-FIT-010, TC-MCH-001, TC-MCH-006 |
| FR-SYS-17 | BR-26 | M | API-037, API-263 | AS-15, CS-29 | TC-ADM-050, TC-CUS-051, TC-PRC-006 |

## 3. Non-functional requirements → verification
| NFR group | Verified by |
|---|---|
| NFR-PERF-01…06 | TC-PERF-001/002, DOC-19 §8 |
| NFR-PERF-07…10 | TC-DRV-042, device lab measurements |
| NFR-SCAL-* | TC-PERF-002/003/005 |
| NFR-AVL-*, NFR-REL-* | TC-PERF-004/006, monitoring SLO reports |
| NFR-DR-* | TC-DB-007, DOC-26 §4 drills |
| NFR-SEC-* | TC-SEC-*, TC-API-003/006, pen test, DOC-18 §17 |
| NFR-MNT-* | CI gates (coverage, linters, import-linter), TC-DB-001 |
| NFR-USE-*, NFR-ACC-* | Usability tests (DOC-14 §2), TC-CUS-040, TC-ADM-040 |
| NFR-L10N-* | TC-CUS-039, TC-DRV-043 |
| NFR-DATA-* | TC-DRV-016, TC-DB-002…005, TC-PAY-007 |
| NFR-OBS-* | DOC-20 §14 checklist at Phase 8 readiness review |

## 4. Maintenance
Add the FR/BR IDs to the last column of every new API, screen and test row; run the generator; paste the output into §2. CI fails when a gap appears.
