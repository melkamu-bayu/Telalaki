# DOC-17 — Third-Party Integration Specification

| Field | Value |
|---|---|
| Document ID | DOC-17 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — items marked [TO VERIFY] are confirmed in provider sandbox/contract in Phase 6 |
| Owner | Solution Architect / Backend Architect |

> **Verification policy.** Statements marked **[VERIFIED-PUBLIC]** were checked against public documentation/announcements on 2026-12-05 (sources in §12). Everything else is **[TO VERIFY]** in the provider sandbox or contract before implementation. No pricing is asserted; costs are listed as items to investigate.

## Table of contents
1. Integration pattern · 2. Google Maps Platform · 3. GPS / device location · 4. Payments (Chapa, telebirr, M-PESA, banks) · 5. SMS / OTP · 6. Push notifications (FCM) · 7. Email · 8. Object storage · 9. Monitoring & logging · 10. National ID verification · 11. Summary matrix · 12. Sources

## 1. Integration pattern
- Each provider sits behind a **port** (Python protocol) with one or more **adapters** (DOC-07 §10). Business code never imports provider SDKs.
- Outbound: httpx, timeouts (connect 3 s / read 10 s), retries (3, exponential back-off + jitter) only for idempotent calls, circuit breaker (open after 5 consecutive failures for 30 s).
- Every call logged to `payment_attempts` (payments) or structured logs with secrets/PII redacted.
- Credentials stored in the secret manager; rotated at least annually or on staff change.
- Each adapter has a **fake** implementation for local development and automated tests.

## 2. Google Maps Platform
| Aspect | Specification |
|---|---|
| Purpose | Map display (apps, admin), place search, reverse geocoding, route distance/duration for pricing, ETA, polyline display |
| APIs | Maps SDK for Android / iOS (apps), Maps JavaScript API (admin, public tracking page), Places API (New) Autocomplete + Place Details (via backend proxy), Geocoding API (reverse), Routes API `computeRoutes` (quotes, ETA) and `computeRouteMatrix` (pickup ETA for top candidates, optional) |
| Travel mode per vehicle class | `DRIVE` for all classes at MVP. Two-wheeler routing (`TWO_WHEELER`) for motorcycles **[TO VERIFY]** — availability and quality in Ethiopia to be tested in Phase 6; until verified, motorcycle quotes use `DRIVE` distance (fare basis) and ETA. |
| Authentication | API keys: (a) Android key restricted by package name + SHA-1 (`et.telalaki.customer`, `et.telalaki.driver`); (b) web key restricted by HTTP referrer (`admin.telalaki.et`, `track.telalaki.et`); (c) server key restricted by egress IP, only Places/Geocoding/Routes enabled |
| Cost control | Places Autocomplete with **session tokens**; cache reverse-geocode results by rounded coordinate (≈ 11 m, 7 days); one `computeRoutes` call per quote request (all categories share the route); ETA during trip computed from straight-line distance + average speed, refreshed with Routes at most every 2 min per active trip; driver navigation via **deep link to the Google Maps app** (no Navigation SDK); daily quota caps and budget alerts in Google Cloud console |
| Costs to investigate | Current per-SKU pricing and monthly free usage caps for each API above; Navigation SDK licensing if ever needed |
| Limitations [TO VERIFY in field test] | Street-address and POI coverage in Addis Ababa may be incomplete → UX relies on pin-drop + landmark notes + saved places; Routes traffic data quality locally |
| Failure handling | Autocomplete failure → allow pin-drop only; Routes failure → straight-line × detour factor (DOC-16 §2); map tiles failure → list-based status view; alert if error rate > 5 % for 5 min |
| Alternatives | Mapbox (maps, geocoding, directions), HERE, self-hosted OpenStreetMap stack (OSRM/Valhalla for routing, Nominatim for geocoding, vector tiles) — attractive for data-residency and cost at scale |

## 3. GPS and real-time location (device)
| Aspect | Specification |
|---|---|
| Purpose | Driver position for matching, tracking, geofence checks, proof location |
| Technology | Android Fused Location Provider via `geolocator`; Android **foreground service** with persistent notification while online; iOS significant-change + standard updates with background mode "location" (post-MVP) |
| Permissions | Android: `ACCESS_FINE_LOCATION`, `ACCESS_COARSE_LOCATION`, `FOREGROUND_SERVICE`, `FOREGROUND_SERVICE_LOCATION` (Android 14+), `POST_NOTIFICATIONS` (13+); `ACCESS_BACKGROUND_LOCATION` only if Play policy review requires it — design aims for foreground-service-only operation (DOC-20 §12) |
| Update policy | On trip: every 5 s or 20 m; idle online: every 15 s or 50 m; stationary > 2 min: every 60 s [BASELINE, tune for battery NFR-PERF-10] |
| Accuracy filter | Discard points with accuracy > 100 m or speed > 45 m/s; flag `is_mock` from Android mock-location API |
| Failure handling | GPS off → blocking banner, driver cannot accept offers; no network → points buffered (max 2,000) and uploaded in batches; no update > 60 s → customer sees "location delayed"; no update > 5 min on active trip → ops alert |
| Alternatives | Commercial background-geolocation plugin (licence cost) if OEM battery optimisation breaks reliability in field tests |

## 4. Payments
### 4.1 Chapa (MVP primary) — D-04
| Aspect | Specification |
|---|---|
| Status | **[VERIFIED-PUBLIC]** Payment gateway licensed by the National Bank of Ethiopia (licence received May 2022); aggregates telebirr, CBE Birr, Awash Birr and other wallets, local bank accounts and international cards; offers test mode, hosted checkout, verify, webhooks, split payments/sub-accounts and transfers. |
| Purpose | Customer digital trip payments, cancellation fees, driver wallet top-ups; driver payouts via Transfers (if contract allows) |
| Flow | Backend `POST /v1/transaction/initialize` (amount, currency ETB, `tx_ref` = `payments.provider_tx_ref`, customer name/phone, `callback_url` = our webhook, `return_url` = app deep link) → returns `checkout_url` → app opens in Custom Tab / in-app browser → customer pays → webhook + backend `verify` by `tx_ref` → mark `SUCCEEDED` |
| Authentication | Secret key (Bearer) server-side only; webhook secret for signature verification — **header name and algorithm [TO VERIFY] in Chapa docs** |
| Idempotency | `tx_ref` unique per payment attempt; verify before crediting; webhook dedupe by event/tx_ref |
| Costs to investigate | Transaction fee per method, transfer fees, settlement time and schedule (third-party summaries mention T+2 — **not relied upon**), refund support via API vs manual |
| Limitations [TO VERIFY] | Refund API availability per method; transfer destinations supported; maximum transaction limits per wallet; behaviour when customer abandons checkout (expiry) |
| Failure handling | Initialize failure → show "Digital payment unavailable, pay cash or retry"; pending > 30 min → verify job polls; webhook missing → reconciliation job verifies all `PENDING/PROCESSING` payments every 5 min for 24 h; mismatch amount → `FAILED` + finance alert |
| Alternatives | Direct telebirr (4.2), SantimPay, ArifPay, direct bank gateways — capabilities **[TO VERIFY]** |

### 4.2 telebirr direct (Phase 2)
| Aspect | Specification |
|---|---|
| Status | **[VERIFIED-PUBLIC]** Ethio telecom developer portal (`developer.ethiotelecom.et`) documents an **In-App SDK** integration for mobile apps and an **H5 C2B web checkout** in which the merchant server assembles a signed request and redirects the customer to a telebirr payment page. A Flutter wrapper of the official In-App SDK exists on pub.dev (community package — evaluate before use). |
| Purpose | Lower-fee telebirr payments; possibly B2C payouts to driver telebirr wallets **[TO VERIFY]** |
| Authentication | Merchant App ID, short code and signing keys issued via the developer portal (team approval required); request signing and notify-signature verification per spec |
| Costs to investigate | Merchant fees, settlement, B2C availability for payouts |
| Failure handling | Same pattern as Chapa; fall back to Chapa checkout |

### 4.3 Safaricom M-PESA Ethiopia (evaluation)
**[VERIFIED-PUBLIC]** Safaricom M-PESA Mobile Financial Services PLC operates M-PESA in Ethiopia and has announced an open API programme for Ethiopian developers. API products, onboarding and fees **[TO VERIFY]**. May be reachable via Chapa if Chapa adds it.

### 4.4 Payment security requirements
No card data touches Telalaki systems (hosted checkout only → minimal PCI DSS scope, SAQ A-type posture). Amounts always from server records, never from client. See DOC-18 §8.

## 5. SMS and OTP
| Aspect | Specification |
|---|---|
| Primary | **AfroMessage** — **[VERIFIED-PUBLIC]** Ethiopian A2P SMS platform, reported as integrated with both Ethio telecom and Safaricom Ethiopia; REST API for single/bulk SMS and an OTP challenge/verify API; SDKs exist. |
| Design decision | Telalaki **generates and verifies OTPs itself** (hashed in `otp_challenges`) and uses the provider only to *send* SMS — keeps the auth logic provider-independent. |
| Uses | OTP, receiver tracking link + delivery code, trip notifications to receiver, payment reminders, account alerts |
| Authentication | API token (Bearer) server-side; registered **sender ID "TELALAKI"** (Q-16) |
| Costs to investigate | Per-SMS price per operator, sender-ID registration fee, Amharic (Unicode) messages use more segments — keep templates ≤ 70 Unicode chars per segment where possible |
| Failure handling | Retry once after 10 s; failover to secondary provider if primary fails twice or DLR failure rate > 20 % in 10 min; user can request voice/alternate OTP later (post-MVP) |
| Alternatives / secondary | Another local aggregator (e.g., HahuCloud SMS — capabilities [TO VERIFY]); international providers (Twilio, Infobip, Sinch) — delivery rates and sender-ID rules for Ethiopia [TO VERIFY] |

## 6. Push notifications — Firebase Cloud Messaging
| Aspect | Specification |
|---|---|
| Purpose | Trip status, offers fallback, payment and account events |
| API | FCM HTTP v1 (`projects/{id}/messages:send`) with service-account OAuth2; APNs via FCM for iOS later |
| Message types | **Data messages, high priority** for job offers (driver app shows full-screen notification); notification messages for informational events |
| Token management | Token stored on `devices`; refreshed on app start and `onTokenRefresh`; invalid-token responses delete token |
| Limitations | Delivery not guaranteed; OEM battery optimisation may delay; therefore offers primarily via WebSocket and push is fallback; drivers guided to disable battery optimisation for the app |
| Data residency | Push payloads contain no personal data beyond IDs and short localized text |
| Costs | FCM itself has no per-message charge at time of writing — **[TO VERIFY]** current terms |
| Alternatives | OneSignal, self-hosted (ntfy/UnifiedPush) — not needed at MVP |

## 7. Email
| Aspect | Specification |
|---|---|
| Purpose | Admin invitations, password reset, report exports links, optional customer receipts |
| Provider | In-country SMTP relay (preferred for residency) or a transactional email provider (SES, Mailgun, Postmark) subject to legal approval |
| Requirements | SPF, DKIM, DMARC on `telalaki.et`; bounce handling; no sensitive data in body (links to authenticated pages) |
| Failure handling | Queue retries for 24 h; admin-visible failure status |

## 8. Cloud / object storage
| Aspect | Specification |
|---|---|
| Purpose | Documents, photos, signatures, receipts, exports |
| Technology | S3-compatible API: MinIO cluster in-country (default) or provider object storage |
| Buckets | `telalaki-{env}-private` (all user files, no public access), `telalaki-{env}-public` (vehicle category icons, static) |
| Security | Server-side encryption (SSE-S3/KMS), bucket versioning, pre-signed PUT (10 min) and GET (5 min) URLs, content-type and size enforced in policy, malware scanning (ClamAV worker) before `CLEAN` |
| Lifecycle | Non-attached uploads deleted after 24 h; retention per DOC-04 §5.3 |
| Failure handling | Upload failure → client retries with new URL; storage down → booking can continue without cargo photos (optional), driver pickup/delivery photos queued offline |

## 9. Monitoring and logging
| Component | Purpose |
|---|---|
| Prometheus + Alertmanager | Metrics and alerting (SLOs, queues, DB, Redis) |
| Grafana | Dashboards (technical + business) |
| Loki + Promtail | Centralized logs (JSON) |
| GlitchTip / Sentry (self-hosted) | Error and crash tracking for backend, Flutter apps, admin (ADR-010) |
| External uptime monitor | Synthetic checks of public endpoints from outside the country (metadata only) |
| Alert channels | Email + Telegram/SMS for on-call (provider TBD) |

## 10. National ID verification (Fayda) — R2 (Q-07 resolved: manual verification at MVP)
Electronic verification against the national digital ID would strengthen driver KYC. Access conditions, APIs and legal basis are unknown → MVP uses **manual document review**; adapter port `IdentityVerificationProvider` reserved.

## 11. Summary matrix
| Integration | MVP | Criticality | Fallback |
|---|---|---|---|
| Google Maps | Yes | High | Pin-drop, straight-line pricing |
| Device GPS | Yes | Critical | Offline buffering |
| Chapa | Yes | High | Cash |
| telebirr direct | R1.1 | Medium | Chapa |
| M-PESA | Later | Low | Chapa |
| AfroMessage SMS | Yes | Critical (OTP) | Secondary SMS provider |
| FCM | Yes | High | WebSocket, SMS for critical |
| Email | Yes (admin) | Low | Retry |
| Object storage | Yes | High | Offline queue |
| Monitoring | Yes | High | — |

## 12. Sources (checked 2026-12-05)
- Ethio telecom developer portal — In-App SDK Integration introduction: https://developer.ethiotelecom.et/docs/In%20App%20SDK%20Integration/Introduction
- Shega — Chapa officially launches payment gateway service (NBE licence May 2022; telebirr, CBE Birr, Awash Birr): https://mediav3-dev.shega.co/news/chapa-officially-launches-payment-gateway-service
- Chapa developer changelog (split payments, transfers, webhooks, test mode): https://developer.chapa.co/changelog-posts/
- Shega — AfroMessage rising as Ethiopia's SMS powerhouse (Ethio telecom and Safaricom integration): https://shega.co/news/afromessage-is-rising-as-ethiopias-sms-powerhouse
- AfroMessage Python SDK (SMS + OTP API): https://pypi.org/project/afromessage/0.1.3/
- Safaricom M-PESA Ethiopia open API launch: https://techafricanews.com/2025/03/17/safaricom-m-pesa-unlocks-innovation-at-jimma-university-with-open-api-launch
