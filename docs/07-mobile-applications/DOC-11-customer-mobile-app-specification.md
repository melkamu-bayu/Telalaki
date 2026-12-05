# DOC-11 — Customer Mobile App Specification

| Field | Value |
|---|---|
| Document ID | DOC-11 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Mobile Application Architect / UI/UX Designer |
| App | **Telalaki** · Android package `et.telalaki.customer` (A-01) · Flutter |
| Related | DOC-05 (FR-CUS), DOC-10 (API), DOC-14 (design system), DOC-15, `diagrams/customer-journey.md` |

## Table of contents
1. Scope · 2. Navigation structure · 3. Screen inventory · 4. Screen-by-screen specification · 5. Receipt layout · 6. Notifications · 7. Offline and error behaviour · 8. Permissions · 9. Technical notes · 10. Public tracking page · 11. Acceptance criteria

## 1. Scope
All customer-facing functions FR-AUTH-01…10 and FR-CUS-01…30 (except FR-CUS-29/30 which are SMS/web). MVP excludes F-36…F-38.

## 2. Navigation structure
- **Unauthenticated stack:** Splash → Language → Phone → OTP → Profile setup.
- **Main (bottom navigation, 3 tabs):** **Home** (map + booking) · **Trips** (active + history) · **Account**.
- An **active trip** replaces Home content with the tracking view and shows a persistent mini-bar on other tabs.
- Deep links: `telalaki://trips/{id}`, `telalaki://payments/return?payment_id=…`, `https://track.telalaki.et/…` (opens public page, not the app).

## 3. Screen inventory
| ID | Screen | FR |
|---|---|---|
| CS-01 | Splash / version check | FR-SYS-14 |
| CS-02 | Language selection | FR-CUS-01 |
| CS-03 | Phone entry | FR-AUTH-01 |
| CS-04 | OTP verification | FR-AUTH-01/02 |
| CS-05 | Profile setup (name, terms) | FR-CUS-01, FR-AUTH-04 |
| CS-06 | Home map with service tiles | FR-CUS-03, FR-CUS-31 |
| CS-07 | Location picker (search / pin / saved) | FR-CUS-03/04 |
| CS-08 | Goods: item list editor with size presets, photos | FR-CUS-05/06, FR-CUS-32 |
| CS-09 | Vehicle & price selection (fit results, helpers, floors) | FR-CUS-07/08/10, FR-SYS-16 |
| CS-10 | Receiver, payment, promo & order reference | FR-CUS-09/11/12, FR-CUS-33 |
| CS-11 | Booking review & confirm | FR-CUS-13 |
| CS-12 | Searching for driver | FR-CUS-15 |
| CS-13 | Active trip tracking (incl. delivery code, payment-method change) | FR-CUS-16/17/18/22/29 |
| CS-14 | Cancel booking sheet | FR-CUS-19 |
| CS-15 | Delivery summary & POD | FR-CUS-20 |
| CS-16 | Payment (checkout hand-off & result) | FR-CUS-21, FR-SYS-05 |
| CS-17 | Rate driver | FR-CUS-23 |
| CS-18 | Trips list (active, completed, cancelled) | FR-CUS-24 |
| CS-19 | Trip detail & receipt | FR-CUS-24/25, FR-CUS-33, FR-SYS-15 |
| CS-20 | Account | FR-CUS-01 |
| CS-21 | Edit profile | FR-CUS-01 |
| CS-22 | Saved places list & edit | FR-CUS-02 |
| CS-23 | Notifications inbox | FR-CUS-28, FR-SYS-06 |
| CS-24 | Support home & ticket list | FR-CUS-26 |
| CS-25 | New ticket / incident report | FR-CUS-26/27 |
| CS-26 | Ticket thread | FR-CUS-26 |
| CS-27 | Settings (language, sessions, change phone, delete account, legal) | FR-AUTH-05/08/09, FR-SYS-12 |
| CS-28 | Outstanding balance / unpaid trip | FR-CUS-14 |
| CS-29 | Blocking states (suspended, force update, maintenance, outside service area, booking not yet available) | FR-AUTH-10, FR-SYS-17 |
| CS-30 | What are you sending? (service type selection) | FR-CUS-31 |
| PW-01 | Public tracking page (public-web, receiver) — see §10 | FR-CUS-29/30 |

## 4. Screen-by-screen specification
Common states for every data screen (DOC-14 §8): **loading** (skeleton), **empty** (illustration + action), **error** (message + retry; offline variant), **success** (toast/snackbar or confirmation screen).

### CS-03 Phone entry
| Element | Spec |
|---|---|
| Field `phone` | Country prefix fixed `+251` (flag ET); numeric keypad; accepts `9XXXXXXXX` / `7XXXXXXXX` / with leading 0; live formatting `9XX XXX XXXX`; validation `^\+251[79]\d{8}$` after normalisation |
| Button | "Continue" disabled until valid |
| Links | Terms of Service, Privacy Notice (in selected language) |
| Errors | `RATE_LIMITED` → "Too many attempts. Try again in mm:ss"; network → offline banner |

### CS-04 OTP
6 single-digit boxes; Android SMS User Consent API autofill (no `READ_SMS` permission); resend countdown 60 s; 5 attempts; "Change number". On success → CS-05 or CS-06.

### CS-05 Profile setup
Fields: full name (required, 2–100, Latin/Ethiopic), email (optional), checkbox "I agree to Terms and Privacy Notice" (required, stores version). Button "Start".

### CS-06 Home map
- Map centred on current location (or city centre if permission denied) with a **"What are you sending?"** card showing the service tiles (CS-30): Express, Shopping, From a shop, Furniture, Appliance, Household items, Business goods, Other goods. Tapping a tile starts the booking with that service type's defaults; then "Where should we pick up?".
- Quick chips: saved places (Home, Shop…), last 3 used locations.
- Banner if outstanding balance (→ CS-28) or outside service area.
- FAB: recentre.

### CS-07 Location picker
- Tabs/sections: Search (autocomplete via API-018 with session token, results ≤ 5, recent searches), Pin on map (draggable centre pin, reverse-geocoded label, "Confirm this location"), Saved places.
- Landmark note field (≤ 200 chars, baseline "e.g. blue gate behind the church").
- Pickup contact (defaults to customer) editable.
- Validation: inside service area (API-017) else inline error "Telalaki is not yet available here".

### CS-08 Goods (item list)
The screen is a list of **item lines** (1–20) with an "Add item" button. It opens with the service type's default cargo category and preset, e.g. Express → one "Envelope" line. Totals (pieces, approximate weight) are shown at the bottom.

**Item line editor (bottom sheet):**
| Field | Type | Validation |
|---|---|---|
| Cargo category | Grid of icons (from API-016) filtered to the service type's defaults, "More" for all; prohibited categories shown greyed with info | Required |
| Description | Single line (e.g. "3-seat sofa") | 2–120 chars |
| Quantity | Stepper | 1–999 |
| Size | **Preset chips**: Envelope · Small box · Medium box · Large box (from the service type), or "Enter size" → L/W/H cm | Dimensions required for categories flagged `requires_dimensions`; 1–2,000 cm each |
| Weight per piece | kg with one decimal; pre-filled maximum from the preset | > 0, ≤ 40,000 kg |
| Handling | Toggles: Fragile, Keep upright, Keep dry, Needs two people to lift | — |

**Booking level:**
| Field | Type | Validation |
|---|---|---|
| Description (optional) | Multiline | ≤ 500 chars |
| Photos | Up to 5; camera or gallery; client compression ≤ 1600 px, JPEG q80 | ≤ 10 MB each; **≥ 1 required** if any item category requires a photo (`PHOTO_REQUIRED`) |
| Prohibited goods declaration | Checkbox with link to list | Required |

Actions: duplicate a line, delete a line (confirm). Helper text explains that sizes decide which vehicles can carry the goods, and that photos help drivers.

### CS-09 Vehicle & price selection
- Calls API-037 once; list of **active** categories with illustration, capacity guide (e.g. "Car — fits boxes up to 100 cm"), ETA to pickup, **total price**. Unsuitable categories are disabled with a plain-language reason from the reason codes, e.g. "Too large for a motorcycle" (`ITEM_TOO_LARGE`), "Furniture can't go by car" (`CATEGORY_NOT_ALLOWED`), "Needs a covered vehicle" (`HANDLING_NOT_SUPPORTED`), with a link to edit items.
- If no category is suitable (`NO_SUITABLE_VEHICLE`): explanation and "Edit items" / "Contact support".
- Recommended category (cheapest suitable) pre-selected with badge.
- **Helpers** stepper (0–max of the category) shown only for service types that offer helpers; suggested when an item needs two people. **Floors without lift** at pickup and drop-off (0–50) when `features.floor_carry` is on. Changes re-quote, debounced 500 ms.
- "Price details" expands breakdown lines.
- Quote expiry countdown shown in last 2 minutes; expired → auto-refresh with notice if price changed.

### CS-10 Receiver, payment & promo
- Receiver: "I will receive it" toggle; otherwise name + phone (validated) + pick from contacts (permission only when tapped).
- Payment: radio Cash / Digital (shows logos: telebirr, CBE Birr, cards — "via Chapa"); explanation "You pay after delivery".
- Promo code field → API-038; success shows discount line.
- **Order reference** (optional, ≤ 64 chars, e.g. a shop's order number) — shown later in history, on the receipt and to the driver.

### CS-11 Review & confirm
Summary: route mini-map, addresses + landmarks, cargo summary, vehicle, helpers, receiver, payment method, total, cancellation policy summary link. Button **"Book now"** (sends Idempotency-Key; disabled while in-flight). Errors: `ACTIVE_TRIP_EXISTS`, `UNPAID_TRIP_EXISTS` → CS-28, `QUOTE_EXPIRED` → re-quote.

### CS-12 Searching
Animated radar on map at pickup, elapsed timer, messages rotating ("Contacting nearby drivers…"); "Cancel request" (free). Outcome: → CS-13 on assignment; `NO_DRIVER_FOUND` → dialog with "Try again", "Choose another vehicle", "Contact support".

### CS-13 Active trip tracking
- Map: pickup/drop-off markers, route polyline, driver marker with heading, ETA chip.
- Bottom sheet: status stepper (Assigned → Arrived → Loading → In transit → Arrived → Delivered; the Loading step is hidden for service types without a loading step, e.g. Express); driver card (photo, first name, rating, vehicle make/model/colour, **plate number in large type**), buttons Call driver, Share tracking link, Support.
- **Delivery code** card (4 digits, large, copy/share) with note "Share this code only with the person receiving the goods".
- Waiting-charge indicator after free time.
- Pickup photos visible after `IN_TRANSIT`.
- "Location delayed" banner if last update > 60 s.
- Allowed actions driven by `allowed_actions` (API-041).

### CS-14 Cancel sheet
Reason radio list (required), fee preview from API-042 ("A cancellation fee of ETB 50 applies because…"), confirm button in destructive style.

### CS-15 Delivery summary & POD
Delivered time, delivery photo(s), receiver name, method (code/override), map point, total due, "Pay now" (digital) or "Paid in cash" status, "Report a problem" (≤ 72 h).

### CS-16 Payment
1. Shows amount and method → "Pay ETB 1,158" → API-046 → opens Chapa checkout in Chrome Custom Tab.
2. On return deep link or tab close → polls API-047 every 2 s up to 60 s, then "We're confirming your payment" with refresh.
3. Success screen (animated check, receipt button); failure screen with reason and Retry / Change method (if allowed).

### CS-17 Rate driver
1–5 stars (required), tags (positive: "On time", "Careful with goods", "Polite"; negative: "Late", "Rude", "Damaged goods", "Overcharged"), comment ≤ 500, Submit / Skip. Rating < 3 suggests opening a ticket.

### CS-18 / CS-19 Trips & detail
Filters: Active · Completed · Cancelled. Item: reference, date, route summary, vehicle, amount, status chip. Detail: timeline, map, cargo, driver, payment, POD, receipt (PDF view/share via API-048), "Book again" (pre-fills locations and cargo).

### CS-22 Saved places
List with type icons; add/edit uses CS-07 components; max 20; delete with confirm.

### CS-24…26 Support
Help topics (FAQ, static per language) → "Contact us" (phone call to support number from app-config) → tickets list with status chips → new ticket (type, related trip picker, subject, description, ≤ 3 photos) → thread view with replies and status.

### CS-27 Settings
Language switch (instant), active sessions list with revoke, notification preferences (marketing opt-in only — transactional cannot be disabled), legal documents, "Delete my account" (explains consequences, requires OTP).

### CS-28 Outstanding balance
Lists unpaid trips/fees with amounts and "Pay now"; blocks booking until cleared.

### CS-29 Blocking states
Force update (store link), maintenance (message from app-config), suspended (reason + support call), outside service area (map of coverage).

## 5. Receipt layout (PDF, en/am)
Header: Telalaki legal name, address, TIN (Q-01, Q-04), receipt number = trip reference, issue date. Body: pickup/drop-off, date-time, service type, order reference (if any), item summary (pieces and descriptions), vehicle category, driver name & plate, fare breakdown lines (incl. handling, helpers, floor carry and approved fees), discount, service fee, **VAT line if enabled** (DOC-16 §12), total, payment method & provider reference. Footer: support contacts, "This receipt was generated electronically". Fiscal-receipt requirements to be confirmed with tax advisor (Q-04).

## 6. Notifications (customer)
| Event code | Push | SMS | Inbox |
|---|---|---|---|
| trip.driver_assigned | ✓ | – | ✓ |
| trip.driver_arrived | ✓ | ✓ (if app not active within 2 min) | ✓ |
| trip.picked_up | ✓ | – | ✓ |
| trip.arrived_dropoff | ✓ | – | ✓ |
| trip.delivered | ✓ | – | ✓ |
| trip.no_driver_found | ✓ | – | ✓ |
| trip.cancelled_by_driver (re-searching) | ✓ | – | ✓ |
| payment.succeeded / failed | ✓ | – | ✓ |
| payment.reminder | ✓ | ✓ (6 h, 23 h) | ✓ |
| ticket.replied | ✓ | – | ✓ |
| account.suspended | ✓ | ✓ | ✓ |
Receiver (SMS only): `receiver.trip_assigned` (tracking link + code), `receiver.driver_near`.

## 7. Offline and error behaviour
- Global connectivity listener → top banner "No internet connection"; booking actions disabled; trip view shows last known data with timestamp.
- Requests retried automatically (GET only) with back-off; mutations show retry buttons (idempotent keys preserved).
- Session expiry → silent refresh; refresh failure → login screen preserving intended route.

## 8. Permissions
| Permission | When requested | If denied |
|---|---|---|
| Location (while in use) | On Home first open, with rationale screen | Manual search/pin works |
| Camera / Photos | When adding cargo photos | Gallery picker / skip |
| Notifications (Android 13+) | After first booking confirmation | Inbox only |
| Contacts | Only when "pick from contacts" tapped | Manual entry |

## 9. Technical notes
- Shared `telalaki_core` & `telalaki_ui` packages; Riverpod providers per feature; go_router guarded routes.
- Map: `google_maps_flutter`; marker interpolation for smooth driver movement.
- Realtime: WS subscription to `trip:{id}` while trip view open; REST polling fallback every 10 s if WS down.
- Analytics events per DOC-03 §7 sent to backend in batches.
- App size budget NFR-PERF-08; Amharic font bundled (Noto Sans Ethiopic subset).

## 10. Appendix — Public tracking page (PW-01, `public-web`)
Opened from the receiver SMS link `https://track.telalaki.et/t/{token}` (no login, mobile-first, en/am auto-detected with switch).
Shows: trip status, live vehicle position on map (WS `trip.location` via public token), ETA, driver first name, vehicle make/colour/**plate**, Telalaki support number, instruction "Give the 4-digit code only after checking your goods". Does **not** show customer name/phone, cargo value or addresses beyond the drop-off map point. After delivery: "Delivered at hh:mm" with delivery photo thumbnail until the link expires, 1 h after the trip ends (then "This link has expired"). The customer keeps the proof of delivery in the app (FR-CUS-20). States: loading, expired, invalid, error. Data: API-055 (FR-CUS-29/30).

## 11. Acceptance criteria
1. All CS screens implemented in en and am with all four states.
2. End-to-end booking (TC-CUS-001…) passes on reference low-end device.
3. No business rule duplicated client-side beyond input validation; all actions follow `allowed_actions`.
4. Accessibility checks (DOC-14 §9) pass.
