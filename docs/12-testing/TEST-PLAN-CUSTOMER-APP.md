# Test Plan — Customer Mobile App

| Field | Value |
|---|---|
| Document ID | TP-CUS |
| Version | 1.0.0 · 2026-12-05 |
| Owner | QA Engineer |
| Scope | DOC-11 screens CS-01…CS-29; FR-AUTH, FR-CUS |
| Environment | Staging, Android reference devices (DOC-19 §10), Chapa test mode |

Status for all cases: **Not run**.

| ID | Scenario | Preconditions | Steps | Expected results | Priority | Req |
|---|---|---|---|---|---|---|
| TC-CUS-001 | First-time registration with valid phone | App installed, no account | 1. Choose Amharic 2. Enter 0911234567 3. Enter received OTP 4. Enter name, accept terms | Phone normalised to +251911234567; OTP accepted; profile created; Home shown in Amharic | P1 | FR-AUTH-01, FR-CUS-01, FR-AUTH-04 |
| TC-CUS-002 | Invalid phone number | — | Enter 0811234567 | Continue disabled; inline error | P2 | FR-AUTH-01 |
| TC-CUS-003 | Wrong OTP 5 times | OTP requested | Enter wrong code 5× | Error each time with remaining attempts; after 5th, must request new OTP | P1 | FR-AUTH-02 |
| TC-CUS-004 | OTP resend rate limit | — | Request OTP 4 times in 15 min | 4th blocked with `RATE_LIMITED` and wait time | P1 | FR-AUTH-02, FR-SYS-08 |
| TC-CUS-005 | Expired OTP | OTP requested 6 min ago | Enter code | `OTP_EXPIRED` message; resend available | P2 | FR-AUTH-02 |
| TC-CUS-006 | Save a place | Logged in | Account → Saved places → Add → pin → label "Shop" → landmark → Save | Place listed; appears as quick chip on Home | P2 | FR-CUS-02, FR-CUS-03 |
| TC-CUS-007 | Pickup outside service area | Service area = Addis Ababa | Select pin in Adama | Error "not available here"; cannot continue | P1 | FR-CUS-04, FR-CUS-03 |
| TC-CUS-008 | Cargo validation | On cargo screen | Leave description empty; weight 0; uncheck declaration | Inline errors; Continue disabled | P1 | FR-CUS-05 |
| TC-CUS-009 | Cargo photos upload & compression | Camera permission granted | Add 5 photos (≥ 5 MB each) | Each compressed ≤ 1600 px; uploads complete; 6th blocked | P2 | FR-CUS-06 |
| TC-CUS-010 | Capacity filtering | Weight 2,000 kg | Open vehicle selection | THREE_WHEELER & PICKUP disabled with reason; LIGHT_TRUCK recommended | P1 | FR-CUS-07 |
| TC-CUS-011 | Quote breakdown | Valid inputs | Open price details | Lines sum to total; matches admin simulator for same inputs | P1 | FR-CUS-10, BR-03, FR-SYS-02 |
| TC-CUS-012 | Quote expiry | Quote shown | Wait 10 min; tap Book | `QUOTE_EXPIRED` handled: new quote fetched, change shown before booking | P2 | FR-CUS-10 |
| TC-CUS-013 | Promo code valid / invalid | Active promo FIRST50 | Enter FIRST50; then enter XXX | Discount line appears; invalid shows `PROMO_INVALID` | P2 | FR-CUS-12 |
| TC-CUS-014 | Successful booking (digital) | Driver simulator online nearby | Complete booking with Digital | Trip SEARCHING; driver assigned within timeout; driver card with plate visible | P1 | FR-CUS-13, FR-CUS-16, FR-CUS-11, FR-SYS-01 |
| TC-CUS-015 | Double tap on Book | — | Tap Book twice rapidly | One trip created (idempotency) | P1 | FR-CUS-13 |
| TC-CUS-016 | Second booking while active | Active trip exists | Try new booking | `ACTIVE_TRIP_EXISTS` message | P1 | FR-CUS-14 |
| TC-CUS-017 | Booking with unpaid trip | Delivered digital trip unpaid | Try new booking | Redirect to outstanding balance (CS-28) | P1 | FR-CUS-14 |
| TC-CUS-018 | Free cancel while searching | Trip SEARCHING | Cancel → reason → confirm | Trip CANCELLED, fee 0, promo released | P1 | FR-CUS-15 |
| TC-CUS-019 | Cancel after grace with fee | Assigned > 2 min, driver not late | Open cancel | Fee preview 50 ETB [placeholder]; confirm → outstanding balance created | P1 | FR-CUS-19 |
| TC-CUS-020 | Fee waived when driver late | Driver > 10 min later than ETA | Cancel | Fee 0 shown and applied | P2 | FR-CUS-19 |
| TC-CUS-021 | Live tracking updates | Trip IN_TRANSIT; simulator moving | Observe map 2 min | Marker moves smoothly; ETA updates; updates ≤ 10 s apart | P1 | FR-CUS-18 |
| TC-CUS-022 | Location delayed banner | Simulator stops sending | Wait 70 s | "Location delayed" banner shown; disappears on resume | P2 | FR-CUS-18 |
| TC-CUS-023 | Call driver | Trip assigned | Tap Call | Native dialer opens with driver number | P2 | FR-CUS-17 |
| TC-CUS-024 | Delivery code visible & shareable | Trip assigned | View code card; Share | 4-digit code shown; share sheet text in selected language | P1 | FR-CUS-29 |
| TC-CUS-025 | View POD | Trip delivered | Open delivery summary | Photo, time, receiver name, method, map point shown | P1 | FR-CUS-20 |
| TC-CUS-026 | Pay digitally — success | Delivered, Digital | Pay now → Chapa test success | Payment SUCCEEDED after server verify; trip COMPLETED; receipt available | P1 | FR-CUS-21 |
| TC-CUS-027 | Pay digitally — failure then retry | Delivered | Fail in checkout; retry success | First FAILED; second SUCCEEDED; only one success recorded | P1 | FR-CUS-21 |
| TC-CUS-028 | Payment return without webhook | Webhook blocked in staging | Complete payment | App shows "confirming"; verify job marks SUCCEEDED within 5 min | P1 | FR-SYS-05 |
| TC-CUS-029 | Switch Digital → Cash before delivery | Trip IN_TRANSIT | Change method | Driver notified; trip payment_method CASH | P3 | FR-CUS-22 |
| TC-CUS-030 | Rate driver | Trip COMPLETED | 5 stars + tag | Rating saved once; second attempt blocked | P2 | FR-CUS-23, FR-SYS-11 |
| TC-CUS-031 | Receipt PDF in Amharic | Language am | Open receipt | PDF renders Ethiopic correctly; amounts match | P2 | FR-CUS-25, FR-SYS-15 |
| TC-CUS-032 | History filters | Mixed trips | Filter Completed/Cancelled | Correct lists; pagination works | P3 | FR-CUS-24 |
| TC-CUS-033 | Create support ticket linked to trip | Completed trip | Support → New → choose trip → submit with photo | Ticket created with reference; visible in admin queue | P2 | FR-CUS-26 |
| TC-CUS-034 | Incident within 72 h / after | Delivered 10 h ago / 80 h ago | Report problem | Allowed / disallowed with message | P2 | FR-CUS-27 |
| TC-CUS-035 | Push notifications per status | App in background | Run trip through statuses | Push for each event in DOC-11 §6; inbox entries | P1 | FR-CUS-28, FR-SYS-06 |
| TC-CUS-036 | Offline mode | Trip active | Disable network | Offline banner; last data with timestamp; actions disabled; recovers on reconnect | P2 | DOC-11 §7 |
| TC-CUS-037 | Suspended customer | Admin suspends | Open app | Suspension screen; booking impossible | P1 | FR-AUTH-10 |
| TC-CUS-038 | Force update | min version > app version | Open app | Force update screen with store link | P2 | FR-SYS-14 |
| TC-CUS-039 | Language switch | — | Switch en ↔ am in settings | All visible strings switch; no clipping at 200 % font | P1 | BR-13, NFR-L10N-01, FR-SYS-12 |
| TC-CUS-040 | Accessibility screen reader | TalkBack on | Complete booking | All controls announced with labels; logical order | P2 | NFR-ACC-01 |
| TC-CUS-041 | Account deletion request | — | Settings → Delete → OTP | Request recorded; logout; personal data anonymised after retention job | P2 | FR-AUTH-09 |
| TC-CUS-042 | Receiver SMS & public tracking | Receiver ≠ customer | Driver assigned | Receiver gets SMS with link + code; page shows plate & live location, no customer data; link expires after completion + 1 h | P1 | FR-CUS-29/30, FR-CUS-09 |
| TC-CUS-043 | View and revoke sessions | Logged in on 2 devices | Settings → Sessions → revoke other device | Other device logged out on next request | P3 | FR-AUTH-05 |
| TC-CUS-044 | Change phone number | Access to old and new SIM | Settings → Change phone → OTP to both | Phone updated; old sessions revoked; notification to old number | P3 | FR-AUTH-08 |
| TC-CUS-045 | Helpers option pricing | Feature flag on | Select 2 helpers | Price increases by 2 × helper fee; driver offer shows helpers | P2 | FR-CUS-08 |
