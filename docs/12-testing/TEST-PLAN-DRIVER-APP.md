# Test Plan — Driver Mobile App

| Field | Value |
|---|---|
| Document ID | TP-DRV |
| Version | 1.2.0 · 2026-12-05 |
| Owner | QA Engineer |
| Scope | DOC-12 screens DS-01…DS-31; FR-DRV; matching/tracking behaviour |
| Environment | Staging, real Android devices + emulators, GPX route replay, Chapa test mode |

Status for all cases: **Not run**.

| ID | Scenario | Preconditions | Steps | Expected results | Priority | Req |
|---|---|---|---|---|---|---|
| TC-DRV-001 | Driver registration & profile | New phone | OTP → personal details → live selfie | Profile saved; status REGISTERED; selfie only via camera | P1 | FR-DRV-01 |
| TC-DRV-002 | Age validation | — | DOB giving age 19 | Error; cannot continue | P2 | FR-DRV-01 |
| TC-DRV-003 | Upload ID & licence with blur check | — | Capture blurry image | Blur warning; retake possible; clear image accepted | P2 | FR-DRV-02 |
| TC-DRV-004 | Register vehicle & photos | Category PICKUP | Enter vehicle incl. measured cargo space; FRONT/BACK/LEFT/RIGHT + CARGO_AREA photos; docs | All saved; missing items flagged in checklist | P1 | FR-DRV-03 |
| TC-DRV-005 | Duplicate plate | Plate active on another driver | Register same plate | Error "plate already registered"; support link | P1 | FR-DRV-03 |
| TC-DRV-006 | Submit application | All items complete | Submit | Status PENDING_REVIEW; SMS + push; read-only | P1 | FR-DRV-04 |
| TC-DRV-007 | Changes requested & resubmit | Officer rejects licence photo | Open app | Rejected item with reason; re-upload; resubmit → PENDING_REVIEW | P1 | FR-DRV-04 |
| TC-DRV-008 | Approval | Officer approves | Open app | ACTIVE; welcome & training checklist | P1 | FR-ADM-DRV-02 |
| TC-DRV-009 | Go online — eligible | ACTIVE, approved vehicle, wallet OK | Toggle online | Foreground notification; WS connected; appears on admin live map | P1 | FR-DRV-05/06 |
| TC-DRV-010 | Go online — blocked by expired document | Insurance expired | Toggle online | Blocked with "Document expired → Renew" | P1 | FR-DRV-05, FR-DRV-21 |
| TC-DRV-011 | Go online — blocked by wallet | Balance −2,100 ETB | Toggle online | Blocked with "Top up"; after top-up succeeds can go online | P1 | FR-DRV-05, BR-22 |
| TC-DRV-012 | Receive offer & accept | Online near pickup | Customer books | Full-screen offer with net earning & countdown; accept → trip assigned; exact pickup visible | P1 | FR-DRV-07/08/09 |
| TC-DRV-013 | Offer details hidden before accept | Offer shown | Inspect | Only area names, no exact address/phone | P2 | FR-DRV-07 |
| TC-DRV-014 | Decline offer | Offer shown | Decline with reason | Next driver gets offer; decline recorded | P1 | FR-DRV-08 |
| TC-DRV-015 | Offer timeout | Offer shown | Do nothing 20 s | Offer expired; counted as missed; 3 consecutive → auto-offline with notice | P1 | FR-DRV-08 |
| TC-DRV-016 | Race: two drivers accept | Admin forces same trip offers in test mode | Both accept simultaneously | One assigned; other gets "Offer no longer available" | P1 | NFR-DATA-02, FR-SYS-01 |
| TC-DRV-017 | Offer via push when WS down | WS blocked, push OK | Customer books | Offer arrives via push; accept works | P1 | FR-DRV-07 |
| TC-DRV-018 | Navigate to pickup | Assigned | Tap Navigate | Google Maps app opens with destination | P2 | FR-DRV-09 |
| TC-DRV-019 | Arrive outside geofence | 800 m away | Tap Arrived | Blocked; "GPS issue" path requires reason; flagged | P1 | FR-DRV-10 |
| TC-DRV-020 | Loading & pickup photo required | At pickup | Tap Picked up without photo | Blocked; with photo → IN_TRANSIT | P1 | FR-DRV-10 |
| TC-DRV-021 | Waiting timer | Arrived | Wait beyond free time | Timer shows accrual; final fare includes waiting line | P2 | DOC-16 §5 |
| TC-DRV-022 | Customer no-show | Arrived, customer unreachable | Wait 15 min, 2 calls, report | Trip CANCELLED (no-show); driver gets fee share in wallet | P1 | FR-DRV-13 |
| TC-DRV-023 | Delivery with correct code | At drop-off | Enter code, photo, confirm | DELIVERED; POD stored with location | P1 | FR-DRV-11 |
| TC-DRV-024 | Wrong code 5 times | At drop-off | Enter wrong codes | Attempts counted; after 5 → support path; no delivery | P1 | FR-DRV-11 |
| TC-DRV-025 | Cash confirmation | Cash trip delivered | Confirm amount | COMPLETED; wallet shows commission owed | P1 | FR-DRV-15 |
| TC-DRV-026 | Cash mismatch | Cash trip delivered | Enter different amount | Support case created; trip flagged | P2 | FR-DRV-15 |
| TC-DRV-027 | Cannot deliver | In transit | Report receiver absent with photo | DELIVERY_FAILED; ops ticket HIGH; instructions shown | P1 | FR-DRV-14 |
| TC-DRV-028 | Driver cancels before pickup | Assigned | Cancel with reason | Trip back to SEARCHING; cancellation counted in performance | P1 | FR-DRV-12 |
| TC-DRV-029 | Cannot cancel after pickup | IN_TRANSIT | Look for cancel | Not available; only "Can't deliver" | P2 | FR-DRV-12 |
| TC-DRV-030 | Offline trip execution | Assigned; then airplane mode | Arrive, load, picked up (photos), arrive, deliver offline; reconnect | Actions queued with client times; synced in order; server statuses & timestamps correct; photos uploaded | P1 | FR-DRV-16, FR-SYS-04 |
| TC-DRV-031 | Offline replay invalid | Customer cancelled while driver offline | Driver performs offline actions; reconnect | Server rejects with INVALID_STATE_TRANSITION; driver informed | P1 | FR-DRV-16 |
| TC-DRV-032 | App killed during trip | Active trip | Force-stop app; reopen | Trip state restored; location sharing resumes | P1 | X12 |
| TC-DRV-033 | Background location while screen off | Online | Lock screen 10 min while moving | Location updates continue per interval | P1 | FR-DRV-06, FR-SYS-03 |
| TC-DRV-034 | Mock location detection | Developer mock app | Run trip with mock GPS | Points flagged `is_mock`; ops alert | P2 | DOC-18 §9 |
| TC-DRV-035 | Earnings breakdown | Several trips completed | Open earnings | Totals = Σ trip breakdowns; commission % displayed | P1 | FR-DRV-17 |
| TC-DRV-036 | Wallet top-up | Negative balance | Top up 2,500 ETB via Chapa test | Balance updated after verification; ledger entry | P1 | FR-DRV-18 |
| TC-DRV-037 | Add payout method with OTP & cooling | — | Add bank account | OTP required; usable after 24 h; notification sent | P1 | FR-DRV-19 |
| TC-DRV-038 | Request payout | Balance ≥ 500 ETB, method active | Request | Payout PENDING → processed; wallet decreases | P2 | FR-DRV-18 |
| TC-DRV-039 | Document expiry reminders | Licence expiring in 7 days | Run job | Push + SMS reminder; renewal upload → PENDING | P2 | FR-DRV-21, FR-SYS-07 |
| TC-DRV-040 | SOS | On trip | Long-press SOS | URGENT ticket with location; ops alert on admin | P1 | FR-DRV-22 |
| TC-DRV-041 | Suspended driver | Admin suspends | Open app | Blocking screen with reason; wallet accessible | P1 | FR-AUTH-10 |
| TC-DRV-042 | Battery & data budget | Online 1 h on reference device | Measure | ≤ 8 %/h battery, ≤ 15 MB/h data | P2 | NFR-PERF-09/10 |
| TC-DRV-043 | Amharic default & layout | Language am | Navigate all screens | No clipped/overflow text; numbers & currency formatted | P1 | NFR-L10N-01 |
| TC-DRV-044 | Rate customer & job history | Trip completed | Rate customer 4 stars; open Jobs | Rating saved once; job listed with earning; performance screen updated | P2 | FR-DRV-20 |
| TC-DRV-045 | Vehicle change requires re-approval | Approved vehicle | Change plate | New data PENDING; old approved data still active; admin review switches | P3 | FR-DRV-23 |
| TC-DRV-046 | Class-specific onboarding | Category MOTORCYCLE (active in test) | Open vehicle documents & photos | Required list = class configuration (e.g. CARRIER_BOX photo, motorcycle licence class); CARGO_AREA not requested | P1 | FR-DRV-03 |
| TC-DRV-047 | Cargo space above category maximum | Category SEDAN | Enter cargo space 150×100×80 cm | Rejected with explanation of the category maximum | P2 | FR-DRV-03 |
| TC-DRV-048 | Offer item summary | Online, FURNITURE booking that fits | Receive offer | Service type, pieces, total weight, largest item, heaviest piece, handling icons and helpers shown | P1 | FR-DRV-07 |
| TC-DRV-049 | Express single pickup action | EXPRESS trip, at pickup | Tap "Picked up" with photo | START_LOADING and PICKED_UP both recorded in order; status IN_TRANSIT | P2 | FR-DRV-10 |
