# DOC-12 — Driver Mobile App Specification

| Field | Value |
|---|---|
| Document ID | DOC-12 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Mobile Application Architect / UI/UX Designer |
| App | **Telalaki Driver** · Android package `et.telalaki.driver` (A-01) · Flutter |
| Related | DOC-05 (FR-DRV), DOC-10, DOC-14, DOC-15, DOC-16, `diagrams/driver-journey.md` |

## Table of contents
1. Design priorities · 2. Navigation · 3. Screen inventory · 4. Screen specifications · 5. Onboarding, approval, suspension, reactivation · 6. Performance management (driver view) · 7. Background location & battery · 8. Offline-first trip execution · 9. Notifications · 10. Permissions · 11. Acceptance criteria

## 1. Design priorities
1. **Amharic default**, icon-led UI, minimal typing, large buttons (≥ 56 dp primary actions).
2. Usable while parked with one hand; **no interaction required while driving** except accepting offers (large accept target; audio cue).
3. Robust on weak networks (offline queue) and low-end phones.
4. Earnings transparency on every offer and trip.

## 2. Navigation
- Unauthenticated: Splash → Language → Phone → OTP.
- If driver status ≠ ACTIVE: **Onboarding stack** (checklist hub).
- If ACTIVE: **Home** (map + online toggle) with drawer/menu: Jobs, Earnings, Wallet & payouts, Vehicle & documents, Performance, Notifications, Support, Settings.
- Active trip: full-screen trip flow replaces Home until completion.

## 3. Screen inventory
| ID | Screen | FR |
|---|---|---|
| DS-01 | Splash / version check | FR-SYS-14 |
| DS-02 | Language | FR-DRV-01 |
| DS-03 | Phone | FR-AUTH-01 |
| DS-04 | OTP | FR-AUTH-01 |
| DS-05 | Onboarding checklist hub | FR-DRV-04 |
| DS-06 | Personal details + live selfie | FR-DRV-01, FR-AUTH-04 |
| DS-07 | Identity documents (ID/passport, licence) | FR-DRV-02 |
| DS-08 | Vehicle details | FR-DRV-03 |
| DS-09 | Vehicle documents & photos | FR-DRV-03 |
| DS-10 | Payout method (optional at onboarding) | FR-DRV-19 |
| DS-11 | Review & submit | FR-DRV-04 |
| DS-12 | Application status (pending / changes requested / rejected) | FR-DRV-04 |
| DS-13 | Home (map, online toggle, today summary, eligibility blockers) | FR-DRV-05/06 |
| DS-14 | Job offer (full screen) | FR-DRV-07/08, FR-SYS-16 |
| DS-15 | Trip — to pickup | FR-DRV-09, FR-DRV-16 |
| DS-16 | Trip — at pickup / loading (waiting timer, cargo check, photos) | FR-DRV-10/13 |
| DS-17 | Trip — in transit | FR-DRV-10 |
| DS-18 | Trip — at drop-off / proof of delivery (offline capable) | FR-DRV-11, FR-DRV-16 |
| DS-19 | Cash collection confirmation | FR-DRV-15 |
| DS-20 | Trip complete & rate customer | FR-DRV-20 |
| DS-21 | Cannot deliver / cancel / no-show flows | FR-DRV-12/13/14 |
| DS-22 | Jobs history & detail | FR-DRV-20 |
| DS-23 | Earnings (today/week/custom, per-trip breakdown) | FR-DRV-17 |
| DS-24 | Wallet (balance, limit, statement, top-up) | FR-DRV-18 |
| DS-25 | Payouts (methods, history, request) | FR-DRV-18/19 |
| DS-26 | Vehicle & documents (status, expiry, renew) | FR-DRV-21/23 |
| DS-27 | Performance & ratings | FR-DRV-20 |
| DS-28 | Notifications inbox | FR-SYS-06 |
| DS-29 | Support, tickets, SOS | FR-DRV-22 |
| DS-30 | Settings (language, battery optimisation guide, sessions, change phone, legal) | FR-AUTH-05/08 |
| DS-31 | Blocking states (suspended, deactivated, force update) | FR-AUTH-10 |

## 4. Screen specifications (key screens)
### DS-06 Personal details
Fields: full name (as on ID), date of birth (date picker; age ≥ 21 [BASELINE]), gender (optional), city (list), emergency contact name + phone. **Live selfie** via front camera (no gallery), face framing guide, retake allowed.

### DS-07 Identity documents
For each document: type selector, capture front/back with document frame overlay and glare/blur check (Laplacian variance threshold on device; warn if blurry), document number, expiry date (licence), licence class (select). Upload progress per file; resumable.

### DS-08 Vehicle details
Category (cards with illustration and capacity guidance: motorcycle, car, SUV/station wagon, cargo three-wheeler, pickup; trucks when active), make (list + other), model, year, colour (list), plate: region (list), code, number; load capacity kg; **measured cargo space L/W/H cm (mandatory)** with a class-specific measuring guide (carrier box inside; trunk with rear seat as used for deliveries; cabin with seats folded; bed length × width and safe load height); weather protection (closed box / cover); owner is me? (if no: owner name + authorisation letter in DS-09). Values above the category maximum are rejected with an explanation. **Telalaki jobs are goods only — never passengers** (shown in the driver terms).

### DS-09 Vehicle documents & photos
Documents and photos **required for the vehicle class** (from API-015, DOC-15 §2): e.g. libre, insurance (expiry required), inspection certificate (expiry required), owner authorisation (conditional). Photos with silhouette guides: FRONT and BACK always (plate visible); LEFT, RIGHT for cars, three-wheelers, pickups and trucks; CARGO_AREA (three-wheeler, pickup, trucks), TRUNK and INTERIOR_SEATS_FOLDED (car, SUV/wagon) or CARRIER_BOX (motorcycle). The verification officer checks the photos against the measured cargo space.

### DS-11 Review & submit
Checklist with ✓/✗ per item; consent checkboxes: driver terms, privacy notice, **commission & payment terms** (plain-language summary showing commission %); Submit.

### DS-12 Application status
States: PENDING_REVIEW ("We review within 48 hours"), CHANGES_REQUESTED (list rejected items with reason text per item + "Fix"), REJECTED (reason, support contact), ACTIVE (welcome + training checklist: app tour, safety rules, delivery code rules, cash rules).

### DS-13 Home
- Large **Go online / Go offline** toggle; when blocked show reason chips with action: "Document expired → Renew", "Wallet below limit → Top up", "Vehicle not approved".
- Today: trips, earnings, online time. Map with own position and (optional, later) demand hints.
- While online: persistent Android notification "Telalaki Driver — online"; connection indicator (green WS / amber push-only / red offline).

### DS-14 Job offer
Full-screen, high-priority alert sound + vibration, shown over lock screen (full-screen intent permission where granted). Content: **net earning** (large), pickup distance & ETA, trip distance, pickup area → drop-off area (no exact address before accept), **service type**, item summary (pieces, total weight, largest item L×W×H, heaviest piece, handling icons: fragile/upright/keep dry/two-person lift), helpers, photos (thumbnails), order reference (if any), payment method (cash/digital), "Larger vehicle — booked price" badge for a category upgrade, countdown ring 20 s. Offers are only sent for goods that fit the driver's registered vehicle. Buttons: **Accept** (large, green), Decline (secondary, optional reason). If another driver took it: "Offer no longer available".

### DS-15 To pickup
Map with route; customer first name, call button; pickup address + landmark note; "Navigate" → Google Maps deep link (`google.navigation:q=lat,lng`); "I've arrived" (enabled within 300 m; otherwise "Arrived (GPS issue)" requires reason). Cancel (reasons: VEHICLE_BREAKDOWN, EMERGENCY, CUSTOMER_REQUESTED, OTHER) with warning about performance impact.

### DS-16 At pickup / loading
Waiting timer (free time remaining, then accruing charge); **item checklist** (each line with quantity, size, weight and handling icons) and photos for checking; for service types without a loading step (e.g. Express) a single "Picked up" action records both events; buttons: "Start loading", "Picked up" (requires ≥ 1 photo, up to 5); "Cargo doesn't match" (proceed & report / cancel with reason); "Customer not here" (enabled after 15 min with call-attempt log via call button → no-show).

### DS-17 In transit
Navigate to drop-off; receiver name + call; "I've arrived" (geofence); "Can't deliver" → DS-21; SOS button.

### DS-18 Proof of delivery
Steps: (1) unload; (2) enter **4-digit code** (numeric pad; attempts shown; after 5 wrong → contact support); "Receiver has no code" → call customer; (3) delivery photo(s) ≥ 1; (4) optional signature pad; receiver name; (5) Confirm delivery. Works offline (code verified server-side on sync; if offline at this moment, app records the entered code and photos, marks "Delivered — syncing"; server rejects invalid code on sync → ops alert and driver notified).

> **Security note:** offline code entry cannot be validated immediately; the server always validates; driver instructions say not to leave goods until "Delivered ✓ confirmed" unless support authorises.

### DS-19 Cash confirmation
Shows amount to collect (`T`, large), "I received ETB X" button; "Different amount" → enter amount + note → support case.

### DS-23 Earnings
Period selector; totals: gross fares, commission, promo compensation, adjustments, net; per-trip list with breakdown modal; clear explanation of how commission is calculated.

### DS-24 Wallet
Balance (green positive = Telalaki owes you; red negative = you owe Telalaki), warning/blocking thresholds, statement entries (date, type, trip ref, amount), **Top up** (amount presets; Chapa checkout), payable vs held amounts.

### DS-25 Payouts
Methods (bank / telebirr / CBE Birr / M-PESA — availability per provider), add method requires OTP; 24 h cooling notice; request payout (min amount); history with status.

### DS-26 Vehicle & documents
Each document with status chip and expiry countdown; "Upload renewal"; vehicle change request flow.

### DS-29 Support & SOS
SOS button (long-press 2 s to avoid accidental trigger) → sends location + active trip to ops and shows emergency numbers (configurable via app-config) and "Ops will call you". Tickets same as customer.

## 5. Onboarding, approval, suspension, reactivation
Lifecycle and rules in DOC-15 §2 and §19. App behaviour per status:
| Status | App behaviour |
|---|---|
| REGISTERED | Checklist hub; can save partially; reminders after 24 h and 72 h |
| PENDING_REVIEW | Read-only submission; status screen |
| CHANGES_REQUESTED | Rejected items editable; re-submit |
| ACTIVE | Full access |
| SUSPENDED | Blocking screen with reason, end date if temporary, appeal via ticket; earnings & wallet still accessible |
| REJECTED / DEACTIVATED | Blocking screen; wallet & payout of remaining balance accessible |

## 6. Performance management (driver view)
Shows rating (last 50 trips), acceptance rate (30 d), cancellation rate (30 d), completion rate, on-time pickup %, compliments; thresholds and consequences explained (DOC-15 §19) in plain language; individual customer identities behind ratings are hidden.

## 7. Background location and battery
- Foreground service only while online; stops immediately when offline or app logged out.
- Adaptive intervals (DOC-17 §3).
- Battery-optimisation guidance screen per OEM (Tecno, Infinix, Itel, Samsung, Xiaomi etc. — the common devices are to be confirmed in field research) with deep links to settings.
- Auto-offline after 30 min without movement and no interaction [BASELINE] (prompt first).

## 8. Offline-first trip execution
- Local DB (drift) tables: `pending_events` (event_id, trip_id, type, payload, client_time, location, attempts), `pending_uploads` (file path, purpose, status), `cached_trip`.
- Sync service: on connectivity change and every 15 s; uploads files first, then events in order; on `409 INVALID_STATE_TRANSITION` marks event failed and shows banner with support action.
- UI shows sync status icon on each step ("Saved – waiting for network").

## 9. Notifications (driver)
| Event | Push | SMS | Inbox |
|---|---|---|---|
| offer.new (fallback when WS down) | ✓ (high-priority data) | – | – |
| trip.cancelled_by_customer | ✓ | – | ✓ |
| trip.reassigned (by admin) | ✓ | – | ✓ |
| application.approved / changes_requested / rejected | ✓ | ✓ | ✓ |
| document.expiring (30/14/7/1 d) | ✓ | ✓ (7, 1 d) | ✓ |
| wallet.below_warning / blocked | ✓ | ✓ (blocked) | ✓ |
| payout.succeeded / failed | ✓ | ✓ (failed) | ✓ |
| account.suspended / reactivated | ✓ | ✓ | ✓ |

## 10. Permissions
| Permission | Purpose | Timing |
|---|---|---|
| Fine location + foreground service (location type) | Tracking while online | Before first "Go online", with rationale |
| Notifications | Offers, alerts | Onboarding |
| Full-screen intent (Android 14+ special access) | Offer over lock screen | After approval, with explanation |
| Camera | Documents, cargo, POD | When capturing |
| Phone (dialer intent only, no permission) | Call customer | — |
| Background location | **Avoided**; only if Play review requires | — |

## 11. Acceptance criteria
1. Onboarding completed by test drivers in ≤ 20 min (NFR-USE-02).
2. Offer delivered and accepted within 20 s window in field tests on 3G/4G with ≥ 95 % success.
3. Full trip executable with network disabled from pickup to delivery; all events sync correctly when reconnected (TC-DRV-030…).
4. Battery and data budgets (NFR-PERF-09/10) met on reference device.
