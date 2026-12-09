# Implementation record — Milestones 8.4–9.1

Links requirements (DOC-05) to the code and to the **automated tests that verify them**, for
the work in CHANGELOG 1.2.36–1.2.40. The generated RTM (RTM-01) is unchanged: it maps each
requirement to planned test cases (TC-*), and this record shows where those are automated
today. Dates: 2026-12-06.

| Requirement | Implemented in | Automated verification | Not yet verified |
|---|---|---|---|
| FR-DRV-06: online/offline; location shared in the background through a foreground service with a persistent notification | `apps/driver_app/lib/work/location.dart`, `work_screen.dart`; Android `FOREGROUND_SERVICE_LOCATION`; iOS `UIBackgroundModes: location` | `work_test.dart`: "location: consent first, then shared on and off a job" (consent, batching, kept while offline, **shared during a job**, stopped on close); "30 minutes without moving: asked, then offline" | Real devices (service, notification, screen off, OEM battery limits); Android 13+ notification prompt (needs FCM onboarding) |
| FR-SYS-03: location ingestion (HTTPS batch) | Backend `tracking` module (earlier milestone); app batches ≤ 100 (API-071) | Backend integration `test_live_tracking.py`; app tests above | WebSocket path from the driver app (HTTPS batch is used) |
| FR-DRV-16: offline actions stored with device time and location, synced in order | `apps/driver_app/lib/work/outbox.dart`, `job_screen.dart` | `work_test.dart`: "steps taken without network are kept, in order, and sent once" (network loss, lost reply → applied once); "saved steps survive the app being closed" (same ids and times after restart); "a saved step the server refuses is shown with support"; `outbox_store_test.dart` (file store across instances; corruption kept aside) | Killing the app on a real device mid-upload |
| FR-DRV-17: earnings by period with per-trip breakdown | `apps/driver_app/lib/money/` (DS-23) | `money_test.dart` "earnings by period…"; `live_job_test.dart` against the real ledger | — |
| FR-DRV-18: wallet, statement, payouts | DS-24, DS-25 | `money_test.dart` "wallet…", "payouts…" (one request with an Idempotency-Key, once a day); live test (wallet after a cash trip, payouts refused without a method) | Top-up (needs Chapa) |
| FR-DRV-19: payout methods confirmed by OTP, 24 h cooling | DS-25 add-method flow | `money_test.dart` (wrong code shown without signing out; cooling shown); core `auth_service_test.dart` regression for the sign-out bug | Real SMS (needs AfroMessage) |
| FR-DRV-20: job history, ratings without customer identity | Jobs and performance screens (DS-27) | `money_test.dart` "performance and job history"; live test | — |
| FR-CUS-29 / PW-01: receiver tracking page | `apps/public_web/src/app/t/[token]` (earlier); `/track` form | vitest `track.test.ts`, `track-route.test.ts`, `site.test.ts`; `infra/smoke/smoke.py` (no-store, no-referrer) | — |
| DOC-07 §3 public landing page | `apps/public_web/src/app/page.tsx` | vitest `site.test.ts`; production build; smoke test checks the content and headers | Native Amharic review |
| DOC-20 §9, §14 / DOC-26 §4: operations | `core/metrics.py`, `entrypoints/gauges.py`, `scripts/entrypoint.sh`, `infra/smoke`, `infra/backup` | `tests/unit/test_metrics.py`, `tests/integration/test_metrics_gauges.py`; smoke and restore scripts run locally | pgBackRest, the Kubernetes stack, alert delivery (need hosting) |

Defects found and fixed in this period, each with a regression test:
1. A wrong confirmation code (401 OTP_INVALID/OTP_EXPIRED) on a signed-in call signed the user out (`auth_service_test.dart`).
2. Driver positions were not sent while a job was open (`work_test.dart`, location test).
3. Behind an ingress, all clients would share one rate limit (entrypoint guard, verified with the image).
4. The metrics route label lost the `/v1` prefix (`test_metrics.py`, nested router).
5. Public-site redirects would point at the container's host name (`track-route.test.ts`).
6. Container images had fixable HIGH vulnerabilities (CI Trivy gate).
