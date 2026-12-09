# DOC-10 — API Design and API Specification

| Field | Value |
|---|---|
| Document ID | DOC-10 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Backend/API Architect |
| Related | `API-ENDPOINT-INVENTORY.md`, DOC-05, DOC-09, DOC-15, DOC-18 |

## Table of contents
1. Principles · 2. Base URLs and versioning · 3. Authentication · 4. Request conventions · 5. Response conventions · 6. Errors · 7. Pagination, filtering, sorting · 8. Idempotency and concurrency · 9. Rate limiting · 10. Core resource schemas · 11. WebSocket protocol · 12. Webhooks · 13. API documentation and client generation · 14. Acceptance criteria

## 1. Principles
- Resource-oriented REST over HTTPS, JSON (UTF-8), **snake_case** fields.
- The server is authoritative for prices, statuses, eligibility and money.
- State-changing actions that are not simple CRUD are modelled as **action sub-resources** (`POST /trips/{id}/cancel`) or **event submissions** (`POST /driver/trips/{id}/events`).
- Separate API surfaces by audience with distinct auth: `/v1/customer/*`, `/v1/driver/*`, shared `/v1/*` (auth, catalog, files, trips for customers), `/v1/admin/*`, `/v1/public/*`, `/v1/webhooks/*`.

## 2. Base URLs and versioning
| Environment | REST | WebSocket |
|---|---|---|
| Production | `https://api.telalaki.et/v1` | `wss://ws.telalaki.et/v1/ws` |
| Staging | `https://api.staging.telalaki.et/v1` | `wss://ws.staging.telalaki.et/v1/ws` |
Domains assume A-01 (domain ownership unverified).

**Versioning:** major version in path (`/v1`). Additive changes (new optional fields, new endpoints, new enum values documented as "clients must ignore unknown values") are non-breaking. Breaking changes → `/v2`, with `/v1` supported ≥ 6 months. Response header `Deprecation` and `Sunset` used for deprecated endpoints. Mobile apps send `X-App-Version`; backend returns `426 Upgrade Required` with code `APP_VERSION_UNSUPPORTED` when below `min_supported_version` (from `/v1/catalog/app-config`).

## 3. Authentication
| Audience | Mechanism |
|---|---|
| Customer / Driver | `Authorization: Bearer <JWT access token>` (15 min, ES256, claims: `sub` user id, `app` CUSTOMER/DRIVER, `sid` session, `roles`, `iat`, `exp`, `jti`). Refresh with `POST /v1/auth/token/refresh`. |
| Admin | Browser → BFF cookie session; BFF → API: `Authorization: Bearer <admin session token>` + `X-Request-Id`. Permissions checked per endpoint. |
| Public tracking | Opaque token in path (`/v1/public/track/{token}`), 128-bit random, stored hashed, valid until trip terminal + 1 h. |
| Webhooks | Provider signature verification (DOC-17) + IP allow-list where provider publishes IPs. |
| Internal metrics | Not exposed via public ingress. |

A customer token cannot call driver endpoints and vice-versa (`app` claim enforced).

## 4. Request conventions
| Header | Purpose |
|---|---|
| `Accept-Language: am` / `en` | Language for messages (falls back to user preference) |
| `X-Request-Id` | Client-generated UUID for tracing (server generates if missing; echoed back) |
| `X-App-Version`, `X-Platform`, `X-Device-Id` | Mobile client metadata |
| `Idempotency-Key` | Required on endpoints marked **(I)** in the inventory |
| `If-Match` | Optimistic concurrency on admin edits of versioned resources (ETag) |
- Timestamps: RFC 3339 UTC (`2026-12-05T09:52:00Z`).
- Money: object `{ "amount": 125000, "currency": "ETB" }` where `amount` is **santim**; clients format.
- Coordinates: `{ "lat": 9.010793, "lng": 38.761252 }`.
- Phone: E.164 string.

## 5. Response conventions
- Single resource: the resource object at top level.
- Collections: `{ "data": [...], "page": { "next_cursor": "...", "has_more": true } }`.
- `201 Created` with `Location` header for creations; `202 Accepted` for async operations; `204 No Content` for deletes.
- Unknown fields in requests are rejected (`422`) to catch client bugs.

## 6. Errors — RFC 9457 Problem Details
```json
{
  "type": "https://docs.telalaki.et/errors/quote-expired",
  "title": "Quote expired",
  "status": 409,
  "code": "QUOTE_EXPIRED",
  "detail": "The price quote has expired. Please refresh the price.",
  "instance": "/v1/trips",
  "request_id": "0193a9b2-...",
  "errors": [ { "field": "quote_id", "code": "expired", "message": "..." } ]
}
```
`detail` and `errors[].message` are localized; `code` is stable and used by clients.

| HTTP | Typical codes |
|---|---|
| 400 | `BAD_REQUEST` |
| 401 | `UNAUTHENTICATED`, `TOKEN_EXPIRED`, `OTP_INVALID`, `OTP_EXPIRED` |
| 403 | `FORBIDDEN`, `ACCOUNT_SUSPENDED`, `DRIVER_NOT_ELIGIBLE` |
| 404 | `NOT_FOUND` |
| 409 | `PRICING_NOT_APPROVED` (publishing a placeholder rule set in production), `QUOTE_EXPIRED`, `ACTIVE_TRIP_EXISTS`, `UNPAID_TRIP_EXISTS`, `OFFER_NO_LONGER_AVAILABLE`, `INVALID_STATE_TRANSITION`, `VERSION_CONFLICT`, `IDEMPOTENCY_KEY_REUSED` |
| 422 | `VALIDATION_ERROR`, `OUTSIDE_SERVICE_AREA`, `SERVICE_TYPE_NOT_AVAILABLE`, `NO_SUITABLE_VEHICLE` (no active category passes the fit rules), `PHOTO_REQUIRED`, `PROMO_INVALID`, `DELIVERY_CODE_INVALID`, `GEOFENCE_VIOLATION` |
| 426 | `APP_VERSION_UNSUPPORTED` |
| 429 | `RATE_LIMITED` (+ `Retry-After`) |
| 502/503/504 | `PROVIDER_UNAVAILABLE`, `SERVICE_UNAVAILABLE`, `PRICING_NOT_APPROVED` (503: production city has only placeholder prices, DOC-16 §17) |
Stack traces are never returned.

## 7. Pagination, filtering, sorting
- Cursor pagination (`?limit=20&cursor=...`, max 100). Admin tables may use `?page=&page_size=` (max 100) with `total` for UX; heavy exports use async report export.
- Filtering: `?status=SEARCHING,DRIVER_ASSIGNED&from=...&to=...&q=...`.
- Sorting: `?sort=-requested_at` (whitelisted fields only).

## 8. Idempotency and concurrency
- **(I)** endpoints require `Idempotency-Key` (UUID). The server stores key + request hash + response for 24 h (`idempotency_keys`). Same key + same body → replay stored response; same key + different body → `409 IDEMPOTENCY_KEY_REUSED`.
- Driver trip events carry an `event_id` (UUID) generated on the device, used as idempotency key in `trip_status_history` — safe for offline replay.
- Versioned admin resources return `ETag`; updates require `If-Match`, else `428`; mismatch → `412`.

## 9. Rate limiting [BASELINE limits; tune after load tests]
| Scope | Limit |
|---|---|
| `POST /auth/otp/request` | 3 / 15 min / phone; 10 / 24 h / phone; 20 / h / IP; 5 / h / device |
| `POST /auth/otp/verify` | 5 attempts / OTP; 10 / 15 min / IP |
| Authenticated customer/driver | 120 req/min/user (burst 30) |
| `POST /quotes` | 20 / min / user |
| Location batch | 12 / min / driver |
| Admin | 600 req/min/admin user |
| Public tracking | 30 / min / token+IP |
Implemented with Redis sliding window at API layer + coarse limits at ingress. Headers: `RateLimit-Limit`, `RateLimit-Remaining`, `RateLimit-Reset`.

## 10. Core resource schemas (abbreviated JSON)
### 10.1 OTP
```http
POST /v1/auth/otp/request
{ "phone": "+251911234567", "app": "CUSTOMER", "language": "am" }
→ 202 { "challenge_id": "…", "expires_in": 300, "resend_after": 60 }

POST /v1/auth/otp/verify
{ "challenge_id": "…", "code": "482913", "device": { "install_id": "…", "platform": "ANDROID", "model": "…", "app_version": "1.0.0", "push_token": "…" } }
→ 200 { "access_token": "…", "refresh_token": "…", "expires_in": 900,
        "user": { "id": "…", "phone": "+251911234567", "full_name": null, "language": "am" },
        "profile_status": "PROFILE_REQUIRED" }   // or COMPLETE / DRIVER_PENDING_REVIEW …
```

### 10.2 Quote
```http
POST /v1/quotes
{
  "pickup":  { "lat": 9.0108, "lng": 38.7613, "address_text": "Merkato, …", "landmark_note": "near Anwar mosque", "google_place_id": "…" },
  "dropoff": { "lat": 8.9806, "lng": 38.7578, "address_text": "Saris", "landmark_note": null },
  "service_type": "FURNITURE",
  "vehicle_category_ids": null,            // null = evaluate all active categories
  "items": [
    { "cargo_category_id": "…", "description": "3-seat sofa", "quantity": 1, "weight_per_piece_g": 60000,
      "length_cm": 180, "width_cm": 85, "height_cm": 80, "two_person_lift": true },
    { "cargo_category_id": "…", "description": "Refrigerator", "quantity": 1, "weight_per_piece_g": 70000,
      "length_cm": 70, "width_cm": 70, "height_cm": 170, "keep_upright": true, "two_person_lift": true }
  ],                                       // small goods may send "size_preset": "ENVELOPE" instead of dimensions
  "helpers_count": 2,
  "floors": { "pickup": 0, "dropoff": 3 },
  "promo_code": "FIRST50"
}
→ 200 {
  "route": { "distance_m": 9450, "duration_s": 1820, "polyline": "…" },
  "options": [
    { "quote_id": "…", "vehicle_category": { "id": "…", "code": "PICKUP", "name": "Pickup" },
      "suitable": true, "recommended": true,
      "breakdown": [
        { "code": "BASE_FARE", "label": "Base fare", "amount": { "amount": 30000, "currency": "ETB" } },
        { "code": "DISTANCE", "label": "Distance (9.5 km)", "amount": {…} },
        { "code": "SIZE_SURCHARGE", "label": "2 large items", "amount": {…} },
        { "code": "CARGO_SURCHARGE", "label": "Furniture +5%", "amount": {…} },
        { "code": "HANDLING", "label": "Keep upright", "amount": {…} },
        { "code": "HELPERS", "label": "2 helpers", "amount": {…} },
        { "code": "FLOOR_CARRY", "label": "3 floors without lift", "amount": {…} },
        { "code": "PROMO", "label": "FIRST50", "amount": { "amount": -5000, "currency": "ETB" } },
        { "code": "ROUNDING", "label": "Rounding", "amount": { "amount": -29, "currency": "ETB" } }
      ],
      "total": { "amount": 126200, "currency": "ETB" },
      "pickup_eta_s": 540, "expires_at": "2026-12-05T10:02:00Z" },
    { "vehicle_category": { "code": "MOTORCYCLE" }, "suitable": false, "unsuitable_reasons": ["CATEGORY_NOT_ALLOWED"] },
    { "vehicle_category": { "code": "CARGO_THREE_WHEELER" }, "suitable": false, "unsuitable_reasons": ["ITEM_TOO_LARGE"],
      "unsuitable_detail": [ { "item_index": 1, "rule": "F4" } ] }
  ],
  "pricing_status": "PLACEHOLDER"            // PLACEHOLDER (non-production only) | APPROVED
}
```

### 10.3 Create trip (I)
```http
POST /v1/trips
Idempotency-Key: 6f1c…
{ "quote_id": "…", "payment_method": "DIGITAL",
  "receiver": { "name": "Mulu", "phone": "+251922000111" },
  "customer_order_reference": "SO-10482",          // optional (FR-CUS-33)
  "cargo": { "description": "Living-room furniture", "photo_file_ids": ["…"],
             "declared_value": null, "prohibited_goods_declared": true } }
// Items, helpers and floors are taken from the quote; they cannot change after quoting.
→ 201 Trip
```

### 10.4 Trip (customer view)
```json
{
  "id": "…", "reference": "TL-261205-00042", "status": "DRIVER_ASSIGNED",
  "status_timeline": [ { "status": "SEARCHING", "at": "…" }, { "status": "DRIVER_ASSIGNED", "at": "…" } ],
  "pickup": { "lat": 9.0108, "lng": 38.7613, "address_text": "…", "landmark_note": "…" },
  "dropoff": { … },
  "service_type": { "code": "FURNITURE", "name": "…" },
  "customer_order_reference": "SO-10482",
  "cargo": { "description": "…", "total_weight_g": 130000, "total_pieces": 2,
             "items": [ { "line_no": 1, "category": { "code": "FURNITURE", "name": "…" }, "description": "3-seat sofa", "quantity": 1,
                          "weight_per_piece_g": 60000, "dimensions_cm": [180, 85, 80], "two_person_lift": true } ],
             "photos": [ { "url": "https://…signed", "stage": "BOOKING" } ] },
  "helpers_count": 2,
  "vehicle_category": { "code": "PICKUP", "name": "…" },
  "driver": { "id": "…", "first_name": "Abebe", "photo_url": "…", "rating": 4.8, "phone": "+2519…" },
  "vehicle": { "make": "Toyota", "model": "Hilux", "colour": "White", "plate": "AA 3-B12345" },
  "receiver": { "name": "Mulu", "phone": "+251922000111" },
  "payment": { "method": "DIGITAL", "status": "NOT_DUE", "quoted_total": {…}, "final_total": null },
  "eta": { "to_pickup_s": 420 },
  "cancellation": { "allowed": true, "fee": { "amount": 0, "currency": "ETB" } },
  "allowed_actions": ["CANCEL", "CALL_DRIVER", "CHANGE_PAYMENT_METHOD"],
  "created_at": "…"
}
```
`allowed_actions` is computed server-side so that apps do not re-implement business rules.

### 10.5 Driver trip event (I via `event_id`)
```http
POST /v1/driver/trips/{trip_id}/events
{
  "event_id": "0193…",                         // device UUID, idempotency
  "type": "PICKED_UP",                         // ARRIVED_AT_PICKUP | START_LOADING | PICKED_UP | ARRIVED_AT_DROPOFF |
                                               // DELIVERED | CUSTOMER_NO_SHOW | CANNOT_DELIVER | DRIVER_CANCEL |
                                               // START_RETURN | RETURNED
  "client_time": "2026-12-05T10:20:11+03:00",
  "location": { "lat": 9.0109, "lng": 38.7612, "accuracy_m": 12 },
  "payload": { "photo_file_ids": ["…"], "note": null }
}
```
Payload by type: `DELIVERED` → `{ "delivery_code": "4821", "photo_file_ids": [...], "signature_file_id": null, "receiver_name": "Mulu" }`; `CANNOT_DELIVER` → `{ "reason_code": "RECEIVER_ABSENT", "note": "…", "photo_file_ids": [...] }`; `DRIVER_CANCEL` → `{ "reason_code": "VEHICLE_BREAKDOWN" }`.
Response `200` with updated Trip (driver view). Invalid transition → `409 INVALID_STATE_TRANSITION` (offline replays that are no longer valid are reported back to the app and shown to the driver).

### 10.6 Payment (I)
```http
POST /v1/trips/{id}/payments          { "provider": "CHAPA", "return_url": "telalaki://payments/return" }
→ 201 { "payment_id": "…", "status": "PENDING", "checkout_url": "https://checkout.chapa.co/…", "expires_at": "…" }
GET  /v1/payments/{payment_id}        → { "status": "SUCCEEDED", … }   // server verifies with provider before SUCCEEDED
```

### 10.7 Upload flow
1. `POST /v1/files/upload-url { "purpose": "CARGO_PHOTO", "content_type": "image/jpeg", "size_bytes": 412345, "sha256": "…" (hex), "captured_at"?, "captured_location"? }` → `201 { "file_id", "upload_url", "method": "PUT", "headers", "expires_at" }` (10 min). Send exactly the returned headers; storage refuses other content, lengths or hashes.
2. Client `PUT` to object storage.
3. `POST /v1/files/{id}/complete` → server verifies the object exists and its size and SHA-256 match, scans it with ClamAV, checks the magic bytes against the declared type and re-encodes images (EXIF and GPS removed) → `200 { "status": "UPLOADED", "scan_status": "CLEAN", … }`. The check runs in the request (files ≤ 10 MB) so the app learns the result at once. Rejections are `422` `FILE_INFECTED`, `FILE_TYPE_MISMATCH`, `FILE_MISMATCH` or `IMAGE_INVALID` (the object is discarded; request a new URL); `409 FILE_NOT_UPLOADED`; `503 SCAN_UNAVAILABLE` (retry; nothing is marked clean without a definite scan).
4. File IDs referenced in subsequent requests; only `CLEAN` files are attached/visible.

## 11. WebSocket protocol
- Connect: `wss://ws.telalaki.et/v1/ws?ticket=<one-time ticket>`; ticket from `POST /v1/ws/ticket` (mobile, bearer auth) or `POST /v1/admin/ws/ticket` (admin BFF). Ticket valid 60 s, single use.
- Messages: JSON envelope `{ "type": "...", "id": "uuid", "ts": "...", "data": { … } }`.
- Heartbeat: server `ping` every 25 s; client must `pong` within 10 s; client reconnects with exponential back-off (1, 2, 4 … max 30 s + jitter) and re-subscribes.

| Direction | Type | Audience | Data |
|---|---|---|---|
| C→S | `subscribe` | customer/admin | `{ "topic": "trip:{id}" }` or admin `{ "topic": "ops:city:{id}" }` (authorisation checked) |
| C→S | `location.update` | driver | `{ "lat","lng","accuracy_m","speed_mps","heading_deg","recorded_at","is_mock","trip_id" }` (also accepts arrays up to 20) |
| S→C | `offer.new` | driver | offer object (pickup area, distances, service type, item summary — pieces, total weight, largest item, heaviest piece, handling flags — helpers, order reference, `is_category_upgrade`, earning, `expires_at`) |
| S→C | `offer.revoked` | driver | `{ "offer_id", "reason": "TAKEN\|CANCELLED\|EXPIRED" }` |
| S→C | `trip.status` | customer/driver/admin | `{ "trip_id","status","at","allowed_actions" }` |
| S→C | `trip.location` | customer/admin/public | `{ "trip_id","lat","lng","heading_deg","eta_s","recorded_at" }` (throttled to 1 msg / 3 s per subscriber) |
| S→C | `ops.alert` | admin | stuck trip, SOS, payment failure |
| S→C | `error` | all | `{ "code","message" }` |
Delivery is best-effort; state is always recoverable via REST (`GET /v1/trips/{id}`).

## 12. Webhooks (inbound)
| Endpoint | Provider | Handling |
|---|---|---|
| `POST /v1/webhooks/chapa` | Chapa | Verify signature header per Chapa docs with webhook secret; store raw event (`provider_webhook_events`, dedupe); enqueue processing; **always re-verify** transaction via Chapa verify API before marking payment `SUCCEEDED`; respond `200` quickly. |
| `POST /v1/webhooks/telebirr` | telebirr (Phase 2) | Verify signature per telebirr notify spec; same pattern. |
| `POST /v1/webhooks/sms/{provider}` | SMS DLR | Update notification delivery status. |

## 13. API documentation and client generation
- FastAPI generates OpenAPI 3.1 at `/v1/openapi.json` (staging only publicly; production behind admin auth).
- Docs rendered with Redoc in the developer portal (staging).
- Dart client (`telalaki_core/api`) generated with `openapi-generator` (dart-dio) in CI; TypeScript types for admin generated with `openapi-typescript`. Contract tests (Schemathesis) run against staging nightly.
- Every endpoint documents: summary, permissions, request/response schema, error codes, rate limit, idempotency, example.

## 14. Acceptance criteria
1. Every FR in DOC-05 maps to ≥ 1 endpoint in the inventory (verified in RTM).
2. OpenAPI validates; no undocumented endpoint in production (CI check comparing routes to inventory).
3. All (I) endpoints pass replay tests; all error responses use Problem Details.
