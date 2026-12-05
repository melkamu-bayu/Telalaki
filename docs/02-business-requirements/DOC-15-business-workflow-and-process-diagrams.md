# DOC-15 — Business Workflows and Process Diagrams

| Field | Value |
|---|---|
| Document ID | DOC-15 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Business Analyst / Solution Architect |
| Related | DOC-05 (FR), DOC-16 (money rules), DOC-10 (API), `diagrams/*-journey.md` |

All timing values are **[BASELINE]** system settings (DOC-13 §11). From v1.2.0, waiting and stuck-trip times are set **per service type** and are [PLACEHOLDER — NOT FOR PRODUCTION] until pilot calibration. Telalaki carries **goods only**, never passengers (D-13).

## Table of contents
1. Customer registration · 2. Driver registration and verification · 3. Trip status model · 4. Vehicle approval · 5. Transport request and price calculation · 6. Driver matching · 7. Driver acceptance · 8. Pickup and cargo loading · 9. Transport tracking · 10. Delivery confirmation · 11. Payment processing · 12. Earnings and commission · 13. Driver payout · 14. Cancellation and refund · 15. Delivery failure and return · 16. Exception scenarios · 17. Complaints and disputes · 18. Incident (damage/loss) handling · 19. Driver suspension and performance management · 20. Document expiry

## 1. Customer registration and verification
```mermaid
flowchart TD
    A[Open app → choose language] --> B[Enter phone number]
    B --> C{Valid ET mobile?}
    C -- no --> B
    C -- yes --> D[POST otp/request]
    D --> E{Rate limit OK?}
    E -- no --> E1[Show wait time] --> B
    E -- yes --> F[SMS OTP sent]
    F --> G[Enter 6-digit code]
    G --> H{Code valid & not expired?}
    H -- no, attempts < 5 --> G
    H -- no, attempts = 5 --> B
    H -- yes --> I{Customer profile exists?}
    I -- yes --> K[Home]
    I -- no --> J[Enter full name, accept Terms & Privacy] --> K
```
Rules: FR-AUTH-01…03; Terms version accepted is stored. Suspended users see suspension screen (FR-AUTH-10).

## 2. Driver registration and verification
```mermaid
flowchart TD
    A[Phone + OTP] --> B[Personal details + live selfie]
    B --> C[Identity docs: ID/passport, licence]
    C --> D[Vehicle: category, details, plate, capacity]
    D --> E[Vehicle docs: libre, insurance, inspection + 4 photos]
    E --> F[Payout method optional at this stage]
    F --> G[Review checklist → Submit]
    G --> H[Status PENDING_REVIEW · SMS + push]
    H --> I[Verification officer reviews each document]
    I --> J{All mandatory docs approved & vehicle approved?}
    J -- some rejected --> K[CHANGES_REQUESTED with reasons] --> L[Driver re-uploads] --> H
    J -- fraud / ineligible --> M[REJECTED with reason]
    J -- yes --> N[Ops/Verification approves → ACTIVE]
    N --> O[Welcome notification + training checklist]
```
Driver statuses: `REGISTERED → PENDING_REVIEW → (CHANGES_REQUESTED ↔ PENDING_REVIEW) → ACTIVE | REJECTED`; `ACTIVE ↔ SUSPENDED`; `ACTIVE/SUSPENDED → DEACTIVATED`. Review SLA 48 h (OBJ-7). Optional in-person verification (vehicle inspection at hub) is a configurable checklist item.

**Mandatory documents [DECISION; configurable — legal confirmation Q-02 before pilot; police clearance optional per Q-12]:** national ID or passport; driving licence of a class valid for the vehicle category; vehicle libre; valid insurance certificate; valid annual inspection certificate; owner authorisation letter if owner ≠ driver. Optional: TIN certificate, police clearance, operator licence.

**Per vehicle class (v1.2.0):** the required documents and photos are configured per vehicle category (`required_documents`, `required_photos`):
- **Motorcycle:** driving licence of the motorcycle class, libre, insurance; photos FRONT, BACK and CARRIER_BOX (closed box mandatory).
- **Sedan and SUV/wagon:** licence, libre, insurance, inspection; photos FRONT, BACK, LEFT, RIGHT, TRUNK and INTERIOR_SEATS_FOLDED.
- **Cargo three-wheeler, pickup and trucks:** as listed above, with CARGO_AREA.

Passenger cars and motorcycles are activated per city only after the legal gates Q-17/Q-18.

## 3. Trip status model (authoritative)
```mermaid
stateDiagram-v2
    [*] --> SEARCHING: customer confirms booking
    SEARCHING --> DRIVER_ASSIGNED: driver accepts / admin assigns
    SEARCHING --> NO_DRIVER_FOUND: matching exhausted
    SEARCHING --> CANCELLED: customer / admin cancels
    DRIVER_ASSIGNED --> ARRIVED_AT_PICKUP: driver within geofence
    DRIVER_ASSIGNED --> SEARCHING: driver cancels / admin unassigns (re-dispatch)
    DRIVER_ASSIGNED --> CANCELLED: customer / admin cancels
    ARRIVED_AT_PICKUP --> LOADING: start loading
    ARRIVED_AT_PICKUP --> CANCELLED: customer cancels (fee) / no-show (fee)
    ARRIVED_AT_PICKUP --> SEARCHING: driver cancels (vehicle unsuitable…) 
    LOADING --> IN_TRANSIT: picked up + photo
    LOADING --> CANCELLED: customer cancels (fee) / admin
    IN_TRANSIT --> ARRIVED_AT_DROPOFF: driver within geofence
    ARRIVED_AT_DROPOFF --> DELIVERED: POD captured
    ARRIVED_AT_DROPOFF --> DELIVERY_FAILED: cannot deliver
    IN_TRANSIT --> DELIVERY_FAILED: cannot deliver (incident / address unreachable)
    DELIVERY_FAILED --> ARRIVED_AT_DROPOFF: retry agreed
    DELIVERY_FAILED --> RETURNING: return to pickup decided
    DELIVERY_FAILED --> DELIVERED: admin resolves with alternative receiver
    RETURNING --> RETURNED: returned + proof
    DELIVERED --> COMPLETED: payment PAID (cash confirmed / digital verified) or WAIVED
    RETURNED --> COMPLETED: return fare settled
    COMPLETED --> [*]
    CANCELLED --> [*]
    NO_DRIVER_FOUND --> [*]
```
| Status | Meaning | Who triggers | Customer can | Driver can |
|---|---|---|---|---|
| SEARCHING | Matching in progress | Customer/System | Cancel (free) | — |
| DRIVER_ASSIGNED | Driver heading to pickup | Driver/Admin | Track, call, cancel (fee rules) | Arrive, cancel |
| ARRIVED_AT_PICKUP | Driver at pickup (≤ 300 m) | Driver | Call, cancel (fee) | Start loading, report no-show, cancel |
| LOADING | Cargo being loaded; waiting clock | Driver | Call | Picked up |
| IN_TRANSIT | Cargo on board | Driver | Track, report issue | Arrive at drop-off, cannot deliver |
| ARRIVED_AT_DROPOFF | At destination | Driver | Share code with receiver | Deliver, cannot deliver |
| DELIVERED | POD complete | Driver | Pay (digital), rate | Confirm cash, rate |
| COMPLETED | Payment settled | System | Receipt, rate, report incident (≤ 72 h) | Rate |
| CANCELLED | Terminal | Any | — | — |
| NO_DRIVER_FOUND | Terminal | System | Rebook (one tap) | — |
| DELIVERY_FAILED | Exception, ops involved | Driver/Admin | Talk to support | Follow instructions |
| RETURNING / RETURNED | Goods going back / back at pickup | Driver | Track | Return proof |

Transition guards (enforced in `bookings` service): role permission, current status, geofence (arrival events; override allowed with reason when GPS accuracy poor — flagged), required payload (photos, code), optimistic version.

## 4. Vehicle approval
1. Driver submits vehicle + documents + photos.
2. Verification officer checks: plate matches libre; category matches vehicle type and declared capacity (≤ category max); **measured cargo space L×W×H and weather protection plausible from the photos and ≤ category maximums** (these values drive the fit rules at offer time); insurance and inspection valid ≥ 30 days; photos clear and match colour/plate; owner authorisation if owner ≠ driver; plate not active on another driver (DB unique).
3. Approve → `APPROVED` (driver may set as active vehicle) / Reject with reason codes (`BLURRY_IMAGE`, `EXPIRED`, `MISMATCH`, `INVALID_CATEGORY`, `SUSPECTED_FRAUD`, `OTHER`).
4. Changes to plate/category/capacity create a re-approval; old approved data remains active until decision (FR-DRV-23).

## 5. Customer transport request and price calculation
```mermaid
sequenceDiagram
    autonumber
    actor C as Customer
    participant App as Customer App
    participant API as Backend
    participant G as Google Routes
    C->>App: Set pickup & drop-off (search / pin / saved)
    App->>API: service-area check
    C->>App: Service type, item lines (presets or dimensions), photos, helpers, receiver, order reference
    App->>API: POST /quotes
    API->>API: validate inputs, service area, fit rules F1–F7 per active category (§6.1)
    API->>G: computeRoutes(pickup, dropoff)
    G-->>API: distance, duration, polyline
    API->>API: pricing engine per suitable category (DOC-16 §3) + promo
    API-->>App: options: suitable with totals, breakdown, expiry 10 min; unsuitable with reason code
    C->>App: Choose category & payment method → Confirm
    App->>API: POST /trips (Idempotency-Key)
    API->>API: checks: quote valid & unused, no active/unpaid trip, customer ACTIVE
    API-->>App: 201 trip SEARCHING
    API--)C: Receiver SMS sent on assignment (not yet)
```

## 6. Driver matching (D-08)
**Candidate filter** (Redis + DB):
1. Online (heartbeat < 60 s), status `ACTIVE`, `current_trip_id IS NULL`, no pending offer.
2. Active vehicle `APPROVED`, category **equal** to the booked category, and the **driver's own vehicle passes fit rules F1–F7** (§6.1) with its registered cargo space and capacity. Optional **category upgrade** (`dispatch.allow_category_upgrade`, default **off**): after round 1 fails, drivers of a larger suitable category may receive the offer at the **booked price**, with their earning shown.
3. Wallet above blocking limit; no expired mandatory document.
4. Within radius of pickup: round 1 = 3 km, round 2 = 6 km, round 3 = 10 km.
5. Not previously offered this trip; not blocked by this customer (post-MVP).

**Score** (higher is better):
`score = 0.60 × (1 − pickup_distance/radius) + 0.15 × (rating − 1)/4 + 0.15 × acceptance_rate_30d + 0.10 × idle_time_factor` (idle factor = min(1, minutes since last trip / 60)) — weights [BASELINE], configurable.

**Offer process:** sequential — top driver gets an exclusive offer for 20 s; on decline/timeout next driver; up to 5 drivers per round; 3 rounds; maximum search time 5 min. Customer sees "Searching…" with elapsed time and can cancel.
```mermaid
flowchart TD
    S[Trip SEARCHING] --> R[Round r: radius R_r]
    R --> Q[Query & score candidates]
    Q --> H{Candidates left in round?}
    H -- no --> N{r < 3 and time < 5 min?}
    N -- yes --> R2[r = r + 1, expand radius] --> R
    N -- no --> X[NO_DRIVER_FOUND → notify customer, suggest other category/time; release promo]
    H -- yes --> O[Send offer to best candidate, 20 s timer]
    O --> D{Response}
    D -- accept & still SEARCHING --> A[DRIVER_ASSIGNED]
    D -- decline / timeout --> M[Record outcome → next candidate] --> H
    D -- accept but trip no longer available --> V[Reply OFFER_NO_LONGER_AVAILABLE]
```
Admin can manually assign at any time during SEARCHING (FR-ADM-TRP-02); manual assignment sends a mandatory-acknowledge notification to the driver. The manual-assign list shows only drivers whose vehicle passes the fit rules. An admin may override F2–F7 with a mandatory reason, for example when the driver confirms extra capacity; the override is audited and flagged on the trip. **F1 (category not allowed) can never be overridden**, so a motorcycle can never be assigned furniture.

Per-class search radii: `dispatch.radii_km` may hold overrides per vehicle class (e.g. motorcycles 2 → 4 → 7 km [PLACEHOLDER]). Route distance and ETA for motorcycles use the Google Routes `TWO_WHEELER` travel mode if supported for Ethiopia [TO VERIFY, DOC-17 §2], otherwise `DRIVE`.

### 6.1 Goods-to-vehicle fit rules (D-15)
The rules are evaluated by the server only:
- **at quote time**, against each active vehicle category's maximums
- **at offer and assignment time**, against the candidate driver's own registered vehicle (cargo space L×W×H, capacity, weather protection)

A category or vehicle is suitable only if **all** rules pass. Results are returned with reason codes and shown to customers in plain language.

| Rule | Check | Reason code |
|---|---|---|
| F1 Category allowed | Every item's cargo category is allowed for the vehicle category (fit matrix, FR-ADM-CFG-08) | `CATEGORY_NOT_ALLOWED` |
| F2 Total weight | Σ(weight per piece × quantity) ≤ capacity | `WEIGHT_EXCEEDED` |
| F3 Single item weight | Heaviest piece ≤ `max_single_item_weight_kg` | `ITEM_TOO_HEAVY` |
| F4 Item dimensions | Each item fits the cargo space with rotation allowed (item dimensions sorted descending ≤ space dimensions sorted descending). If **keep upright**, the item's height must be ≤ the space height and its footprint must fit length × width. Open beds use `max_load_height_cm` as the height. | `ITEM_TOO_LARGE` |
| F5 Total volume | Σ(item volume × quantity) ≤ cargo volume × fill factor (`fit.volume_fill_factor`, 0.6 [PLACEHOLDER]) | `VOLUME_EXCEEDED` |
| F6 Pieces | Σ quantity ≤ `max_pieces` | `TOO_MANY_PIECES` |
| F7 Handling | **Keep dry** needs a weather-protected space or a declared cover; **two-person lift** needs helpers ≥ 1 or the customer's confirmation that two people load at both ends | `HANDLING_NOT_SUPPORTED` |

Items without entered dimensions use their size preset; an item of a category flagged `requires_dimensions` cannot be quoted without dimensions. F5 is a conservative heuristic, not three-dimensional packing. The safety nets are:
- mandatory photos for large goods (FR-CUS-06)
- the driver's check at pickup with `CARGO_MISMATCH` and no penalty (§8)
- re-pricing exception E3 (DOC-16 §4)

**Default fit matrix (F1) [seed; editable in Admin]:**

| Cargo category | Motorcycle | Sedan | SUV/wagon | Three-wheeler | Pickup | Trucks |
|---|---|---|---|---|---|---|
| DOCUMENTS, SMALL_PARCEL, GROCERIES, RETAIL_GOODS, SMALL_ELECTRONICS | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| BUSINESS_STOCK, GENERAL, HOUSEHOLD_ITEMS | ✗ | ✓ | ✓ | ✓ | ✓ | ✓ |
| LARGE_APPLIANCE, FURNITURE | ✗ | ✗ | ✓ | ✓ | ✓ | ✓ |
| CONSTRUCTION_MATERIALS | ✗ | ✗ | ✗ | ✓ | ✓ | ✓ |

## 7. Driver acceptance
1. Driver taps Accept → `POST /driver/offers/{id}/accept`.
2. Server transaction: offer `PENDING` & not expired → trip conditional update (`SEARCHING`, version) → driver `current_trip_id` set → assignment row → status history → outbox (`trip.driver_assigned`).
3. Notifications: customer push + WS; **receiver SMS** with tracking link and 4-digit **delivery code**; customer sees code in app too.
4. Driver app shows navigation to pickup.

## 8. Pickup confirmation and cargo loading
1. `ARRIVED_AT_PICKUP` allowed within 300 m of pickup (override with reason if GPS poor). Customer notified "Driver has arrived".
2. Free waiting starts (DOC-16 §5).
3. Driver checks the goods against the item list (pieces, approximate size and weight, handling flags, photos). If mismatch (more or larger pieces, heavier, different category, does not fit the vehicle, prohibited): driver may (a) proceed and report mismatch → ops adjustment (DOC-16 E3), or (b) cancel with reason `CARGO_MISMATCH` / `PROHIBITED_GOODS` → no driver penalty; customer fee per ops review.
4. `START_LOADING` → `LOADING`.
5. `PICKED_UP` requires ≥ 1 photo of loaded cargo (max 5) → `IN_TRANSIT`; customer notified with ETA.

## 9. Transportation tracking
- Driver app streams location (DOC-17 §3); backend fans out to customer, admin and public tracking page.
- ETA recomputed (DOC-17 §2 cost rules).
- Deviation detection: if the driver is > 2 km from the route polyline for > 5 min, or stationary > 20 min while `IN_TRANSIT`, an ops alert is raised (possible incident).
- Receiver gets SMS when driver is ~ 5 min away (or on `ARRIVED_AT_DROPOFF`).

## 10. Delivery confirmation (D-11)
```mermaid
flowchart TD
    A[ARRIVED_AT_DROPOFF] --> B[Driver unloads; receiver inspects goods]
    B --> C[Driver asks receiver for 4-digit code]
    C --> D{Code correct?}
    D -- yes --> E[Take ≥1 delivery photo; optional signature; receiver name]
    D -- no, attempts < 5 --> C
    D -- receiver has no code --> F[Call customer → customer reads code from app]
    F --> D
    D -- 5 failed attempts / unreachable --> G[Contact support → admin POD override with evidence]
    E --> H[DELIVERED: POD stored with time & location]
    G --> H
    H --> I{Payment method}
    I -- CASH --> J[Driver confirms cash amount → COMPLETED]
    I -- DIGITAL --> K[Customer payment requested → COMPLETED when verified]
```
Customer and receiver can view POD (photo, time, map point) in app/tracking page for 7 days.

## 11. Payment processing
```mermaid
sequenceDiagram
    autonumber
    participant App as Customer App
    participant API as Backend
    participant CH as Chapa
    API-->>App: trip DELIVERED, payment_status PENDING
    App->>API: POST /trips/{id}/payments (Idempotency-Key)
    API->>CH: initialize(tx_ref, amount from server)
    CH-->>API: checkout_url
    API-->>App: checkout_url
    App->>CH: open hosted checkout (telebirr / CBE Birr / card…)
    CH-->>API: webhook (async)
    API->>CH: verify(tx_ref)
    CH-->>API: success, amount, currency
    API->>API: amount matches? → payment SUCCEEDED, trip PAID → COMPLETED, ledger posting
    App->>API: GET /payments/{id} (poll after return)
    API-->>App: SUCCEEDED → receipt
```
Failure: status `FAILED`/`EXPIRED` → customer can retry with a new payment (new `tx_ref`) or switch to cash only if driver still present and agrees (driver confirms cash). Unpaid handling DOC-16 §8.

## 12. Driver earnings and platform commission calculation
On `COMPLETED`: compute `F_final`, `K`, `E`, `S`, `P` (DOC-16 §3); snapshot on trip; post ledger transaction (DOC-16 §11); update `driver_performance_daily`; send driver "You earned ETB …" notification.

## 13. Driver payout
```mermaid
flowchart LR
    A[Monday 06:00 job] --> B[Select wallets ≥ min, excluding held amounts, default method past cooling period]
    B --> C[Draft payout batch]
    C --> D[Finance maker reviews] --> E[Checker approves]
    E --> F[Execute: Chapa transfer per payout / bank file]
    F --> G{Result}
    G -- success --> H[Payout SUCCEEDED, ledger confirm, notify driver]
    G -- failure --> I[Reverse to wallet, notify driver to fix method]
```

## 14. Cancellation and refund
- Customer cancellation per DOC-16 §7 — app shows fee preview (`GET cancellation-preview`) and requires confirmation with reason (`CHANGED_MIND`, `DRIVER_TOO_FAR`, `FOUND_ANOTHER`, `WRONG_DETAILS`, `OTHER`).
- Driver cancellation (before pickup) → trip back to `SEARCHING` with priority boost; customer informed "Finding another driver"; driver penalty count.
- Refunds (digital): Finance creates refund with reason; above 2,000 ETB [BASELINE] needs second approver; executed through provider API if supported, else manual bank transfer or wallet credit; customer notified; ledger per DOC-16 §11.

## 15. Delivery cannot be completed / return
1. Driver selects `CANNOT_DELIVER` with reason (`RECEIVER_ABSENT`, `RECEIVER_REFUSED`, `ADDRESS_UNREACHABLE`, `CARGO_DAMAGED`, `VEHICLE_BREAKDOWN`, `OTHER`) + photo → `DELIVERY_FAILED`; ops ticket auto-created (HIGH).
2. Ops contacts customer within 10 min: options (a) wait/retry (waiting fees apply), (b) alternative receiver/address nearby (adjustment), (c) return to pickup (`RETURNING`, return fare E4), (d) for breakdown: transfer cargo to another driver (admin creates a linked **rescue trip**, original driver paid pro-rata by adjustment).
3. Return completed with proof (photo + customer/pickup contact code or confirmation) → `RETURNED` → payment → `COMPLETED`.

## 16. Exception scenarios
| # | Scenario | Detection | System behaviour |
|---|---|---|---|
| X1 | No nearby driver | Matching exhausted | `NO_DRIVER_FOUND`; push + in-app; suggest larger radius later, other category; promo released; admin dashboard counts unmet demand by area |
| X2 | Driver rejects | Decline | Next candidate; decline reason stored; acceptance rate updated |
| X3 | Driver does not respond | 20 s timeout | Offer `EXPIRED` (missed); next candidate; ≥ 3 consecutive misses → driver auto set offline with notification |
| X4 | Customer cancels after acceptance | Cancel API | Fee rules C1–C3; driver notified, freed, receives fee share |
| X5 | GPS lost (driver) | No points > 60 s | App banner to driver; customer "location delayed"; > 5 min on active trip → ops alert; status actions still allowed with last known location flagged |
| X6 | Payment fails | Provider status | Retry/alternative method; unpaid rule; finance alert if > 3 failures |
| X7 | Driver loses internet | WS disconnect | Actions stored offline with client time + location; server accepts in order if transitions valid; offers missed while offline (timeout); ops alert if active trip silent > 10 min |
| X8 | Cargo damaged | Driver/customer report | Incident workflow §18; payout hold on related earning |
| X9 | Customer unreachable at pickup | Driver no-show flow | After 15 min wait + 2 logged call attempts → `CUSTOMER_NO_SHOW` cancel with fee C4 |
| X10 | Receiver unreachable at drop-off | Driver report | §15 flow |
| X11 | Delivery cannot be completed | Driver report | §15 flow |
| X12 | Driver app crash mid-trip | Reconnect | `GET /driver/trips/active` restores state; offline queue replays |
| X13 | Customer app closed | — | Trip continues; push notifications; state restored on reopen |
| X14 | Duplicate booking taps | Idempotency-Key | Same trip returned |
| X15 | Two drivers accept simultaneously | Conditional update | First wins; second receives `OFFER_NO_LONGER_AVAILABLE` |
| X16 | Suspected GPS spoofing | `is_mock` flag, impossible speeds | Flag on trip; ops review; repeated → suspension |
| X17 | SOS by driver | SOS endpoint | URGENT ticket, ops alert with live location, call-back within 5 min |
| X18 | Backend partial outage | Health checks | Apps show maintenance banner; driver offline queue; no data loss |

## 17. Customer complaints and dispute resolution
```mermaid
stateDiagram-v2
    [*] --> OPEN
    OPEN --> IN_PROGRESS: agent assigned
    IN_PROGRESS --> WAITING_ON_USER: info requested
    WAITING_ON_USER --> IN_PROGRESS: user replies
    WAITING_ON_USER --> CLOSED: no reply 7 days
    IN_PROGRESS --> ESCALATED: needs Ops Manager / Finance
    ESCALATED --> IN_PROGRESS
    IN_PROGRESS --> RESOLVED: resolution + code
    RESOLVED --> CLOSED: auto after 3 days
    RESOLVED --> REOPENED: user disagrees within 3 days
    REOPENED --> IN_PROGRESS
```
SLA [BASELINE]: URGENT (SOS/safety) first response 5 min; HIGH (active trip, payment) 30 min; NORMAL 8 business hours; LOW 2 business days. Disputes about fares/fees: agent reviews trip timeline, GPS track, photos, POD, calls; outcomes: no change, adjustment, refund, fee waiver, driver/customer warning. Every outcome recorded with resolution code and audit entry.

## 18. Incident handling (lost/damaged cargo, accidents, safety)
1. Report via app (≤ 72 h after delivery) or by agent; auto-links trip; evidence photos.
2. Severity triage; CRITICAL (injury, accident, theft) → immediate ops call, guidance to contact police/emergency services, Ops Manager notified.
3. Related driver earning placed on hold.
4. Investigation: statements from both parties, pickup vs delivery photos, GPS deviations, timeline.
5. Outcome (`NO_FAULT`, `DRIVER_FAULT`, `CUSTOMER_FAULT`, `THIRD_PARTY`, `INCONCLUSIVE`) + compensation decision (within T&C liability limits, A-14) + driver action (warning, suspension, deactivation).
6. Close; release or apply hold; notify parties.

## 19. Driver suspension and account management
| Trigger [BASELINE thresholds] | Automatic action | Human action |
|---|---|---|
| Mandatory document expired | Block going online (`DOCUMENT_EXPIRED` flag) | Re-verify new document |
| Wallet below blocking limit | Block going online | — |
| Rating < 4.2 over last 50 trips | Warning notification | Ops coaching call |
| Rating < 3.8 over last 50 trips | Flag for review | Ops Manager may suspend |
| Driver cancellation rate > 15 % (30 d) | Warning; > 25 % flag | Suspension 1–7 days |
| 3 consecutive missed offers | Auto-offline | — |
| Confirmed fraud, safety incident, harassment | Immediate suspension by ops | Investigation → deactivate |
Suspension: requires reason and duration (or indefinite); active trip must be completed/reassigned first; driver notified with reason and appeal path (support ticket). Reactivation: manual or automatic at `suspended_until`. Deactivation is permanent (re-registration blocked by phone and ID number).

## 20. Document expiry
Daily 05:00 job: notify at 30/14/7/1 days before expiry (push + SMS at 7 and 1); on expiry → document `EXPIRED`, driver flagged, cannot go online; when on a trip at expiry time, trip may be completed. Renewal upload → `PENDING` → reviewed with priority.
