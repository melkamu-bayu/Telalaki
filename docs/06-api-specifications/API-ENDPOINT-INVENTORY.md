# API Endpoint Inventory (v1)

| Field | Value |
|---|---|
| Document ID | API-INV |
| Version | 1.2.6 |
| Date | 2026-12-05 |
| Owner | Backend/API Architect |
| Conventions | DOC-10. Auth: **P** public, **C** customer token, **D** driver token, **A:perm** admin with permission, **W** webhook signature. **(I)** = Idempotency-Key required. |

## 1. Platform & auth
| ID | Method | Path | Auth | Purpose | FR |
|---|---|---|---|---|---|
| API-001 | POST | /v1/auth/otp/request | P | Send OTP | FR-AUTH-01/02 |
| API-002 | POST | /v1/auth/otp/verify | P | Verify OTP, issue tokens, register device | FR-AUTH-01/03 |
| API-003 | POST | /v1/auth/token/refresh | P (refresh token) | Rotate refresh, new access token | FR-AUTH-03 |
| API-004 | POST | /v1/auth/logout | C/D | Revoke current session | FR-AUTH-05 |
| API-005 | GET | /v1/me | C/D | Current user incl. account status (suspension) | FR-CUS-01, FR-AUTH-10 |
| API-006 | PATCH | /v1/me | C/D | Update name, email, language, photo | FR-CUS-01 |
| API-007 | GET | /v1/me/sessions | C/D | List sessions | FR-AUTH-05 |
| API-008 | DELETE | /v1/me/sessions/{id} | C/D | Revoke session | FR-AUTH-05 |
| API-009 | PUT | /v1/me/devices/current | C/D | Update push token/app version | FR-SYS-06 |
| API-010 | POST | /v1/me/phone-change/request | C/D | OTP to old & new numbers | FR-AUTH-08 |
| API-011 | POST | /v1/me/phone-change/confirm | C/D | Confirm phone change | FR-AUTH-08 |
| API-012 | POST | /v1/me/deletion-request/otp, then /v1/me/deletion-request | C/D | Request account deletion: send an SMS code to the account's phone, then confirm with it (TC-CUS-041); revokes all sessions | FR-AUTH-09 |
| API-013 | POST | /v1/ws/ticket | C/D | One-time WebSocket ticket | FR-SYS-03 |
| API-014 | GET | /v1/catalog/app-config | P | Min app version, support contacts, feature flags, languages, active cities (driver registration) and current Terms/Privacy versions | FR-SYS-14 |
| API-015 | GET | /v1/catalog/vehicle-categories | C/D | Active vehicle categories of a city (`?city_id=`) with capacity guide, cargo-space and class attributes, required documents/photos and allowed cargo categories | FR-CUS-07, FR-DRV-03 |
| API-016 | GET | /v1/catalog/cargo-categories | C | Cargo categories with requires-dimensions/photo flags | FR-CUS-05, FR-CUS-06 |
| API-017 | GET | /v1/catalog/service-areas/check | C | Is point (`?lat=&lng=`) inside an active service area; returns `inside`, `city_id`, `service_area_id`; the point is not stored | FR-CUS-04 |
| API-018 | GET | /v1/maps/places/autocomplete | C | Places autocomplete proxy (session token) | FR-CUS-03 |
| API-019 | GET | /v1/maps/places/{place_id} | C | Place details (lat/lng) | FR-CUS-03 |
| API-020 | GET | /v1/maps/reverse-geocode | C/D | Address text for pin | FR-CUS-03 |
| API-021 | POST | /v1/files/upload-url | C/D | Pre-signed PUT URL (10 min) bound to key, content type, size and SHA-256; purposes and types per app (DOC-18 §7) | FR-SYS-10, FR-CUS-06 |
| API-022 | POST | /v1/files/{id}/complete | C/D | Confirm upload: server checks size and hash, ClamAV scan, magic bytes, image re-encoding; answers `CLEAN` or a rejection at once | FR-SYS-10, FR-CUS-06 |
| API-023 | GET | /v1/files/{id}/download-url | C/D/A | Signed download URL (5 min, authorised owners/parties only; PDFs as attachment). M3.2: owner only. M3.4: staff get 5-minute signed links inside the review detail answers (API-231, API-241); national ID and passport images only with `pii.view_restricted`, each view audited | FR-SYS-10 |
| API-024 | GET | /v1/notifications | C/D | Inbox | FR-CUS-28 |
| API-025 | POST | /v1/notifications/{id}/read | C/D | Mark read | FR-CUS-28 |
| API-026 | POST | /v1/notifications/read-all | C/D | Mark all read | FR-CUS-28 |
| API-027 | GET | /healthz, /readyz | internal | Liveness/readiness | NFR-AVL |
| API-028 | POST | /v1/analytics/events | C/D | Batched client analytics events | FR-SYS-13 |
| API-029 | GET | /v1/catalog/service-types | C | Active service types for the city (`?city_id=`) with defaults and size presets | FR-CUS-31, FR-CUS-32 |

## 2. Customer
| ID | Method | Path | Auth | Purpose | FR |
|---|---|---|---|---|---|
| API-030 | POST | /v1/customer/profile | C | Create customer profile after first OTP | FR-CUS-01, FR-AUTH-04 |
| API-031 | GET | /v1/customer/profile | C | Get profile | FR-CUS-01 |
| API-032 | PATCH | /v1/customer/profile | C | Update profile: live selfie (`selfie_file_id`, while the application is editable), gender, emergency contact | FR-CUS-01 |
| API-033 | GET | /v1/customer/saved-places | C | List saved places | FR-CUS-02 |
| API-034 | POST | /v1/customer/saved-places | C | Create | FR-CUS-02 |
| API-035 | PATCH | /v1/customer/saved-places/{id} | C | Update | FR-CUS-02 |
| API-036 | DELETE | /v1/customer/saved-places/{id} | C | Delete | FR-CUS-02 |
| API-037 | POST | /v1/quotes | C | Quote per active category: fit result with reason codes, price breakdown (items, helpers, floors, fees) | FR-CUS-07/08/10/12, FR-CUS-31/32, FR-SYS-02, FR-SYS-16, FR-SYS-17 |
| API-038 | POST | /v1/promotions/validate | C | Validate promo code | FR-CUS-12 |
| API-039 | POST | /v1/trips | C (I) | Create booking (receiver, payment method, order reference, booking photos) | FR-CUS-09/11/13/14, FR-CUS-33, FR-SYS-01 |
| API-040 | GET | /v1/trips | C | Booking history (filters incl. order reference) | FR-CUS-24, FR-CUS-33 |
| API-041 | GET | /v1/trips/{id} | C | Trip detail incl. allowed_actions, driver phone | FR-CUS-16/17/20 |
| API-042 | GET | /v1/trips/{id}/cancellation-preview | C | Fee that would apply | FR-CUS-19 |
| API-043 | POST | /v1/trips/{id}/cancel | C (I) | Cancel booking | FR-CUS-15/19 |
| API-044 | PATCH | /v1/trips/{id}/payment-method | C | Change payment method | FR-CUS-22 |
| API-045 | GET | /v1/trips/{id}/location | C | Latest driver location (REST fallback) | FR-CUS-18 |
| API-046 | POST | /v1/trips/{id}/payments | C (I) | Start digital payment | FR-CUS-21 |
| API-047 | GET | /v1/payments/{id} | C/D | Payment status (server-verified) | FR-CUS-21 |
| API-048 | GET | /v1/trips/{id}/receipt | C | Receipt PDF (signed URL) | FR-CUS-25, FR-SYS-15 |
| API-049 | POST | /v1/trips/{id}/rating | C | Rate driver | FR-CUS-23 |
| API-050 | POST | /v1/trips/{id}/incidents | C/D | Report incident | FR-CUS-27 |
| API-051 | GET | /v1/support/tickets | C/D | My tickets | FR-CUS-26 |
| API-052 | POST | /v1/support/tickets | C/D | Create ticket | FR-CUS-26 |
| API-053 | GET | /v1/support/tickets/{id} | C/D | Ticket with messages | FR-CUS-26 |
| API-054 | POST | /v1/support/tickets/{id}/messages | C/D | Reply | FR-CUS-26 |
| API-055 | GET | /v1/public/track/{token} | P | Receiver tracking page data (link sent by receiver SMS) | FR-CUS-29/30 |

## 3. Driver
| ID | Method | Path | Auth | Purpose | FR |
|---|---|---|---|---|---|
| API-060 | POST | /v1/driver/profile | D | Create driver profile | FR-DRV-01, FR-AUTH-04 |
| API-061 | GET | /v1/driver/profile | D | Profile & status | FR-DRV-04 |
| API-062 | PATCH | /v1/driver/profile | D | Update profile: live selfie (`selfie_file_id`, while the application is editable), gender, emergency contact | FR-DRV-01 |
| API-063 | GET | /v1/driver/onboarding | D | Checklist with per-item status (`MISSING`, `PROVIDED`, `PENDING`, `APPROVED`, `REJECTED`, `EXPIRED`), rejection reasons and `can_submit`; class-specific vehicle documents and photos | FR-DRV-04 |
| API-064 | GET | /v1/driver/documents | D | List documents | FR-DRV-02 |
| API-065 | POST | /v1/driver/documents | D | Add/replace document; pending or rejected uploads of the same type are superseded, an approved one stays valid until the new one is reviewed | FR-DRV-02/21 |
| API-066 | GET | /v1/driver/vehicles | D | List vehicles | FR-DRV-03 |
| API-067 | POST | /v1/driver/vehicles | D | Register vehicle incl. measured cargo space and weather cover (≤ category maximums; one vehicle per driver at MVP; `409 PLATE_ALREADY_REGISTERED`) | FR-DRV-03 |
| API-068 | PATCH | /v1/driver/vehicles/{id} | D | Update vehicle (may trigger re-approval). M3.3: vehicles not yet approved; changes to approved vehicles come with vehicle review (M3.4) | FR-DRV-23 |
| API-069 | POST | /v1/driver/vehicles/{id}/documents | D | Vehicle document | FR-DRV-03 |
| API-070 | PUT | /v1/driver/vehicles/{id}/photos/{angle} | D | Vehicle photo | FR-DRV-03 |
| API-071 | POST | /v1/driver/application/submit | D | Submit for review (`REGISTERED`/`CHANGES_REQUESTED` → `PENDING_REVIEW`; `422 APPLICATION_INCOMPLETE` lists open items) | FR-DRV-04 |
| API-072 | POST | /v1/driver/availability | D | Go online/offline (eligibility check) | FR-DRV-05/06 |
| API-073 | POST | /v1/driver/locations | D | Batch location upload (fallback) | FR-DRV-06 |
| API-074 | GET | /v1/driver/offers/current | D | Current pending offer with item summary (recovery after reconnect) | FR-DRV-07, FR-SYS-16 |
| API-075 | POST | /v1/driver/offers/{id}/accept | D (I) | Accept offer | FR-DRV-08 |
| API-076 | POST | /v1/driver/offers/{id}/decline | D | Decline offer | FR-DRV-08 |
| API-077 | GET | /v1/driver/trips/active | D | Active trip | FR-DRV-09 |
| API-078 | GET | /v1/driver/trips | D | Job history | FR-DRV-20 |
| API-079 | GET | /v1/driver/trips/{id} | D | Trip detail (driver view) | FR-DRV-09 |
| API-080 | POST | /v1/driver/trips/{id}/events | D (event_id) | Trip progress events (state machine) | FR-DRV-10…14, FR-DRV-16, FR-SYS-04 |
| API-081 | POST | /v1/driver/trips/{id}/cash-confirmation | D (I) | Confirm cash received | FR-DRV-15 |
| API-082 | POST | /v1/driver/trips/{id}/rating | D | Rate customer | FR-DRV-20 |
| API-083 | GET | /v1/driver/earnings | D | Earnings summary by period | FR-DRV-17 |
| API-084 | GET | /v1/driver/wallet | D | Balance, blocking limit, status | FR-DRV-18 |
| API-085 | GET | /v1/driver/wallet/entries | D | Wallet statement | FR-DRV-18 |
| API-086 | POST | /v1/driver/wallet/topups | D (I) | Top-up via digital payment | FR-DRV-18 |
| API-087 | GET | /v1/driver/payout-methods | D | List payout methods | FR-DRV-19 |
| API-088 | POST | /v1/driver/payout-methods | D | Add (requires OTP challenge id) | FR-DRV-19 |
| API-089 | DELETE | /v1/driver/payout-methods/{id} | D | Remove | FR-DRV-19 |
| API-090 | GET | /v1/driver/payouts | D | Payout history | FR-DRV-18 |
| API-091 | POST | /v1/driver/payouts | D (I) | Request payout | FR-DRV-18 |
| API-092 | GET | /v1/driver/performance | D | Ratings & KPIs | FR-DRV-20 |
| API-093 | POST | /v1/driver/sos | D (I) | Emergency alert | FR-DRV-22 |

## 4. Webhooks
| ID | Method | Path | Auth | Purpose |
|---|---|---|---|---|
| API-100 | POST | /v1/webhooks/chapa | W | Payment & transfer events |
| API-101 | POST | /v1/webhooks/telebirr | W | Payment notify (Phase 2) |
| API-102 | POST | /v1/webhooks/sms/{provider} | W | SMS delivery reports |

## 5. Admin (`/v1/admin`, all require MFA-verified admin session)
| ID | Method | Path | Permission | Purpose | FR |
|---|---|---|---|---|---|
| API-200 | POST | /auth/login | P | Email + password step | FR-AUTH-06 |
| API-201 | POST | /auth/mfa/verify | P (pre-auth) | TOTP step | FR-AUTH-06 |
| API-202 | POST | /auth/mfa/setup/start, then /auth/mfa/setup | P (invite) | Accept the invite: set password and get a TOTP secret, then confirm a code; returns 10 recovery codes once | FR-AUTH-06 |
| API-208 | POST | /auth/mfa/step-up | any | Re-check TOTP before highly sensitive actions (valid 5 min, DOC-18 §3) | FR-AUTH-06 |
| API-203 | POST | /auth/logout | any | Logout | FR-AUTH-06 |
| API-204 | POST | /auth/password/forgot | P | Reset email | FR-AUTH-07 |
| API-205 | POST | /auth/password/reset | P (token) | Set password | FR-AUTH-07 |
| API-206 | GET | /me | any | Admin profile & permissions | FR-ADM-CFG-01 |
| API-207 | POST | /ws/ticket | any | WS ticket | FR-ADM-DSH-02 |
| API-210 | GET | /dashboard/summary | dashboard.view | KPIs | FR-ADM-DSH-01 |
| API-211 | GET | /dashboard/alerts | dashboard.view | Operational alerts | FR-ADM-DSH-02 |
| API-212 | GET | /live/drivers | trips.monitor | Online drivers snapshot | FR-ADM-DSH-02 |
| API-220 | GET | /customers | customers.view | List/search | FR-ADM-CUS-01 |
| API-221 | GET | /customers/{id} | customers.view | Profile + history | FR-ADM-CUS-01 |
| API-222 | POST | /customers/{id}/suspend | customers.suspend | Suspend | FR-ADM-CUS-02 |
| API-223 | POST | /customers/{id}/reactivate | customers.suspend | Reactivate | FR-ADM-CUS-02 |
| API-230 | GET | /drivers | drivers.view | List/search (incl. application queue via status filter). M3.4: `status`, `city_id`, `q` (phone or name), `limit`/`offset`; `PENDING_REVIEW` oldest submission first with 48 h SLA due time; phones masked; city-scoped grants see their cities only | FR-ADM-DRV-01 |
| API-231 | GET | /drivers/{id} | drivers.view | Driver detail: profile, documents (superseded included) with file links, vehicles, checklist, `can_approve`, status history | FR-ADM-DRV-01 |
| API-232 | POST | /drivers/{id}/documents/{doc_id}/review | drivers.verify | Approve/reject document with reason code (`BLURRY_IMAGE`, `EXPIRED`, `MISMATCH`, `INVALID_CATEGORY`, `SUSPECTED_FRAUD`, `OTHER` + note); officer confirms expiry, licence number and class; approving a renewal supersedes the older approved document | FR-ADM-DRV-01 |
| API-233 | POST | /drivers/{id}/approve | drivers.approve | Approve application (`PENDING_REVIEW` → `ACTIVE`; `409 APPLICATION_NOT_READY` lists open items; sets the active vehicle) | FR-ADM-DRV-02 |
| API-234 | POST | /drivers/{id}/reject | drivers.approve | Reject application with reason code; the vehicle stops holding its plate | FR-ADM-DRV-02 |
| API-235 | POST | /drivers/{id}/request-changes | drivers.verify | Request resubmission (`PENDING_REVIEW` → `CHANGES_REQUESTED`; at least one item must be rejected) | FR-ADM-DRV-01 |
| API-236 | POST | /drivers/{id}/suspend | drivers.suspend | Suspend (temporary with `until`, or indefinite) with reason; `409 DRIVER_ON_TRIP`; temporary suspensions end automatically (5-minute scheduler job) | FR-ADM-DRV-03 |
| API-237 | POST | /drivers/{id}/reactivate | drivers.suspend | Reactivate with reason | FR-ADM-DRV-03 |
| API-238 | POST | /drivers/{id}/deactivate | drivers.suspend | Deactivate with reason; the driver's vehicles are retired | FR-ADM-DRV-03 |
| API-239 | GET | /drivers/{id}/performance | drivers.view | KPIs | FR-ADM-DRV-04 |
| API-240 | GET | /vehicles | vehicles.view | List: `status`, `category_code`, `plate`, `expiring_within_days`, `driver_id` | FR-ADM-VEH-01 |
| API-241 | GET | /vehicles/{id} | vehicles.view | Detail with documents and photos (signed links) | FR-ADM-VEH-01 |
| API-242 | POST | /vehicles/{id}/review | vehicles.verify | Approve/reject vehicle; approval needs required documents approved, insurance and inspection valid ≥ 30 days, required photos; officer may correct capacity and cargo space within category maximums; approving also lifts a suspension | FR-ADM-VEH-01 |
| API-243 | POST | /vehicles/{id}/documents/{doc_id}/review | vehicles.verify | Review vehicle doc (as API-232) | FR-ADM-VEH-01 |
| API-244 | POST | /vehicles/{id}/suspend | vehicles.verify | Suspend vehicle with reason (approved vehicles; lifted by API-242) | FR-ADM-VEH-01 |
| API-250 | GET | /trips | trips.view | List/filter (incl. service type, vehicle category, order reference) | FR-ADM-TRP-01, FR-CUS-33 |
| API-251 | GET | /trips/{id} | trips.view | Detail, timeline, proofs, payments | FR-ADM-TRP-01 |
| API-252 | GET | /trips/{id}/track | trips.view | GPS track replay | FR-ADM-TRP-01 |
| API-253 | POST | /trips/{id}/assign | trips.dispatch (I) | Manual assign/reassign (fit-checked; F2–F7 override with reason, never F1) | FR-ADM-TRP-02, FR-SYS-16 |
| API-254 | POST | /trips/{id}/cancel | trips.cancel (I) | Cancel with fee override | FR-ADM-TRP-03 |
| API-255 | POST | /trips/{id}/pod-override | trips.pod_override (I) | Override POD | FR-ADM-TRP-04 |
| API-256 | POST | /trips/{id}/adjustments | finance.adjust (I) | Fare adjustment (maker) | DOC-16 §4 |
| API-260 | GET | /pricing/rule-sets | pricing.view | List versions | FR-ADM-PRC-01 |
| API-261 | POST | /pricing/rule-sets | pricing.edit | Create draft (copy of active) | FR-ADM-PRC-01 |
| API-262 | PUT | /pricing/rule-sets/{id} | pricing.edit | Edit draft rules (If-Match) | FR-ADM-PRC-01 |
| API-263 | POST | /pricing/rule-sets/{id}/publish | pricing.approve | Schedule/activate (checker ≠ maker); placeholder sets refused in production | FR-ADM-PRC-01, FR-SYS-17 |
| API-264 | POST | /pricing/simulate | pricing.view | Price simulator (service type, items, helpers; fit + fares, draft vs active) | FR-ADM-PRC-06 |
| API-265 | GET/POST | /pricing/commission-rules | pricing.view / pricing.approve | Commission rules | FR-ADM-PRC-02 |
| API-266 | GET/POST | /pricing/cancellation-fee-rules | pricing.view / pricing.edit | Cancellation fees | FR-ADM-PRC-03 |
| API-267 | GET/POST/PATCH | /service-areas[/{id}] | config.service_areas | Service areas | FR-ADM-PRC-05 |
| API-268 | GET/POST/PATCH | /promotions[/{id}] | promotions.manage | Promotions | FR-ADM-PRC-04 |
| API-269 | GET/PUT | /pricing/rule-sets/{id}/fee-items | pricing.view / pricing.edit | Approved-fee catalogue and service-type adjustments of a draft rule set (If-Match) | FR-ADM-PRC-07, FR-ADM-PRC-01 |
| API-270 | GET | /finance/payments | finance.view | Payments list | FR-ADM-FIN-01 |
| API-271 | GET | /finance/payments/{id} | finance.view | Payment detail with attempts | FR-ADM-FIN-01 |
| API-272 | POST | /finance/payments/{id}/verify | finance.view | Re-verify with provider | FR-SYS-05 |
| API-273 | POST | /finance/refunds | finance.refund (I) | Request refund | FR-ADM-FIN-02 |
| API-274 | POST | /finance/refunds/{id}/approve | finance.approve | Approve (≠ requester) | FR-ADM-FIN-02 |
| API-275 | POST | /finance/refunds/{id}/reject | finance.approve | Reject | FR-ADM-FIN-02 |
| API-276 | GET | /finance/cash-reconciliation | finance.view | Per-driver cash & balances | FR-ADM-FIN-03 |
| API-277 | GET | /finance/ledger/accounts/{id}/entries | finance.view | Statement | FR-ADM-FIN-03 |
| API-278 | POST | /finance/adjustments | finance.adjust (I) | Manual wallet adjustment (maker) | FR-ADM-FIN-03 |
| API-279 | POST | /finance/adjustments/{id}/approve | finance.approve | Checker | FR-ADM-FIN-03 |
| API-280 | POST | /finance/payout-batches | finance.payouts (I) | Generate batch | FR-ADM-FIN-04 |
| API-281 | GET | /finance/payout-batches[/{id}] | finance.view | List/detail | FR-ADM-FIN-04 |
| API-282 | POST | /finance/payout-batches/{id}/approve | finance.approve | Approve batch | FR-ADM-FIN-04 |
| API-283 | POST | /finance/payout-batches/{id}/execute | finance.payouts (I) | Execute | FR-ADM-FIN-04 |
| API-290 | GET/POST/PATCH | /admin-users[/{id}] | admins.manage | Admin users | FR-ADM-CFG-01 |
| API-289 | POST | /admin-users/{id}/mfa-reset | admins.manage | Reset another admin's MFA with a reason; the admin re-enrols via a new invite | FR-AUTH-07 |
| API-291 | GET/POST/PATCH | /roles[/{id}] | admins.manage | Roles & permissions | FR-ADM-CFG-01 |
| API-292 | GET/POST/PATCH | /vehicle-categories[/{id}] | config.catalog | Vehicle categories incl. class attributes and per-city activation (`cities`: city id → active); audited; definitions need an unscoped grant, city-scoped grants may only switch their cities | FR-ADM-CFG-02 |
| API-293 | GET/POST/PATCH | /cargo-categories[/{id}] | config.catalog | Cargo categories; audited; new categories travel in no vehicle until the fit matrix allows them | FR-ADM-CFG-03 |
| API-294 | GET/POST/PATCH | /notification-templates[/{id}] | config.templates | Templates | FR-ADM-CFG-04 |
| API-295 | POST | /notification-templates/{id}/preview | config.templates | Render preview | FR-ADM-CFG-04 |
| API-296 | GET/PATCH | /settings | config.settings | System settings | FR-ADM-CFG-05 |
| API-297 | GET | /integrations/status | config.settings | Provider health | FR-ADM-CFG-06 |
| API-298 | GET/POST/PATCH | /service-types[/{id}] | config.catalog | Service types and per-city activation; default cargo must be bookable, presets known, stuck-alert minutes per trip status; audited | FR-ADM-CFG-07 |
| API-299 | GET/PUT | /fit-matrix | config.catalog | Vehicle-category × cargo-category allow matrix and fill factor (audited). M3.4: whole matrix with a required reason; prohibited cargo cannot be allowed; the fill factor comes with pricing (M4) | FR-ADM-CFG-08 |
| API-300 | GET | /reports/{report_code} | reports.view | Report data | FR-ADM-RPT-01 |
| API-301 | POST | /reports/{report_code}/export | reports.export | Async export | FR-ADM-FIN-05 |
| API-310 | GET | /support/tickets | support.view | Tickets queue | FR-ADM-SUP-01 |
| API-311 | GET/PATCH | /support/tickets/{id} | support.manage | View/assign/status | FR-ADM-SUP-01 |
| API-312 | POST | /support/tickets/{id}/messages | support.manage | Reply / internal note | FR-ADM-SUP-01 |
| API-313 | GET/PATCH | /support/incidents/{id} | support.incidents | Incident investigation | FR-ADM-SUP-02 |
| API-314 | PATCH | /ratings/{id} | support.manage | Hide abusive review | FR-SYS-11 |
| API-320 | GET | /audit-logs | audit.view | Audit viewer | FR-ADM-AUD-01, FR-SYS-09 |


