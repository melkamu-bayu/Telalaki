# Telalaki Documentation — Change Log

## 1.2.42 — 2026-12-09 — Samsung A54 results: driver app defects fixed
- **Device testing (`docs/12-testing/ANDROID-DEVICE-TESTS.md` §6):** first results on a Samsung A54 (Android 16) over USB. Sign-in, consent, notification permission, the location service, offers, accepting a job and offline steps were tested; the camera steps, movement, Doze, battery settings and TalkBack still need the tester.
- **Defects found on the device and fixed, each with a regression test that fails on the old code:**
  - development builds were refused as "Update required" (version 0.1.0 under the 1.0.0 floor);
  - going offline left the location service and its notification running (stream restart race);
  - going online and locking the phone at once: Android refused the location service from the background and One UI froze the app, so positions stopped; going online also waited 15 s for a first fix;
  - reopened without a network, the app stopped at "Can't connect to Telalaki". The account, app-config, checklist and open job are now kept from the last successful load and used only when there is no network; signing out deletes them;
  - saved steps were doubled in storage after a restart (the server applied them once);
  - after a refused saved step, the job title showed a later held step instead of the trip's status.
- **Open:** one sign-out on the phone that the server did not cause, probably "Log out" tapped offline; not reproduced.

## 1.2.41 — 2026-12-07 — Release engineering, device testing and deployment configuration
- **Android signing:** release builds use an upload key from the git-ignored `key.properties` or CI secrets, and stop with "No upload key" otherwise. The previous template silently signed releases with the debug key. CI checks the refusal and compiles release (R8) and profile APKs for both apps.
- **Device testing:** `docs/12-testing/ANDROID-DEVICE-TESTS.md`, 20 hardware cases (Samsung A54 first) with the evidence to record. Supporting changes:
  - debug and profile builds may use plain HTTP to a development backend; release keeps Android's HTTPS-only default;
  - the local stack can be bound to the LAN for a test (`DEVICE_TEST_BIND`, `S3_PUBLIC_ENDPOINT`); the default is unchanged.
- **Driver app:** after location consent, Android 13+ asks for the notification permission, so the "you are online" notice is visible. Refusing shows an explanation and does not block work (regression test).
- **Release workflow:** `release.yml` runs on version tags. It builds signed, obfuscated AABs with checksums, and Trivy-scanned image tarballs with `SHA256SUMS`. It refuses to start without the `release` environment's secrets, and pushes and deploys nothing. Runbook: `docs/13-devops-deployment/RELEASE.md` (versions, signing, migrations, deployment, rollback, first-time setup).
- **Monitoring:** `infra/monitoring/alerts.yml` with promtool unit tests, including the cases that must not fire.
- **Kubernetes:** a provider-neutral base and a migration Job (`infra/k8s`), schema-validated in CI. The overlays wait for the hosting.
- **Blocker recorded:** no field-encryption key provider exists for staging or production, so those environments cannot start until Vault transit or a hosting secret manager is chosen.

## 1.2.40 — 2026-12-06 — Milestone 9.1 records (production preparation)
- **Defect fixed (forwarded addresses):** uvicorn trusts `X-Forwarded-For` only from `FORWARDED_ALLOW_IPS` (default 127.0.0.1). Behind an ingress, every request would have appeared to come from the ingress, putting all users on one OTP/tracking rate limit and recording wrong addresses in audit logs. The api and realtime processes now refuse to start in staging and production without it (exit 78; `*` is accepted with a warning). Verified with the runtime image.
- **Metrics (DOC-20 §14):** Prometheus on an internal `METRICS_PORT`, never routed by the ingress:
  - request counts and latency by full route template (bounded labels; ids never become labels);
  - trips active and searching, drivers online, outbox backlog and age, and a freshness timestamp.
  - Unit tests, an integration test against the real schema, and a scrape of the runtime image.
  - Found while testing: FastAPI 0.165 keeps only the innermost router's path on a route, so the `/v1` prefix is rebuilt (regression test).
- **Smoke tests:** `infra/smoke/smoke.py`, standard library only and read-only.
  - Checks health, readiness, public config, authentication refusal, tracking privacy and the web security headers (CSP nonce, nosniff, no X-Powered-By).
  - Admin login must redirect; `--production` adds https, HSTS, docs off, support phone set and approved legal texts.
  - Passed against the local stack and the API runtime image (the server version header is hidden there; the dev server shows it, as expected).
- **Restore check (DOC-26 §4):** `infra/backup/verify_restore.py` restores a `pg_dump` into a throw-away PostGIS container with the production role setup. It checks `pg_amcheck`, the migration version, exact row counts, ledger invariants and the app role's grants. Local run passed: 73 tables, 593 rows, 7 s.
- **HSTS** on the public website, matching the admin portal.
- **Documentation:** `docs/13-devops-deployment/PRODUCTION-READINESS.md`: status, the object-storage recommendation (provider S3 in Ethiopia if it meets the criteria, otherwise SeaweedFS; decision pending the hosting), proxy rules, deployment additions, alert rules, and the list of items needed from the owner.
- **CI:** gitleaks flagged two made-up tracking tokens in the 1.2.39 public-web tests. They are recorded in `.gitleaksignore` by fingerprint with the reason, and the history scan is clean.
- **Regression run:** backend unit 247 and integration 184 (Docker), admin 42 + lint and types, public web 11 + build, driver app 24 (+1 live, skipped), customer app 9, core package 36.

## 1.2.39 — 2026-12-06 — Milestone 8.7 records (public landing page)
- **Landing page (DOC-07 §3: public web is landing + tracking; DOC-01: nothing beyond a landing page):** replaces the "under development" placeholder. All content is in English and Amharic:
  - what Telalaki does, how it works in four steps, and the five vehicle categories active at launch (trucks later, per DOC-01);
  - that goods only are carried (never passengers) and dangerous or illegal goods are refused;
  - "Drive with Telalaki";
  - the cities served and the support phone, read from the public app configuration (API-014) and omitted when unavailable;
  - a "track a delivery" form that accepts the SMS link or the bare token and works without JavaScript.
- **No invented facts:** no prices, no store links (the apps are not published; the page says links will appear), and no terms or privacy links until counsel-approved texts exist.
- **Defect avoided (verified on a running server):** Next.js turns redirects from route handlers into absolute URLs using the server's own host name, ignoring the proxy's `Host` and `X-Forwarded-Host`. In the container that would have sent visitors to `0.0.0.0:3001`. `/track` therefore answers with a relative meta refresh (no-store, no-referrer, noindex) and never echoes the input. The admin portal's `redirect()` responses were checked and stay relative.
- **Tests:** vitest 11 (link parsing, refusal of anything else, the config fetch and its failure, the `/track` response). Lint, type check and production build pass. The page was checked against the local API.

## 1.2.38 — 2026-12-06 — Milestone 8.6 records (driver location while online)
- **Defect fixed:** the driver's position was sent only by the work-screen heartbeat, which pauses while a job is open. During a job, which is when customers and receivers track their goods, no positions reached the server. Positions are now reported by their own service for as long as the driver is online, on a job or not. Regression test added.
- **Background location (DOC-12 §7, §10):**
  - While online, positions come from a location foreground service with an ongoing notification ("Telalaki: you are online") on Android (`FOREGROUND_SERVICE_LOCATION`, `POST_NOTIFICATIONS`). On iOS the when-in-use permission is used with the background indicator (`UIBackgroundModes: location`).
  - Background-location ("Always") permission is not requested, as the spec says.
  - Fixes arrive every 10 s or 25 m and are sent in batches of up to 100. They are kept when the network is down.
- **Consent:** before the first time online, the driver is told what is shared, when, that it stops offline, and how to allow background running in battery settings. The answer is kept on the device.
- **Auto-offline:** after 30 minutes without movement (100 m) or a tap, the driver is asked whether they are still working. With no answer within 2 minutes they go offline and are told why. The 30-minute value is from the spec; the 2-minute wait is a [BASELINE] choice.
- **Not verified on a device:** there is no Android SDK or device on the development machine. CI builds the Android debug APK (manifest merge), but the foreground service, notification, screen-off behaviour and battery-optimisation behaviour on real phones (e.g. Tecno, Infinix, Samsung) must be checked on hardware. The Android 13+ notification permission prompt is not yet requested at runtime: it belongs with push-notification onboarding, which needs the FCM project.

## 1.2.37 — 2026-12-06 — Milestone 8.5 records (offline job steps, image scan clean-up, local test data)
- **Driver steps without network (DOC-12 §8, FR-DRV-16):** arrival at pickup, start loading, picked up, arrival at drop-off, delivered and cannot deliver are saved on the device and sent in order.
  - Each step keeps its event id, time and location from when it was taken. Proof photos are stored on the device and uploaded first.
  - The queue file is replaced atomically and survives the app being killed. It is sent when the job screen opens, on every heartbeat and every 15 s.
  - A step the server refuses later (e.g. the trip changed) is kept, marked failed and shown with a support call.
  - A step refused while the driver is still online (too far from the stop, wrong code) is returned at once for correction, as before.
  - Driver cancellation and customer no-show remain online-only.
  - **Deviation:** a JSON journal file (`lib/work/outbox.dart`) is used instead of drift, which would add code generation and a native SQLite dependency for a short queue. The behaviour specified in §8 is unchanged.
  - **Tests:** network loss across three steps, a reply lost after the server applied a step (sent once), an app restart with queued steps (same event ids and times), a later refusal with the support banner, and the file store across instances.
- **Container scans:** the web runtime images no longer include npm and corepack. Their bundled `tar` was the remaining HIGH finding; the servers run with `node` alone.
- **Local data:** the live test's driver, vehicle, customer and three trips were removed from the local development database in one checked transaction, along with their ledger rows (shared account balances re-verified) and six local photos.

## 1.2.36 — 2026-12-06 — Milestone 8.4 records (driver money screens, live job check, security gates)
- **Security CI:** the security workflow now runs pip-audit on the locked Python runtime dependencies and Bandit on the backend source (medium severity and confidence and above), both failing the build. It also runs Trivy on the three container images (fixable HIGH/CRITICAL). First results:
  - pip-audit: no known vulnerabilities.
  - Bandit: no findings.
  - Trivy: 7 HIGH OS-package findings in the backend image (OpenSSL, zstd), fixed by applying Debian security updates in the runtime stage. The web images now apply Alpine updates too.
  - Running these tools locally was blocked by the agent's permission mode, so they run in CI.
- **Bug fix (sign-out on a wrong code):** a wrong or expired confirmation code (`OTP_INVALID`, `OTP_EXPIRED`, `MFA_INVALID`, `INVALID_CREDENTIALS`, all 401) on a signed-in call ended the session, signing the user out. This affected adding a payout method and changing the phone number. Such answers are now ordinary errors; `UNAUTHENTICATED` still ends the session. Regression tests added.
- **Driver account (DS-23…27):** from the approved home screen:
  - Earnings (today, this week or a date range; totals and a per-trip breakdown, with how commission works).
  - Wallet (balance owed either way, warning and blocking limits, statement). Top-up is shown as not available until Chapa exists.
  - Payouts (payable amount and why a payout cannot be requested; methods masked to the last four digits; adding a method is confirmed with an SMS code and the 24 h cooling period is shown; one request a day with an `Idempotency-Key`; history).
  - Job history with filters, and performance (rating, 30-day rates, warnings explained).
- **Live check of the driver app:** `apps/driver_app/test/live_job_test.dart` runs the app's own API layer against a running local stack (skipped unless `TELALAKI_LIVE` is set). The run completed a real job: real dispatch offer, accept, geofence refusal, replayed event applied once, photo uploads to object storage, delivery code (wrong then right), cash, rating. It then read earnings, wallet, statement, payouts, history and performance. Verified in the database: SEARCHING → … → COMPLETED, PAID, 2 photos. No integration defects in the driver API layer. The fare is before rounding and the customer pays the rounded total, which is by design.
- **Verified:** core 36, driver 21 (one live, skipped in CI), customer 9 tests; analyzers clean.

## 1.2.35 — 2026-12-06 — Milestone 8.3 records (public web: receiver tracking page)
- **`/t/{token}` (API-055, FR-CUS-29/30):** the link the receiver gets by SMS opens a page with the trip reference, the status in English and Amharic, the vehicle category and plate once a driver is assigned, an ETA, and when the driver's position was last updated. The page also reminds the receiver to give the delivery code only on receipt.
  - Unknown, malformed and expired links look the same. Rate limiting and an unreachable backend each show a message.
  - The page refreshes every 15 s until the delivery ends. There is no map yet (no Google Maps key).
- **Privacy and security:** the page is rendered on the server, so the token is not sent to any third party. Pages are `no-store`, `Referrer-Policy: no-referrer`, `X-Robots-Tag: noindex`. Every page now gets a per-request nonce Content-Security-Policy (`src/proxy.ts`), like the admin portal.
- **Deployment requirement:** `PUBLIC_API_URL` is required in production. The backend rate-limits tracking per client IP and the page forwards `X-Forwarded-For`. The public web server must therefore be among the backend's trusted forwarders; otherwise all receivers share one limit.
- **Verified:** 5 unit tests (vitest, newly added to public_web), lint, typecheck and a production build. A live check against the local stack used a real booking with a known token: the page and headers are correct, invalid and malformed links show the expired message, and all scripts carry the nonce. The test booking was removed afterwards.

## 1.2.34 — 2026-12-06 — Milestone 8.2 records (driver app: going online and doing jobs)
- **Going online (DS-13/14, API-072/073):** an approved driver opens Work from the welcome screen. Going online asks for location permission first, and the backend's eligibility reasons are shown (inactive account, vehicle, expired documents, blocked wallet). While online, the app uploads its position every 10 s; this is also the heartbeat. Leaving the screen goes offline.
- **Offers (DS-15, API-074…076):** the offer card shows the countdown, the driver's earning and the fare, pickup and drop-off areas with distances, goods size, weight and handling, helpers and payment method. There is no address or contact before accepting (FR-DRV-07). Accepting sends an `Idempotency-Key`; declining asks for a reason.
- **The job (DS-16…22, API-077…080):** the buttons follow the backend's `allowed_events`. Each event carries the current GPS fix and a device `event_id` that is kept across retries, so a resent event is applied once.
  - Arrival: outside the 300 m geofence is refused. With a poor fix (worse than 100 m) the driver may arrive by describing where they are, and the arrival is flagged.
  - Pickup: 1-5 camera photos and a "goods differ" flag.
  - Delivery: the receiver's 4-digit code (wrong codes show the attempts left), the receiver's name and photos.
  - Exceptions: cannot deliver (reason and photos), driver cancel (reason), and customer no-show (the app logs each call opened from the job screen and sends them).
  - Cash (API-090): the full amount completes the trip; a different amount needs a note and goes to support. Then the driver rates the customer (FR-DRV-20).
- **Limits:** location is shared only while the app is open (foreground). Background tracking needs a foreground service and the platform reviews for it, and is not built. There is no map or navigation yet (no Google Maps key); the job shows the addresses, landmarks and coordinates. The offline event queue (FR-DRV-16) is partial: a retried event reuses its id, but events are not stored on the device across restarts.
- **Amharic:** 120 new strings need a native speaker's review.
- **Verified:** `flutter analyze` is clean. 13 driver widget tests pass, 4 of them new, against a fake that applies the backend's event rules. The fake covers the geofence and override, the photo and code checks, the state machine, cash and rating. Not yet run against the live API from the app.

## 1.2.33 — 2026-12-06 — Milestone 8.1 records (customer app: booking, tracking, cancel, rating)
- **Booking (CS-06…CS-15):** home lists the service types and any active trips. The booking flow is: pickup, drop-off, goods, vehicle and price, then review and Book now.
  - Goods: category, size, weight and handling. Prohibited categories cannot be chosen; size is required where the category needs it. Photos come from the camera or gallery and are uploaded as `CARGO_PHOTO`. The prohibited-goods declaration is required.
  - Vehicle and price: every category is shown with its total, breakdown and pickup ETA, or the reasons it does not fit. Changing helpers or floors re-quotes. The test-price banner is shown while `pricing_status` is `PLACEHOLDER`.
  - Review: receiver (me or someone else, with Ethiopian phone validation), the customer's own order reference, and a booking `Idempotency-Key`.
- **No map yet:** no Google Maps key is configured. A place is the phone's location (geolocator; permission denial is handled) or a saved place, checked against the service area, plus a typed address and landmark. Address search and the map pin wait for the key.
- **Cash only:** digital payment is shown but disabled ("Not available yet") until Chapa is configured. The app does not offer a checkout it cannot complete.
- **Trip (CS-16…CS-21):** status, driver, vehicle and plate, the delivery code, and the price. The screen refreshes every 10 s and on pull. Cancel shows the fee preview, asks for a reason and sends an `Idempotency-Key`. Rating offers stars and tags. The Trips tab shows history.
- **Backend fix (FR-CUS-06):** booking now refuses furniture or large appliances without a photo (`422 PHOTO_REQUIRED`, field `cargo.photo_file_ids`). The rule was in the spec but was not enforced. Integration tests now upload a real cargo photo; a new check covers the refusal.
- **Amharic:** about 150 new strings need a native speaker's review before release.
- **Verified:** `flutter analyze` is clean. 9 widget tests pass, covering the full furniture booking, rating, and denied location permission against a fake that follows the API contracts. The quote models were also parsed against the real local API. Backend: 245 unit and 183 integration tests pass.

## 1.2.32 — 2026-12-06 — Milestone 7.2 records (admin web: finance and support screens)
- **Finance (AS-20…24, API-270…284):** tabs for payout batches, adjustments, payments and cash reconciliation (global finance roles only; the backend refuses city-scoped grants).
  - Payout batches: generate last week's batch, approve (not by the admin who generated it), cancel with a reason, execute and download the transfer file. **No payout provider is connected:** batches are paid by manual bank transfer, and finance records each payout's result (bank reference, or why it failed).
  - Adjustments: propose a signed amount on a driver wallet or a customer's balance owed; another admin approves (posts to the ledger) or rejects. The page hides the decision from the proposer, and the backend enforces it.
  - Step-up: executing a batch and downloading the transfer file ask for a current authenticator code (`REAUTH_REQUIRED`), then retry. New BFF action `POST /bff/auth/step-up`. The transfer file (full account numbers) is fetched by POST with the CSRF header and never cached.
- **Support (AS-25/26, API-300…305):** queue views (open, mine, unassigned, SLA at risk, resolved, closed) and priority filter; the ticket page shows the thread with internal notes marked. Agents can assign to themselves, change priority, move status along the allowed transitions (a resolution code is required to resolve), reply or add internal notes, and record an incident investigation (outcome, compensation decision, driver action) and close it. Recording compensation does not pay it: that is a finance adjustment.
- **Verified locally:** 61 end-to-end checks through the production portal build and BFF against the Docker stack, with two real admins, TOTP and step-up (operations, customers, trip cancel with idempotency, support, maker-checker adjustments, transfer file).
- **CI:** gitleaks flagged a random UUID in a unit test (`generic-api-key`) in commit 02ab9b1. It is a false positive: the fingerprint is listed in `.gitleaksignore` and the constant renamed. History was not rewritten.

## 1.2.31 — 2026-12-06 — Milestone 7.1 records (admin web: operations screens)
- **Dashboard (AS-04, API-210/211):** the home page shows live alerts (SOS, stuck trips, lost GPS, failed payments, expiring documents; linked to the trip or driver) and the figures for today, 7 days, 30 days or 12 months, with a daily table. Admins without `dashboard.view` see the welcome page.
- **Trip desk (AS-13/14, API-250…255):** trip list with status tabs and search by reference or customer; trip detail with summary, parties, money, timeline, proofs, offers, payments, tickets and ledger postings. Actions, shown only with the permission and in the allowed states:
  - cancel on behalf of the customer, driver or Telalaki, with a fee from 0 up to the amount the backend allows;
  - assign or reassign by driver ID, with a reason. When the goods do not fit, the failing rules are listed and the admin must tick each F2–F7 rule to override it; F1 is shown as never overridable;
  - proof-of-delivery override with the receiver's name and how delivery was verified.
- **Customers (AS-16/17, API-220…223):** list with search, status tabs and an "owes money" filter; detail with profile, balance owed, trips, payments, tickets and ratings; suspend and reactivate with a reason.
- **Live operations (AS-12, API-212):** online drivers as a list (state, current trip, plate, last position, stale marker). **The map view is not built: it needs the Google Maps key, which is not configured.**
- **Audit log (AS-30, API-320):** read-only, filter by actor, action, entity, keyset pages, before/after state on demand.
- **BFF:** the trip actions require a UUID `Idempotency-Key`, which is forwarded; the browser keeps the same key while the form is unchanged, so retrying after a network error cannot act twice. Problem extras (`detail`, `reasons`, `fit_reasons`) are passed to the browser only as short strings or string lists.
- English only (DOC-13 §1).

## 1.2.30 — 2026-12-06 — Milestone 6.10 records (manual assignment, POD override)
- **Manual assignment and reassignment (API-253, FR-ADM-TRP-02, FR-SYS-16):**
  - Assign a searching trip, or reassign one before loading starts (driver assigned or at pickup). A reason is required.
  - The new driver must be able to take trips (active, valid documents and vehicle, wallet not blocked) and must not be on another trip. Being online is not required: the dispatcher has usually phoned them. 422 `DRIVER_NOT_ELIGIBLE` lists why; 409 `DRIVER_BUSY`.
  - The driver's vehicle must be of the booked category (422 `VEHICLE_CATEGORY_MISMATCH`), and the goods are checked against that vehicle. **F1 (goods the category may not carry) can never be overridden** (422 `GOODS_NOT_ALLOWED`). F2–F7 only when the admin names each failing rule in `override_fit` (422 `FIT_OVERRIDE_REQUIRED` returns the failing rules). The override is recorded on the trip (`fit_override_by`, `fit_override_reason`) and in the audit log.
  - Everything happens in one transaction under the trip lock, so the matching engine never offers the trip in between. The previous assignment ends as `REASSIGNED`. The previous driver is told (`trip.reassigned_by_admin`); the customer gets the usual "driver assigned" message, and the receiver a new tracking link.
- **Proof-of-delivery override (API-255, FR-ADM-TRP-04):** at the drop-off (or after a failed delivery), when the receiver has no code and support has verified the delivery. Needs the receiver's name and how it was verified (≥ 20 characters). Recorded as an `ADMIN_OVERRIDE` delivery proof with the admin and the reason; the trip becomes DELIVERED and payment follows as usual; the driver is freed. Audited.
- **Idempotency:** API-253, API-254 and API-255 now require an `Idempotency-Key`, as the inventory marks them (I). A retry returns the first answer; the same key with another body is 409 `IDEMPOTENCY_KEY_REUSED`. **Admin cancel (API-254) did not require it before: callers must now send one.**
- **Migrations:** 0023 (`trip.reassigned_by_admin` texts; **Amharic to be reviewed**).

## 1.2.29 — 2026-12-06 — Milestone 6.9 records (profile, saved places, phone change)
- **Saved places (API-033…036, FR-CUS-02):** label, type (home, work, shop, warehouse, other), location, address, landmark note (≤ 200), contact name and phone. At most 20 per customer (409 `SAVED_PLACES_LIMIT`); oldest first. Only the owner sees or changes them. Table `saved_places` as in the reference schema, plus `updated_at`.
- **Edit profile (API-006, FR-CUS-01):** `PATCH /v1/me` changes name, email, language and profile photo (the user's own clean `PROFILE_PHOTO` upload; the replaced photo is released for the stale-upload purge). Email clashes are 409 `EMAIL_IN_USE`.
  - A driver's name is verified against the ID: once the application is submitted it can no longer be changed in the app (409 `NAME_LOCKED`); support changes it.
- **Phone change (API-010/011, FR-AUTH-08):** a code to the current number and one to the new number; both are required. Whether the new number already has an account is only said after both codes are right (409 `PHONE_IN_USE`), so the endpoint cannot be used to probe numbers. On success every other session is signed out and the change is audited. Losing the old SIM is handled by support. The usual code limits apply to both numbers.
- **Document discrepancy:** API-032 (`PATCH /v1/customer/profile`) lists selfie, gender and emergency contact "while the application is editable", but those exist only for drivers (reference schema, FR-CUS-01). It appears to be copied from API-062. Customers edit their profile through `PATCH /v1/me`; API-032 is not implemented until the docs are corrected.
- **Not in this milestone:**
  - **Promo codes (API-038, API-268, FR-CUS-12, FR-ADM-PRC-04):** DOC-28 schedules them for R1.1 ("may move into MVP if capacity"); moving them is a product decision. Quotes, trips and cash settlement already carry the discount.
  - **Maps proxy (API-018…020, FR-CUS-03):** blocked by the Google Cloud project and server key (DOC-17 §2), like the Routes adapter. Until then the apps use pin-drop, landmark notes and saved places, as DOC-17's failure handling describes.
- **Migrations:** 0022 (`saved_places`).

## 1.2.28 — 2026-12-06 — Milestone 6.8 records (finance and payouts)
- **Payout methods (API-087…089, FR-DRV-19):**
  - Bank account (bank code, 8–20 digits) or mobile wallet (telebirr, CBE Birr, M-Pesa; an Ethiopian mobile number). At most 5; one default.
  - Adding one needs an SMS code (`PAYOUT_METHOD_CHANGE`) and is usable only after `payout.method_cooling_hours` (24). The driver is notified (`payout_method.added`).
  - Account numbers are envelope-encrypted (AES-GCM, bound to the row); only the last four digits are ever returned. A method with an open payout cannot be removed.
- **Payout requests (API-090/091, FR-DRV-18, DOC-16 §10):**
  - The driver sees balance, held, payable and the minimum (`payout.minimum_santim`, 500 ETB), with the reason a request is not possible.
  - At least the minimum, at most what is payable, `payout.driver_requests_per_day` (1) a day; needs an Idempotency-Key.
  - Money leaves the wallet when the payout is created (Dr wallet, Cr payout clearing); a failure or cancellation reverses it.
  - **Holds:** earnings of trips with an open incident stay in the wallet until the incident is closed.
- **Payout batches (API-280…283):**
  - Generated by finance or by the Monday 06:00 EAT job: drivers' requests plus every wallet at or above the minimum with a ready default method and no open payout.
  - Approved by a different admin (maker-checker, enforced in the database too); can be cancelled before execution.
  - **Executed by manual bank transfer.** No payout provider is configured, so the documented manual path is used: execute (MFA step-up), download the transfer file (CSV with full account numbers; step-up and audited), pay at the bank, then record each payout's result. Success records the bank reference (Dr clearing, Cr platform bank); failure returns the money to the wallet. The driver is notified either way (`payout.succeeded` / `payout.failed`). The batch ends COMPLETED or PARTIALLY_FAILED.
- **Manual adjustments (API-278/279, FR-ADM-FIN-03, DOC-16 §9):** a driver's wallet or a customer's balance, with a reason (and optionally a trip or ticket). Proposed by one admin and posted only when a different admin approves; rejections are kept. Held in the new `ledger_adjustments` table (not in the reference schema).
- **Finance views:** payments list and detail (API-270/271); any ledger account's entries (API-277); cash reconciliation per driver (API-276, FR-ADM-FIN-03): cash trips and cash collected, commission owed, digital earnings, cancellation fees, top-ups, payouts and adjustments for the period, with the balance and wallet state.
- **Access:** finance endpoints need grants for all cities (`finance.view`, `finance.adjust`, `finance.approve`, `finance.payouts`). Every change is audited.
- **Blocked by external dependencies (not implemented):** provider payouts (Chapa transfers), refunds (API-273…275), re-verifying payments with a provider (API-272) and wallet top-ups (API-086). These all need a payment provider, which is not configured. Finance reports and exports (FR-ADM-FIN-05) come later.
- **Migrations:** 0021 (payout tables, adjustments, the link from ledger transactions to payouts, payout settings, payout texts; **Amharic to be reviewed**).

## 1.2.27 — 2026-12-06 — Milestone 6.7 records (admin trips, customers, dashboard)
- **Trip desk (API-250/251, FR-ADM-TRP-01):**
  - List with filters: status (or all active), city, service type, vehicle category, driver, customer (phone or name), payment method and status, trip or order reference, request dates.
  - Detail: the customer's view plus parties, the full timeline (actor, reason, location, offline time), offers, proofs, photos (5-minute links), money breakdown, ledger postings, payments and tickets.
  - The delivery code is never shown to staff; proof-of-delivery override (API-255) comes later.
- **Admin cancellation (API-254, FR-ADM-TRP-03, DOC-16 §7):**
  - Until pickup, on behalf of the customer, the driver or the platform, with a reason code and a note.
  - The admin chooses the fee: 0 up to the C3 amount, never more. `GET /v1/admin/trips/{id}/cancellation` shows the limit. A fee needs an assigned driver, who receives it less commission.
  - Audited; the customer and the driver are notified (`trip.cancelled_by_admin`).
- **Live drivers (API-212):** online drivers with their latest position, plate and state (idle, offered, on a trip). It is polled; the admin WebSocket topic is not implemented yet.
- **Customers (API-220…223, FR-ADM-CUS-01/02):**
  - List: search by phone or name, filter by status, registration dates and unpaid balance.
  - Detail: profile, balance owed, latest trips, payments, ratings given and received, tickets.
  - Suspend and reactivate, with a reason. A suspended customer cannot get prices or book (403 `CUSTOMER_SUSPENDED`); trips already booked continue. Audited and notified (reusing the `account.*` texts).
  - Customers have no city: a city-scoped grant sees customers with a trip in its cities.
- **Dashboard (API-210, FR-ADM-DSH-01):**
  - Periods: today, 7 d, 30 d, 12 m or custom days (Ethiopian time).
  - Figures: customers, drivers by status, online drivers, active trips by status, completed, cancelled by party, no driver found, match rate, median time to match, GMV, commission, digital share, average driver rating, open tickets by priority, and a daily series.
  - **Not yet:** unmet-demand areas (needs analytics events). Net revenue shows the commission on completed trips; cancellation-fee commission is in the ledger but not in this figure.
- **Alerts (API-211, FR-ADM-DSH-02):**
  - SOS; stuck trips (`trip.stuck_alert_minutes`, overridable per service type); GPS lost (`trip.gps_lost_alert_minutes`, 5); payments failed in 24 h; driver documents expiring within 7 days.
  - Most urgent first. Payout failures come with payouts.
- **Audit viewer (API-320, FR-ADM-AUD-01):** filter by actor, action (exact or prefix), entity and dates; newest first, paged. Read-only; needs an all-city `audit.view` grant.
- **Structure:** each module exports its own admin queries. The trip desk lives in dispatch (offers and ending assignments); dashboard, alerts and customers live in reporting; the audit viewer lives in admin. No module reads another module's tables.
- **Migrations:** 0020 (alert settings, `trip.cancelled_by_admin` texts; **Amharic to be reviewed**).

## 1.2.26 — 2026-12-06 — Milestone 6.6 records (live tracking and receiver SMS)
- **Trip GPS tracks (FR-SYS-03):**
  - While a driver is on a trip, every usable point (REST batch or WebSocket) is stored in `trip_location_points`, monthly partitioned as in the reference schema. Replayed points are stored once.
  - Partitions come from `ensure_trip_location_partitions`, a SECURITY DEFINER function owned by the migrator that can only add months to this table. The app role gets EXECUTE and still has no DDL rights.
  - A daily worker job keeps 3 months ahead.
  - Points are written directly per upload rather than buffered in Redis (DOC-07 §8 describes a 10 s buffer). This is fine at current volumes; revisit after load tests.
- **Customer live location (API-045, FR-CUS-18):** the driver's latest fix, `stale` after 2 min, and an ETA. Before pickup the ETA is to the pickup, after it to the drop-off, and 0 at a stop.
  - **The ETA is a straight-line estimate with the offer detour factor, not a routed ETA** (Google Routes is not configured).
- **Receiver SMS (FR-CUS-29):**
  - On assignment: tracking link, delivery code, driver's first name and plate. On arrival at the drop-off: a second message.
  - Sent in the customer's language (the receiver's is unknown), SMS only; the receiver has no account.
  - The tracking token is stored only as a hash on the trip; the worker gets it sealed (AES-GCM) in the outbox event. A reassignment issues a new link.
  - **Amharic texts to be reviewed.**
- **Public tracking (API-055, FR-CUS-30):**
  - No login. Shows reference, status, vehicle category and plate, position and ETA; no customer or receiver data.
  - Valid until 1 h after a terminal status. Unknown and expired links look the same (404).
  - Rate-limited per IP, `no-store`, `no-referrer`, `noindex`.
  - The web page itself comes with the public website; links use `PUBLIC_TRACKING_BASE_URL`.
- **WebSocket (API-013, DOC-10 §11):**
  - New `realtime` service: one-time tickets (60 s, single use, only the hash in Redis), and the sign-in session is checked again on connect.
  - `subscribe` to `trip:{id}` is allowed for the trip's customer or driver; the current status and position are sent at once.
  - Drivers send `location.update` (1–20 points, rate-limited).
  - `trip.location` at most every 3 s per subscriber; `trip.status` published by the notification worker after commit (up to ~5 s later).
  - Ping every 25 s, close after 10 s without pong. Fan-out uses Redis pub/sub, so no sticky sessions are needed.
  - **Not yet:** admin topics (`ops:city:{id}`), admin tickets, offers over WebSocket (drivers still poll), `allowed_actions` in `trip.status` (apps refetch the trip).
- **Admin GPS replay (API-252):** `trips.view`, city-scoped, thinned evenly to 5,000 points.
- **Configuration:**
  - `PUBLIC_TRACKING_BASE_URL` and `REALTIME_PUBLIC_URL` must be https/wss outside local/test; the API and worker refuse to start otherwise.
  - Locally the worker uses the Mailpit SMS stand-in, so notification SMS appear in Mailpit.
- **Migrations:** 0019 (tracks, partition function, receiver templates). The downgrades of 0017–0019 now keep sent notifications and only unlink their templates.

## 1.2.25 — 2026-12-06 — Milestone 6.5 records (cancellation fees and no-show)
- **Customer cancellation until pickup (API-043, FR-CUS-15/19, DOC-16 §7):**
  - Free while searching and within 120 s of assignment.
  - After the grace period: 50 ETB. **Waived** when the driver is more than 10 min later than the ETA given at assignment (now stored on the trip as `pickup_eta_at`).
  - After the driver arrives (or while loading): 20 % of the transport fare, at least the base fare. Never more than the fare.
  - After pickup cancellation is refused (exception flows only).
  - **A fee is charged only if the customer accepted that amount:** the cancel request carries `accepted_fee` from the preview. Otherwise `409 CANCELLATION_FEE_CHANGED` with the current fee.
  - The driver's assignment ends (`TRIP_CANCELLED`), the driver is free for new offers and is notified.
- **Preview (API-042):** scenario, fee, whether it was waived for a late driver, and when the free period ends. The trip view's `cancellation` and `allowed_actions` now use the same rules.
- **Customer no-show (FR-DRV-13, X9):**
  - The driver reports `CUSTOMER_NO_SHOW` after 15 min at the pickup and at least 2 calls logged by the app after arrival.
  - The trip is cancelled with the C4 fee. It is recorded as `SYSTEM` with reason `CUSTOMER_NO_SHOW`, so it does not count as the driver's cancellation.
  - The customer is notified (inbox, push and SMS templates in English and Amharic; **Amharic to be reviewed**).
- **Ledger:** a fee posts Dr CUSTOMER_RECEIVABLE C, Cr DRIVER_WALLET C − Kc, Cr PLATFORM_REVENUE Kc, at the trip's commission rate.
- **Unpaid fees:**
  - The next cash booking carries the amount (`payment.previous_balance`, `prior_balance_santim`). The driver collects fare plus fee, and the confirmation clears the receivable.
  - Digital bookings are refused while a fee is owed (`OUTSTANDING_BALANCE`), since digital payment is not available yet.
- **Rules (migration 0018):**
  - `cancellation_fee_rules` as in the reference schema, seeded per city with the [BASELINE] values. A vehicle category's own rule wins over the city default.
  - Settings `trip.no_show_wait_s` (900), `trip.no_show_min_calls` (2), `trip.late_driver_waiver_s` (600).
  - Cities added later need their own fee rules; without them the fee is 0.
- **Not implemented yet:**
  - Admin cancellation with fee override (API-254, admin trips).
  - Editing fee rules (API-266).
  - Releasing promotion redemptions on cancellation (promotions).
  - Paying a fee digitally.

## 1.2.24 — 2026-12-06 — Milestone 6.4 records (support and incidents)
- **Tickets for customers and drivers (API-051…054, FR-CUS-26, DS-27):**
  - Create, list (newest first, cursor), read and reply. A ticket may be linked to one of the user's own trips and carry up to 5 scanned attachments.
  - References are `TK-000001` from a sequence. Users never see internal notes.
  - Suspended users can still open tickets, so they can appeal (DOC-15 §19).
  - Replying moves `WAITING_ON_USER` back to `IN_PROGRESS`. A reply within 3 days of resolution reopens the ticket. Closed tickets refuse replies (`TICKET_CLOSED`).
- **Priorities and SLA [BASELINE] (DOC-15 §17):**
  - SOS is URGENT (5 min). Payment tickets and tickets about an active trip are HIGH (30 min). Others are NORMAL (8 h). Feedback is LOW (2 days).
  - Business hours are not defined yet (support hours TBD), so the targets run on calendar time.
- **Incidents (API-050, FR-CUS-27):**
  - The trip's customer or driver can report damage, loss, accident, safety or theft. This works during the trip and up to 72 h after delivery; later reports get `INCIDENT_WINDOW_CLOSED`.
  - Severity sets the priority. Damage and loss become disputes.
  - A CRITICAL incident raises `support.sos` for operations.
- **Driver SOS (API-093, FR-DRV-22):** idempotent. Opens an URGENT ticket with the location and accuracy, linked to the current trip, and raises `support.sos`. Calling the driver back is done by operations.
- **Cash mismatch:** a reported amount that differs from the fare now also opens a HIGH payment ticket for support.
- **Support desk (API-310…314, FR-ADM-SUP-01/02):**
  - Queue filters: open/status, priority, type, mine / unassigned / breaching SLA. Phones are masked in the queue and shown in full on the ticket.
  - Assign, change priority, move through the DOC-15 §17 workflow. Resolving requires a resolution code.
  - Public replies notify the user (`ticket.replied`, inbox and push templates in English and Amharic) and stop the SLA clock. Internal notes do neither.
  - Incident investigation records notes, outcome, compensation decision and driver action, then closes. A closed incident is read-only.
  - **The compensation is recorded, not paid:** paying it comes with refunds and adjustments (finance, M6.8).
  - Rating moderation hides a review and removes it from the ratee's average.
  - City-scoped agents only see tickets about trips in their cities. Every change is written to the audit log.
- **Auto-close:** hourly job. Waiting on the user for 7 days, or resolved for 3 days, closes the ticket.
- **Schema (migration 0017):** `support_tickets`, `ticket_messages`, `incidents` as in the reference schema, plus `ticket_reference_seq`.
- **Not implemented yet:**
  - Push delivery of replies (needs Firebase).
  - Paying out compensation (finance).
  - The admin web screens for the desk.

## 1.2.23 — 2026-12-06 — Milestone 6.3 records (notifications)
- **Notification service (FR-SYS-06, FR-SYS-12):**
  - A worker task (every 5 s, `notifications` queue) turns committed outbox events into notifications for the right people, in each user's language. It falls back to the other language if a template is missing.
  - Each event is handled in its own savepoint: a failing event is retried up to 5 times with the error recorded, and never blocks the others.
- **Events covered:**
  - Customers (DOC-11 §6): driver assigned, driver arrived, picked up, at drop-off, delivered, delivery failed, no driver found, driver cancelled (re-searching), payment received.
  - Drivers (DOC-12 §9): application approved / changes requested / rejected, account suspended / reactivated, wallet below warning / blocked, trip cancelled by the customer (once that cancellation exists).
  - Cash confirmation now raises the wallet events when a driver's balance crosses a limit.
- **Templates (migration 0016):**
  - `notification_templates` and `notifications` as in the reference schema, with 80 default templates (English and Amharic, inbox / push / SMS per the matrices).
  - An event's channels are the channels it has active templates for, so admins will control them through API-294.
  - Rendering only substitutes `{{name}}` placeholders and evaluates nothing.
  - **The Amharic texts need review by a native speaker.**
- **Inbox (API-024…026, DS-28):** newest first with unread count and cursor, mark one or all read. Each user sees only their own entries for the app they are signed in to; suspended users still see theirs.
- **SMS:** sent through the configured SMS provider (local: Mailpit). Failures retry once after 10 s (DOC-17 §5), then become `FAILED`. Without a provider each SMS is recorded `FAILED` ("SMS provider not configured") and never reported as sent.
- **Push is not sent:** Firebase Cloud Messaging needs a Firebase project and service account (owner action), so push templates are skipped. Nothing is recorded as pushed.
- **Not implemented yet:**
  - The receiver's SMS with tracking link and delivery code (comes with public tracking, M6.6).
  - The "driver arrived" SMS when the app is inactive for 2 minutes.
  - Payment reminders (digital payments). Ticket replies were added in 1.2.24.
  - Document-expiry and performance notices (scheduled jobs).
  - SMS delivery reports (API-102), email.
- **Note:** this worker is the outbox's only consumer and marks events processed. A future consumer (e.g. analytics) would need its own cursor.
- Verified:
  - Integration tests: trip events into the customer inbox in Amharic, privacy between users and apps, read and paging, processing once, driver SMS with retry and a recorded failure without a provider, and a broken event not blocking others.
  - Unit tests: rendering.
  - A live run with the real worker: 6 notifications delivered to the customer within seconds, and no failed outbox events.
- Scope and requirements are unchanged.

## 1.2.22 — 2026-12-06 — Milestone 6.2 records (ratings, driver history, earnings, performance)
- **Ratings (API-049/082, FR-CUS-23, FR-DRV-20):**
  - The trip's own customer rates the driver, and its driver rates the customer: 1–5 stars, optional tags, a comment of up to 500 characters.
  - One rating per side per trip (enforced by the database). Ratings are accepted only for completed trips, within 7 days of completion.
  - The customer's trip view shows `RATE` while a rating is possible, and the rating given; the driver's view has `can_rate` and `my_rating`.
  - Customer tags follow DOC-11 CS-17.
- **Rating averages (FR-SYS-11):**
  - The averages shown on drivers and customers are recomputed on every rating from the last 100 visible ratings.
  - Hidden (moderated) ratings are excluded, ready for API-314.
- **Driver job history (API-078):** every job the driver took, with outcome (in progress, completed, cancelled by the driver, reassigned, cancelled), the pickup and drop-off area, and the earning for completed jobs. Filterable and paginated.
- **Earnings (API-083, FR-DRV-17):**
  - Covers today, this week (from Monday, in the city's timezone) or a custom range of up to 93 days.
  - Totals: gross fares, commission, promo compensation (P on cash trips), adjustments, net, and cash collected; plus a per-trip breakdown.
- **Performance (API-092, DOC-15 §19):**
  - Shows the rating (last 100, and last 50) and the 30-day acceptance, completion and cancellation rates.
  - Flags: `RATING_WARNING` below 4.2, `RATING_REVIEW` below 3.8 (once 50 trips are rated), `CANCELLATION_WARNING` above 15 % and `CANCELLATION_FLAG` above 25 %.
  - Customers stay anonymous.
- Migration 0015: `ratings` as in the reference schema.
- **Choices recorded for review:**
  - DS-20 lists no tags for drivers rating customers. Proposed: `READY_ON_TIME`, `GOODS_AS_DESCRIBED`, `POLITE`, `KEPT_WAITING`, `GOODS_NOT_AS_DESCRIBED`, `RUDE`.
  - The driver's 7-day window matches the customer's (FR-DRV-20 gives none).
  - The on-time pickup rate (FR-ADM-DRV-04) is not computed yet: it needs a promised pickup time per trip.
  - The warnings and flags are shown to the driver. The notifications and ops review of DOC-15 §19 come with the notifications milestone.
- Verified: integration tests for ratings (windows, ownership, tags, once only, averages), job history, earnings and performance (including a driver cancellation); unit tests for tag rules.
- Scope and requirements are unchanged.

## 1.2.21 — 2026-12-05 — Milestone 6.1 records (ledger and cash confirmation)
- **Double-entry ledger (ADR-011, DOC-16 §11):** `ledger_accounts`, `ledger_transactions` and `ledger_entries` as in the reference schema. Amounts are integer santim, positive = debit. Every posting is checked to sum to zero with at least two accounts; the database checks it again at commit with a deferred constraint trigger, so an unbalanced transaction cannot be stored even by a bug. Entries and transactions are append-only for the application role (DOC-09 §9; covered by the grant-policy test). Each transaction has a unique idempotency key, so the same business event is posted once. Account balances are a cache updated in the same transaction, under locks taken in a fixed order.
- **Nightly reconciliation (DOC-16 §11):** a scheduled job (02:00 Addis Ababa) checks that every transaction sums to zero and every cached balance equals its entries, and logs an error otherwise.
- **Cash confirmation (API-081, FR-DRV-15, DS-19):**
  - After delivery the driver's trip view shows the cash to collect.
  - Confirming the full amount `T` records a `CASH` payment and posts the D-07 cash settlement: Dr DRIVER_WALLET `T − E`, Dr PROMO_EXPENSE `P`, Cr PLATFORM_REVENUE `K + S` (+ rounding).
  - The trip's final figures are recorded, the payment becomes `PAID`, the trip moves to `COMPLETED`, and the customer can book again. All of this happens in one transaction.
  - The endpoint is idempotent (`Idempotency-Key`), and cash is confirmed once.
- **A different cash amount** needs a note. It answers `202 UNDER_REVIEW` and raises a `trip.cash_mismatch` outbox event for support. Nothing is posted, and the trip stays delivered and unpaid until resolved or the full amount is confirmed.
- **Driver wallet (API-084/085, FR-DRV-18, DS-24):**
  - The balance is shown as positive when Telalaki owes the driver.
  - The response includes the warning (−1,500 ETB) and blocking (−2,000 ETB) limits from the new settings `wallet.warning_limit_santim` and `wallet.blocking_limit_santim`, and a state of OK, WARNING or BLOCKED.
  - The statement is paginated with a cursor.
- **FR-DRV-05:** a driver whose balance is at or below the blocking limit cannot go online (`WALLET_BLOCKED`).
- Migration 0014: `payments` (as in the reference schema), the ledger tables with grants and trigger, and the wallet settings.
- **Choices recorded for review:**
  - Settlement uses the quote's locked breakdown. A trip with a waiting fee or fare adjustment is refused (`SUPPORT_REQUIRED`), since neither exists yet.
  - The driver confirms cash after delivery, from the trip screen; the driver is already free for the next job.
  - Test clean-up removes test ledger rows as the migration role and corrects cached balances. The application role cannot.
- **Not implemented yet:**
  - Digital payment (Chapa/telebirr: blocked on provider credentials) and the digital settlement.
  - Driver top-ups (API-086, needs a provider).
  - Payouts, the earnings summary (API-083), finance adjustments with maker-checker (API-278) and the admin cash reconciliation screen (AS-22).
  - Cancellation-fee postings and support cases for cash mismatches.
- Verified:
  - Integration tests: the cash flow end to end, the mismatch path, idempotent replay, wallet thresholds and the online block, the database refusing unbalanced or edited ledger rows, and reconciliation.
  - Unit tests: posting rules and thresholds.
  - A live run on the local stack from booking to cash confirmation and the wallet statement, with reconciliation passing on live data.
- Scope and requirements are unchanged.

## 1.2.20 — 2026-12-05 — Milestone 5.4 records (trip progress and proof of delivery)
- **Driver trip events (API-080, FR-DRV-10…14):** arrived at pickup, start loading, picked up, arrived at drop-off, delivered, cannot deliver, and driver cancel. Each event carries the device's `event_id`, stored on the status history row, so an event replayed from the offline queue is applied once (FR-DRV-16); events no longer valid get `409 INVALID_STATE_TRANSITION`. Device time and location are recorded with each event. The driver view lists the `allowed_events` of the current status.
- **Geofences:** arrivals within 300 m of the stop (settings `trip.pickup_geofence_m`, `trip.dropoff_geofence_m`); otherwise `422 GEOFENCE_VIOLATION` with the distance. With a poor GPS fix (worse than 100 m [BASELINE]) the driver may arrive by giving a reason; the arrival is flagged `GEOFENCE_OVERRIDE` in the history (DOC-15 §3).
- **Pickup:** 1–5 loading photos required (`PHOTO_REQUIRED`); a pickup proof is stored with the distance from the stop; the driver may flag that the goods differ from the list (`CARGO_MISMATCH`, for an operations adjustment).
- **Delivery (D-11, DOC-15 §10):** the receiver's 4-digit code, checked against its HMAC; wrong codes count even though the event is refused, and after 5 (`trip.delivery_code_max_attempts`) the delivery needs support. 1–5 delivery photos and the receiver's name are required; a signature is optional. The proof records time, place and distance from the drop-off. The trip's payment becomes `PENDING`.
- **Cannot deliver (DOC-15 §15):** reason code and at least one photo → `DELIVERY_FAILED`; the driver may arrive again when a retry is agreed.
- **Driver cancel before pickup (FR-DRV-12):** reason code → `SEARCHING`; the assignment ends `DRIVER_CANCELLED`, the driver is freed, the search starts again and never offers the trip to that driver. Not possible once loading has started.
- **Customer view (FR-CUS-20):** proof of delivery (time, method, receiver name, signature present, distance) and signed links to the booking, pickup and delivery photos on `GET /v1/trips/{id}`; delivery and pickup photos for 7 days after delivery. `GET /v1/driver/trips/{id}` for the driver (API-079).
- `make backend-test-integration` pauses the stack's scheduler while the tests run: the tests drive the dispatcher with an explicit clock, and the scheduler's ticks on the same database raced them (first CI run of this change failed in a test clean-up).
- Migration 0013: `trip_proofs` as in the reference schema, and the three trip settings with the DOC-13 §11 defaults.
- **Choices recorded for review:**
  - The driver is freed and the assignment ends at delivery, so the driver can take the next job while the payment is settled; the driver confirms cash later.
  - Photos of a failed delivery are kept as `INCIDENT` and not shown to the customer.
  - A driver's cancellation answers `204`: the trip is no longer theirs.
- **Not implemented yet:** customer no-show (needs the C4 fee), return to pickup and its proof (decided by operations), admin POD override (API-255), cash confirmation and completion (needs the ledger), receiver SMS on arrival, ops tickets for failed deliveries (events are in the outbox), the free-waiting clock and waiting fees.
- Verified: integration tests (geofence, replay, photos, code attempts and lock-out, proof shown to the customer, driver cancel and re-offer, failed delivery and flagged retry) and a live run on the local stack from booking to delivery with real scanned photos.
- Scope and requirements are unchanged.

## 1.2.19 — 2026-12-05 — Milestone 5.1–5.3 records (booking and dispatch)
- **Bookings (API-039…041, API-043):** `POST /v1/trips` books one of the customer's own unexpired, unused quotes; route, goods, helpers, floors and price come from the quote (DOC-10 §10.3). Idempotency-Key required (DOC-10 §8: replay on the same body, `409 IDEMPOTENCY_KEY_REUSED` on another). One active trip per customer and no new booking while a delivered trip is unpaid (FR-CUS-14, enforced also by a unique index). References `TL-YYMMDD-NNNNN` in the city's local date. Booking photos are attached through the media rules. `GET /v1/trips` (history with active/completed/cancelled filters, order reference, cursor) and `GET /v1/trips/{id}` with server-computed `allowed_actions`.
- **Trip state machine** (DOC-15 §3): every status change goes through one function that checks the move, stamps the timeline, bumps the version and writes the status history and an outbox event.
- **Delivery code and tracking token** (DOC-18 §6): a 4-digit code from a CSPRNG, stored as an HMAC bound to the trip (OTP pepper with its own domain label) and encrypted for display; the customer sees it once a driver is assigned. Only a hash of the tracking token is stored; a new token is made on assignment for the receiver's SMS.
- **Driver availability and locations (API-072, API-073):** going online needs an ACTIVE driver, an approved active vehicle and no expired licence or document (FR-DRV-05). Location batches (12 per minute per driver) keep the newest usable point; points over 200 m accuracy or from the future are ignored (TC-GPS-002/004). Presence means a position in the last 60 s (TC-GPS-005).
- **Matching engine (FR-SYS-01, DOC-15 §6):** a worker tick every 2 s sends one exclusive 20 s offer at a time to the best-scored candidate (score formula and weights of DOC-15 §6), up to 5 per round, rounds of 3, 6 and 10 km, never the same driver twice for a trip, and `NO_DRIVER_FOUND` after 5 minutes. Candidates must pass F1–F7 with **their own vehicle's** measured cargo space, capacity and cover, within the category limits (TC-FIT-009). Offers to drivers who miss 3 in a row take them offline. Offers of trips that stop searching are withdrawn.
- **Offers (API-074…077):** the current offer, accept (Idempotency-Key; first valid accept wins under the trip lock), decline with an optional reason, and the driver's active trip with exact places and contacts only after accepting (FR-DRV-09).
- Dispatch settings seeded with the DOC-13 §11 defaults: `dispatch.offer_timeout_seconds`, `radii_km`, `max_offers_per_round`, `max_search_seconds`, `score_weights`, `missed_offers_auto_offline`, `allow_category_upgrade`.
- Migration 0012: `trips`, `trip_stops`, `trip_cargo`, `trip_items`, `trip_cargo_photos`, `trip_status_history`, `trip_offers`, `driver_assignments`, `driver_locations`, `idempotency_keys`, the trip reference sequence, and the foreign keys of `drivers.current_trip_id` and `quotes.used_by_trip_id`.
- **Deviations, recorded here for review:**
  - Quote item descriptions are now 2–120 characters, the limit of `trip_items` in the reference schema (was 1–200), so every valid quote can be booked.
  - Partial unique indexes use the `uq_` prefix of the naming convention (`uq_trips_one_active_per_customer`, `uq_trip_offers_one_pending_per_driver`, `uq_driver_assignments_active`).
  - A GiST index on `driver_locations.location` is added for the candidate search.
  - Candidates are searched with PostGIS on `driver_locations`, not Redis GEO; enough at pilot scale, to be revisited after load tests.
  - When the last radius has no candidates the search continues on later ticks until 5 minutes have passed (drivers come online), instead of ending at once.
  - Drivers without a rating or acceptance history score 0.5 on those terms [PLACEHOLDER].
  - Pickup ETA on offers is an estimate (straight line × 1.35 at 20 km/h [PLACEHOLDER]) until Google Routes is integrated.
  - Offers show the customer's address text as the area (no landmark, coordinates or contact); real area names need geocoding.
- **Not implemented yet:** the wallet rule for going online and receiving offers (needs the ledger; nobody has a balance today); the category upgrade (setting stays off); cancellation after assignment and its fees (DOC-16 §7), so the API refuses it; receiver SMS and push notifications (events are in the outbox); WebSocket offer push (apps read `GET /v1/driver/offers/current`); admin manual assignment (API-253); driver acceptance-rate statistics; trip progress events after assignment.
- Verified: unit tests for the state machine, score, own-vehicle capacity, delivery codes and input rules; integration tests for booking, idempotency, eligibility, rounds, timeouts and withdrawal; a live run on the local stack where the scheduled worker sent the offer.
- Scope and requirements are unchanged.

## 1.2.18 — 2026-12-05 — Milestone 4.4 records (admin pricing screens)
- Admin portal `/pricing` (AS-37): versions per city with placeholder/approved status, "Create draft from active", commission history and a new-commission form (`pricing.approve`). `/pricing/{id}`: grid editor of the prices per vehicle category and of the service-type adjustments, with cells that differ from the active set highlighted; approved-fee catalogue editor; publish form for the checker (with "prices approved by the Owner" and its reason); price simulator comparing the active set and the draft. The red "Placeholder prices — not for production" banner (DOC-16 §17.3) shows on every pricing screen while the active set is a placeholder.
- BFF: pricing writes added to the allowlist; `If-Match` is forwarded only in the backend's ETag format and the new `ETag` is returned; query parameters are allowed per route (only `city_id`, a UUID, on commission rules); body limit 64 KB. `GET /v1/admin/pricing/reference` gives the codes the screens need with `pricing.view` alone.
- The web CI job now runs the unit tests (`npm test --if-present`).
- Verified locally end to end (30 checks): customer quote, draft created and edited through the portal with If-Match (428 and 412 cases), maker refused, simulator equal to the customer quote, second admin invited and publishing, new quotes on the new version, commission version. Night window times are kept from the copied set; editing them in the grid is not offered yet.
- Scope and requirements are unchanged.

## 1.2.17 — 2026-12-05 — Milestone 4.4 records (admin pricing, backend)
- Admin pricing API under `/v1/admin/pricing`: rule set list and detail (API-260), draft copied from the active set (API-261), whole-draft edit of rules and service-type adjustments (API-262) and of the approved-fee catalogue (API-269), publish (API-263), simulator (API-264), commission rules (API-265). Every change is audited with its reason.
- Maker-checker (DOC-12 §5): every admin who creates or edits a draft is recorded in `editors` (migration 0011, additive); publishing needs `pricing.approve` from someone outside that list (`403 MAKER_CHECKER_REQUIRED`). Drafts carry an ETag; edits need `If-Match` (428 without it, `412 VERSION_CONFLICT` when stale). A draft must price every active category of its city before it can be published.
- Placeholder control (DOC-16 §17): drafts start as placeholder; the checker clears the flag only while publishing, with a reason citing the Owner's approval (`approved_by`, `approval_reason`, audit action `pricing.prices_approved`). In production a placeholder set is refused (`409 PRICING_NOT_APPROVED`), with no switch. Publishing activates the draft now and retires the previous set; earlier quotes keep their own set (§16.2, tested).
- The simulator runs the customer quote code path without storing anything; for identical input its active-set result equals the customer quote line for line (§16.4, tested).
- Commission rules: a new version (city default or per category) applies from now and closes the one it replaces; needs `pricing.approve`.
- Not implemented: scheduling a future activation (needs the job runner, FR-SYS-07; publishing is immediate), cancellation fee rules (API-266, with trips), promotions (FR-ADM-PRC-04). The admin web screens follow.
- Scope and requirements are unchanged.

## 1.2.16 — 2026-12-05 — Milestone 4.3 records (quote API)
- `POST /v1/quotes` (API-037) for active customers with a profile, 20 requests per minute per user (fails closed without Redis). Checks run in this order: pickup and drop-off in an active service area of the same city, service type offered in the city, items (bookable cargo, measured or a size preset), then the active rule set. Every active vehicle category is evaluated with the fit engine (F1–F7, fill factor from `fit.volume_fill_factor`), each suitable one is priced with the fare engine (night window in the city's local time, applicable fee items, the city's commission rule with category override), and the cheapest suitable option is marked `recommended`. Each priced option is stored in `quotes` (migration 0010) with its full breakdown, commission, driver earning, rule set version and placeholder flag, and expires after 10 minutes (FR-CUS-10).
- Placeholder guard (ADR-017, TC-PRC-006): in production, no ACTIVE rule set or a placeholder one gives `503 PRICING_NOT_APPROVED`, checked before anything is priced and with no switch. Tested against the database; the seeded set is a placeholder, so production cannot quote until an approved set is published.
- Route: **Google Routes is not integrated** (needs the owner's Google Cloud project and key). Every quote uses the DOC-16 §2 fallback, straight-line × 1.35, and says `distance_source = ESTIMATED`. The ETA duration uses an average of 20 km/h **[PLACEHOLDER]**; time is not priced by default.
- Not yet implemented and refused rather than ignored: promo codes (`422 PROMO_INVALID`, "not available yet"). `pickup_eta_s` is `null` until dispatch knows where the drivers are.
- Deviations to confirm: `quotes` also stores the pickup and drop-off address text and landmark (a booking is created from `quote_id` alone, DOC-10 §10.3), `distance_source` and the fill factor used. Two reasons beyond F1–F7: `HELPERS_EXCEED_MAX` (more helpers than the category allows) and `NOT_PRICED` (no price rule or commission rule for the category). Breakdown labels are English; the apps translate by `code`. `GET /v1/catalog/cargo-categories` now returns each category's `id`, which the quote request needs.
- Scope and requirements are unchanged.

## 1.2.15 — 2026-12-05 — Milestone 4.2 records (fare engine and pricing tables)
- `pricing.engine` implements the DOC-16 §3 fare formula in integer santim with half-up rounding per line, the minimum-fare line, the rounding line, commission (labour fees excluded, D-09) and the driver's earning; promotion (§6), night window and waiting fee (§5) helpers. Tests reproduce §14 examples A and B line by line, and a property test checks that the breakdown sums to the total and that T + P = E + platform revenue (§16 criterion 1).
- Migration 0009: `price_rule_sets`, `price_rules`, `price_service_adjustments`, `price_fee_items`, `commission_rules` as in the reference schema, plus a partial unique index allowing one ACTIVE rule set per city. Seed: rule set v1 for Addis Ababa with the §15 values and CR-001 §4 free waiting minutes **[PLACEHOLDER — NOT FOR PRODUCTION]**, commission 15 % and service fee 0 (approved, D-09), setting `fit.volume_fill_factor` = 0.6 **[PLACEHOLDER]**.
- Deviations to confirm: `created_by` of rule sets and commission rules is nullable, and NULL means "seeded by the migration", because no admin exists when the migration runs. In production the seed rule set is created as DRAFT, so the placeholder guard (ADR-017) is never bypassed by a migration; elsewhere it is ACTIVE so development can quote. The fill factor stays a system setting as DOC-15 names it, and each quote will store the value it used.
- Scope and requirements are unchanged.

## 1.2.14 — 2026-12-05 — Milestone 4.1 records (fit engine)
- `fleet.fit.evaluate_fit` implements rules F1–F7 as one pure function (ADR-016) with stable reason codes, reporting every failing rule in rule order. Unit tests cover TC-FIT-001…007, 009 and 010 and the DOC-16 §14.2 fit results; TC-FIT-008 runs as a property test over 10,000 random item sets.
- Doc correction to confirm: the TC-FIT-004 example (item 40×50×45 cm in a 50×40×40 cm box) cannot fit with any rotation, because the item's volume is larger than the box's. The test uses 30×30×45 cm, which fits only when laid on its side.
- Interpretation to confirm: for a registered open-bed vehicle, the cargo height the driver enters is the safe load height (DS-08 measuring guide), so offer-time checks use it directly.
- Example B also fails F5 for SUV_WAGON and CARGO_THREE_WHEELER (besides F4, which DOC-16 §14.2 names); the engine reports both.
- Scope and requirements are unchanged.

## 1.2.13 — 2026-12-05 — Milestone 3.6 records (admin review and catalog screens)
- Admin portal: AS-08 drivers list (applications queue oldest first with the 48-hour review deadline, changes requested, active, suspended, all; search), AS-09 application review (checklist, document images with zoom/rotate, identity side by side with the selfie, per-document approve with confirmed expiry and licence number/class, reject with reason code and note, request changes, reject application, approve driver only when the backend reports every mandatory item approved), AS-10 driver detail (profile, documents, vehicles, status history, suspend temporary/indefinite, reactivate, deactivate with a reason of at least 10 characters), AS-11 vehicles list (status, category, plate, documents expiring within N days), AS-12 vehicle detail and review (corrections to the declared cargo space, reject, suspend), AS-30 vehicle and cargo categories, AS-35 service types (including per-city activation and stuck-trip thresholds) and AS-36 fit matrix. New sidebar section "Catalog" (`config.catalog`).
- BFF: `POST|PATCH|PUT /bff/admin/{path}` forwards only an allowlist of Admin API writes, with the CSRF check and the session from the HttpOnly cookie; reads are done server-side. Signed review images need `ADMIN_MEDIA_ORIGIN` in the CSP.
- Verified end to end against the local stack (invite, MFA, a real driver application, full review, approval, suspension, catalog save, sign-out).
- Not yet: creating new catalog definitions in the portal (Admin API only until pricing, M4); duplicate-check panel; KPIs, trips, ratings and wallet on AS-10 (later milestones); the city list comes from the active cities, so inactive cities cannot be switched on from the portal yet.
- Scope and requirements are unchanged.

## 1.2.12 — 2026-12-05 — Milestone 3.5 records (driver app onboarding)
- Driver app: DS-05 onboarding checklist, DS-06 live selfie (front camera, no gallery), DS-07 identity documents and licence (blur warning with retake), DS-08 vehicle details with measured cargo space checked against the category limits, DS-09 class-specific vehicle documents and photos, DS-11 review and submit, DS-12 application status (pending, changes requested with reasons, rejected, approved with the training checklist).
- Uploads go straight to object storage through signed URLs (shared `FileUploader` in `telalaki_core`).
- Deviations, to confirm: the plate region is typed (2–4 letters, default `AA`) because the official region code list is not in the docs yet; DS-10 payout method waits for payouts; the commission-terms consent on DS-11 waits for the commission terms text (M4), so DS-11 asks only for the accuracy and goods-only declarations; the blur threshold is an initial value to tune with real photos in the pilot.
- New English strings fall back to English in Amharic until the translators add them (`build/untranslated_messages.json`), as the translation rules require.
- CI builds a debug APK of both apps (no Android SDK on the development machine).
- Scope and requirements are unchanged.

## 1.2.11 — 2026-12-05 — Milestone 3.4 records (API inventory)
- API inventory: API-023 (staff file links), API-230…238, API-240…244, API-292, API-293, API-298 and API-299 describe the built behaviour.
- Rejections of documents, vehicles and applications use the DOC-15 §4 reason codes; drivers' and vehicles' `status_reason` is stored as `CODE` or `CODE: note`.
- Not built yet: national ID numbers read by the officer (they need field-level encryption, DOC-18 §6, which waits for the key provider decision), the duplicate-check panel for ID numbers, re-approval of changes to an approved vehicle (FR-DRV-23), the fit-matrix fill factor (pricing, M4), notifications for review decisions (notifications module) and the API-239 performance KPIs (trips).
- Scope and requirements are unchanged.

## 1.2.10 — 2026-12-05 — Milestone 3.3 records (DOC-09, API inventory)
- DOC-09 §10 records migration `0008` (driver documents, status history, vehicles, vehicle documents and photos) with two lookup indexes, and the rule that identity document numbers are read from the images instead of being stored in plain text.
- API inventory: API-062…071 describe the built behaviour. One vehicle per driver at MVP. Changing an approved vehicle (FR-DRV-23) comes with vehicle review (M3.4).
- The commission and payment terms consent on DS-11 waits for the commission terms text and its version (pricing, M4); submitting relies on the Terms and Privacy consent given at registration.
- Scope and requirements are unchanged.

## 1.2.9 — 2026-12-05 — Milestone 3.2 records (DOC-10, DOC-20, API inventory)
- DOC-10 §10.7 describes the upload flow as built: the response fields of API-021, and completion that checks, scans and re-encodes within the request instead of queuing the scan, so the app learns the result at once. Nothing is marked clean without a definite ClamAV answer.
- DOC-20 §1 and §7: ClamAV joins the local stack; new variables `STORAGE_PROVIDER`, `S3_PUBLIC_ENDPOINT`, `S3_REGION`, `S3_SERVER_SIDE_ENCRYPTION`, `MALWARE_SCANNER`, `CLAMAV_HOST`, `CLAMAV_PORT`. Staging and production refuse to start without storage and the scanner.
- API inventory: API-021…023 descriptions. In M3.2 the download URL is for the file's owner; admin access comes with the review endpoints (M3.4).
- Open item: the sanitised or rasterised PDF view (DOC-18 §7) is built with the admin review screens (M3.6). Until then PDFs are scanned and served only as downloads.
- Scope and requirements are unchanged.

## 1.2.8 — 2026-12-05 — Milestone 3.1 records (DOC-09, API inventory)
- DOC-09 §10 records migration `0007`: the catalog tables, vehicle categories and the fit matrix with their placeholder seed. Two seed items depend on the environment: the legally gated categories (Q-17/Q-18) and an approximate development-only service area. Production gets neither.
- API inventory: API-015 and API-029 take `city_id`; API-017 describes its response. API-015 also returns the allowed cargo categories (fit rule F1).
- Draft Amharic names for cargo categories and service types await translator review (ACT-04).
- Scope and requirements are unchanged.

## 1.2.7 — 2026-12-05 — Milestone 2.5 records (CHANGELOG only)
- Admin web sign-in (AS-01…03) follows DOC-07 §5.3 and DOC-18 §5 as written: BFF route handlers, session in an `HttpOnly`/`Secure`/`SameSite=Strict` cookie, custom header plus Origin check, nonce-based CSP.
- Implementation note: the admin portal turns off Next.js Cache Components and partial prefetching, because a nonce-based CSP cannot apply to a prerendered page shell. Admin pages are rendered per request behind a session check in any case.
- Deployment note for DOC-20: the API must trust `X-Forwarded-For` only from the admin-web pods, so per-IP sign-in limits see the browser's address.
- Scope and requirements are unchanged.

## 1.2.6 — 2026-12-05 — Milestone 2.4 records (DOC-09, DOC-13, API inventory)
- API-014 (app configuration) also returns the active cities, which the driver registration screen (DS-06) lists, and the current Terms of Service and Privacy Notice versions, which the profile screens send back as consent.
- New system settings `legal.terms_version` and `legal.privacy_version` (DOC-13 §11). Profile creation accepts only the current versions (`LEGAL_VERSION_OUTDATED` otherwise). Until counsel approves the texts the versions are `draft-…`, which production refuses (`LEGAL_DOCUMENTS_NOT_PUBLISHED`), like placeholder prices (ADR-017).
- DOC-09 §10 records migrations `0005` (role and permission seed, M2.3) and `0006` (`system_settings`).
- The driver selfie (DS-06) moves to driver onboarding with the document uploads, which need the files API.
- Scope and requirements are unchanged.

## 1.2.5 — 2026-12-05 — Milestone 2.3 records (API inventory)
- API-202 is two calls: the invited admin first sets a password and receives a TOTP secret, then confirms a code and receives 10 one-time recovery codes.
- New API-208 (`/auth/mfa/step-up`): the TOTP re-check that DOC-18 §3 requires before highly sensitive actions. In M2.3 it guards inviting, changing and MFA-resetting admins.
- New API-289 (`/admin-users/{id}/mfa-reset`): the Super Admin MFA reset that FR-AUTH-07 requires, previously only implied by API-290.
- Scope and requirements are unchanged.

## 1.2.4 — 2026-12-05 — Milestone 2.2 records (DOC-09, API inventory)
- DOC-09 §3 and §10 record migration `0004`: the new `user_consents` table (accepted Terms and Privacy version per user and app, required by DOC-11 CS-05 but missing from the reference schema) and the `ACCOUNT_DELETION` code purpose.
- API inventory: API-012 is two calls, because the deletion request is confirmed with an SMS code (TC-CUS-041). Scope and requirements are unchanged.

## 1.2.3 — 2026-12-05 — Milestone 2.1 schema record (DOC-09 only)
- DOC-09 §3 and §10 record migration `0003` (identity, admin/RBAC, audit and outbox tables, plus the reference seed for languages, Ethiopia and Addis Ababa) and two additions to the reference schema: `admin_auth_tokens` (single-use invite and password-reset links) and `admin_recovery_codes` (hashed TOTP recovery codes). §10 also records how the audit hash chain is computed. Scope and requirements are unchanged.

## 1.2.2 — 2026-12-05 — Database role hardening (DOC-09 only)
- DOC-09 §9 records how the role rules are implemented and tested: role bootstrap script, migrations only as `telalaki_migrator` (never superuser), app role read-only on `alembic_version`, append-only grants for `audit_logs` and the ledger tables from one policy, and a test that checks every table. The privileges themselves are unchanged.

## 1.2.1 — 2026-12-05 — Milestone 1 tooling (DOC-20 only)
- Web runtime moves from Node 22 to **Node 24 LTS**, approved by the Project Owner: Node 22 support ends in April 2027, before the planned launch.
- Local development uses **SeaweedFS** (Apache-2.0) as the S3-compatible store, because MinIO no longer publishes freely pullable images. The backend uses only the S3 API. Production object storage (DOC-07 §2.4, DOC-17) is unchanged pending a decision.

## 1.2.0 — 2026-12-05 — Multi-vehicle goods marketplace (CR-001)
Implements change request [CR-001](change-requests/CR-001-multi-vehicle-goods-marketplace.md), approved by the Project Owner on 2026-12-05.

### Scope
- Telalaki is repositioned as an on-demand, **multi-vehicle goods delivery and transportation marketplace** for individuals and businesses, for goods from a single document to furniture. It is explicitly not passenger ride-hailing (D-13).
- Eight configurable **service types** and a **multi-item goods model** with size presets; weight stored in grams (D-14).
- **Goods-to-vehicle fit rules F1–F7**, checked at quote time and at offer time against the driver's own vehicle (D-15, ADR-016).
- Vehicle classes from motorcycle to medium truck. Pilot categories: motorcycle, sedan, SUV/wagon, cargo three-wheeler and pickup; trucks built but inactive; large trucks reserved (D-17).
- Loading helpers move into the MVP for furniture, appliance and household-item jobs (D-17).
- Merchant phasing: order reference at MVP, merchant accounts R1.2, merchant API R2 (D-18, ADR-018).

### Pricing
- Extended fare formula: weight and size surcharges, service-type adjustment, handling fees, floor-carry fee and an approved-fee catalogue (DOC-16).
- New label **[PLACEHOLDER — NOT FOR PRODUCTION]**. All fare, fee and waiting values are placeholders; the system blocks placeholder prices in production (D-16, ADR-017). Commission 15 % and service fee 0 remain approved.

### Corrections found in the Phase 0 development audit
- Delivery code stored encrypted (for display to the customer) as well as hashed (for verification).
- Public tracking link lifetime aligned: valid until 1 h after the trip ends.
- Rating windows clarified: displayed average over the last 100 rated trips; performance thresholds over the last 50.
- Payment-method switching aligned with DOC-16 §8.

### Register
- New assumptions A-19…A-21, decisions D-13…D-18, questions Q-17…Q-20, actions ACT-07…ACT-08. The fare part of Q-03 is reopened as Q-19.

### Documents updated
All documents are version 1.2.0. Content changes in: README files, REG-01, GLOSSARY, INDEX, DOC-01…DOC-25, DOC-27, DOC-28, `schema.sql` (72 tables, was 65), the API inventory (API-029, API-269, API-298, API-299 added), the test plans (TC-CUS-046…052, TC-DRV-046…049, TC-ADM-047…051, TC-MCH-006, TC-FIT-001…010, TC-PRC-005…007, TC-DB-008, TC-E2E-005/006), the ER diagram, the new ADR-016…018 and the regenerated RTM (120 FRs, no gaps). Version-only change: DOC-26.

## 1.1.0 — 2026-12-05 — Approved development baseline
Approved by the Project Sponsor, who delegated the remaining decisions to the documentation team, to be made according to recognised standards.

### Decisions
- D-01…D-12 **approved** (REG-01 §3); ADR-001…ADR-015 status **Accepted** (DOC-08).

### Questions resolved
- Q-03 fares, commission and fees: baseline values approved (DOC-16 §15).
- Q-05 no cargo insurance at MVP; maximum declared value 200,000 ETB; liability per Terms of Service.
- Q-07 manual driver identity verification at MVP; Fayda integration evaluated in R2.
- Q-08 in-country hosting chosen through an RFP with defined criteria.
- Q-09 support from 06:00 to 22:00 daily, with 24/7 SOS escalation and engineering on-call.
- Q-10 final prohibited-goods list.
- Q-11 baseline data-retention periods adopted.
- Q-12 police clearance optional and configurable.
- Q-13 brand and colour palette approved.
- Q-14 Ethiopian-calendar display moved to R2.
- Q-15 masked calling moved to R2.
- Q-16 SMS sender ID "TELALAKI".

### Remaining external confirmations (pilot launch gate, not development blockers)
- Q-01 and Q-02 licensing.
- Q-04 tax.
- Q-06 merchant contracts.
- Each has a configurable working position in the system (REG-01 §4.2).

### Editorial
- The label [PLACEHOLDER] is replaced by [BASELINE]: these are approved launch values, editable as data.
- All document statuses are set to Approved; versions bumped to 1.1.0.
- Action items ACT-01…ACT-06 added (REG-01 §5).

## 1.0.0 — 2026-12-05 — Initial package
- Complete package DOC-01…DOC-28 with the README, index, glossary, diagrams, schema, API inventory, test plans and traceability matrix. The project was renamed from DRY-Cargo to Telalaki.
