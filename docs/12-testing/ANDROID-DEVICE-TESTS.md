# Android device test package (Samsung A54 and other supported phones)

Purpose: verify on real hardware what automated tests cannot. That covers the driver app's
location foreground service, screen-off and battery behaviour, offline job steps across app
kills, photo uploads, and permissions and consent. It also covers the customer app's booking
flow. Automated coverage of the same logic: `apps/driver_app/test/work_test.dart`,
`outbox_store_test.dart`, `money_test.dart`, and `apps/customer_app/test/booking_test.dart`.

Record every run in §6. A failed case is a defect: open an issue with the evidence listed in
the case, and it gets a regression test when fixed.

## 1. What you need

- A Windows/macOS/Linux machine with Docker Desktop, Flutter 3.50.2 (`flutter doctor` clean for Android) and the Android SDK platform-tools (`adb`).
- Phones: Samsung Galaxy A54 (Android 14/15, One UI). If possible, also one Tecno or Infinix (aggressive battery management) and one Android 10–12 phone.
- On each phone: Developer options → USB debugging on; the phone and the computer on the **same Wi-Fi**; a SIM is not needed (codes arrive in the local mail catcher).
- Two phones are easiest (customer and driver). One phone with both apps also works.

## 2. Local stack reachable from the phone

**Recommended: over USB (no Wi-Fi, no ports opened to the network).** With the phone connected and `make up` running:

    adb reverse tcp:8000 tcp:8000
    adb reverse tcp:8001 tcp:8001
    adb reverse tcp:8333 tcp:8333

Build with `API_BASE_URL=http://127.0.0.1:8000` and `WS_URL=ws://127.0.0.1:8001` (§3). The default `S3_PUBLIC_ENDPOINT` (`localhost:8333`) then works for photo uploads. Over USB, "network off" for DT-08 to DT-11 means removing the forwarding (`adb reverse --remove-all`) as well as turning Wi-Fi and data off. Re-add it to bring the network back. Repeat the `adb reverse` commands after reconnecting the cable.

**Alternative: over Wi-Fi** (the phone moves around freely):

1. Find the computer's Wi-Fi address (e.g. `ipconfig` → `192.168.1.20`).
2. In `infra/docker/.env` add (see `.env.example`):

       DEVICE_TEST_BIND=192.168.1.20
       S3_PUBLIC_ENDPOINT=http://192.168.1.20:8333

   This opens the API (8000), realtime (8001) and photo storage (8333) ports to the local network for this test only. Remove the lines afterwards. Allow those ports through the computer's firewall for the private network only.
3. `make up` (or `docker compose -f infra/docker/compose.yaml --env-file infra/docker/.env up -d`). Check from the phone's browser: `http://192.168.1.20:8000/healthz` → `{"status":"ok"}`.
4. Login codes: open `http://localhost:8025` (Mailpit) on the computer. Every SMS the stack would send appears there.
5. An admin to approve the driver (once per database):

       docker compose -f infra/docker/compose.yaml --env-file infra/docker/.env exec api \
         python -m telalaki.entrypoints.admin_bootstrap --email you@example.com --name "Your Name"

   Open the printed invite link with the admin portal (`cd apps/admin_web && npm run dev`, http://localhost:3000). Set a password and an authenticator app.

## 3. Builds

Use **profile** builds: release-like performance and battery behaviour, but debug-signed and allowed to use plain HTTP on the local network. Release builds need the upload key (`docs/13-devops-deployment/RELEASE.md`) and HTTPS.

    cd apps/driver_app
    flutter build apk --profile --dart-define=FLAVOR=dev \
      --dart-define=API_BASE_URL=http://127.0.0.1:8000 \
      --dart-define=WS_URL=ws://127.0.0.1:8001   # USB; over Wi-Fi use the LAN address
    adb install -r build/app/outputs/flutter-apk/app-profile.apk
    # same for apps/customer_app

First build on a new machine: the Android SDK also needs **NDK 28.2.13676358** and **SDK Platform 35** (Gradle's automatic install may fail). From PowerShell:

    sdkmanager --install "ndk;28.2.13676358" "platforms;android-35"

Record the commit (`git rev-parse --short HEAD`) and the phone model and Android version in §6.

Useful commands during the tests:

| Purpose | Command |
|---|---|
| App logs | `adb logcat --pid=$(adb shell pidof -s et.telalaki.driver)` |
| Running foreground services | `adb shell dumpsys activity services et.telalaki.driver \| grep -i "isForeground\|foregroundServiceType"` |
| Kill the app as the system would | `adb shell am kill et.telalaki.driver` (in background) or `adb shell am force-stop et.telalaki.driver` |
| Network off/on | `adb shell svc wifi disable` / `enable` (and `svc data disable`) |
| Simulate Doze | `adb shell dumpsys deviceidle force-idle` … `adb shell dumpsys deviceidle unforce` |
| Battery optimisation state | `adb shell dumpsys deviceidle whitelist \| grep telalaki` |
| Positions received (computer) | `psql`: `select count(*), max(recorded_at) from trip_location_points where trip_id='<id>';` and `select recorded_at from driver_locations where driver_id='<driver user id>';` |
| Duplicate check | `select status, count(*) from trip_status_history where trip_id='<id>' group by 1 order by 1;` (each status at most once) |

(`psql`: `docker compose -f infra/docker/compose.yaml --env-file infra/docker/.env exec postgres psql -U postgres -d telalaki`)

## 4. Accounts

1. **Driver phone:** open Telalaki Driver, sign in with a test phone number (e.g. `+251 91 000 0001`), and take the code from Mailpit. Complete the profile, documents and vehicle (a **Pickup** accepts most test goods).
2. **Admin portal:** Drivers → the new driver → review and approve the documents, vehicle and driver.
3. **Customer phone:** open Telalaki, sign in with another number and complete the profile.

## 5. Test cases

Expected results that fail are defects. "Evidence" is what to attach.

| ID | Case | Steps | Expected | Evidence |
|---|---|---|---|---|
| DT-01 | Builds install and start | Install both profile APKs; open each | Splash, then language and sign-in screens; no crash | Screenshot |
| DT-02 | Location consent | Driver: Go to work → switch online the first time | Dialog "Sharing your location" explains background sharing and battery settings. **Not now** → stays offline. **Agree** → system location prompt ("While using the app"); never "Allow all the time" | Screenshots of both dialogs |
| DT-03 | Notification permission (Android 13+) | During DT-02 after agreeing | System prompt "Allow notifications". Allow → ongoing notification "Telalaki: you are online". Deny → app shows the notifications-off notice and still goes online | Screenshot of the notification and the notice |
| DT-04 | Foreground service | While online: `dumpsys activity services` | A foreground service of type `location` for `et.telalaki.driver` | Command output |
| DT-05 | Screen locked, online | Online, lock the screen for 10 min, phone still | `driver_locations.recorded_at` keeps advancing (every ≤ 10 s while moving; at least on each beat while still) | Query output at 0, 5, 10 min |
| DT-06 | Doze | Online, screen off, `deviceidle force-idle` for 5 min, then `unforce` | Positions continue, possibly batched. After unforce, the queued positions arrive | Query output; logcat |
| DT-07 | Active delivery tracking | Customer books (small furniture, Pickup) → driver accepts → drive or walk ≥ 300 m with the screen locked | `trip_location_points` grows for the trip; the customer app's map and public tracking link move | Query output; screen recording of the customer map |
| DT-08 | Offline steps | On a job at pickup: Wi-Fi and data **off** → Arrived → Start loading → Picked up (take 2 photos) | Each step shows "Saved – waiting for network"; the status advances; cancel and no-show buttons are hidden | Screenshots |
| DT-09 | Kill during sync | Continue DT-08: turn the network **on**, and within 2 s `am force-stop` the driver app. Reopen it | The job reopens. Queued steps are sent once, in order; the photos are uploaded and attached | `trip_status_history` and `trip_cargo_photos` queries |
| DT-10 | Kill while offline, restart offline | Offline: Arrived at drop-off → force-stop → reopen offline → wait 1 min → network on | The step is still shown as saved after the restart; sent when the network returns | Query; screenshots |
| DT-11 | Refused saved step | Offline at pickup: Arrived. In the admin portal cancel the trip. Network on | A red card "Not accepted…" with "Call support" and "Resolved with support". Nothing is applied | Screenshot; query |
| DT-12 | Delivery code | Deliver with a wrong code, then the right one (from the customer app) | A wrong code shows the attempts left; the right one completes; cash confirmation and rating follow | Screenshots |
| DT-13 | Battery optimisation (Samsung) | Settings → Apps → Telalaki Driver → Battery: test **Optimized** (default) and **Restricted** for DT-05 | Optimized: works. Restricted: record what happens (One UI may stop the service). The consent dialog text tells drivers to allow background use | Results for both settings |
| DT-14 | Samsung "Sleeping apps" | Device care → Battery → Background usage limits: put Telalaki Driver in Sleeping apps, repeat DT-05 | Record the behaviour; expected degraded, documented as a device limitation | Result |
| DT-15 | Auto-offline | Online, phone still, no touches for 32 min (screen may be on) | At 30 min "Still working?" prompt; without an answer, offline at ~32 min with the explanation | Screenshots |
| DT-16 | Going offline stops tracking | Switch offline; wait 2 min | The notification disappears; `driver_locations.recorded_at` stops advancing | Query |
| DT-17 | Permission revoked | While online: Settings → Location → deny for Telalaki Driver; return | The app shows the location problem; no crash. Re-allowing recovers | Screenshot |
| DT-18 | Earnings and wallet | After a cash trip: open Earnings, Wallet, Payouts | Totals match the trip; the wallet shows the commission owed; payout needs a method | Screenshots |
| DT-19 | Customer app flow | Customer: book, see the price, track, cancel another booking | Works in English and Amharic; text not cut off at the largest font size (Settings → Font size max) | Screenshots in both languages |
| DT-20 | Accessibility | TalkBack on: sign in, go online (driver); book (customer) | Every button has a spoken label; order is logical | Notes |

## 6. Results record

| Date | Commit | Phone / Android / One UI | Case | Result (pass/fail/limitation) | Evidence / issue |
|---|---|---|---|---|---|
| 2026-12-09 | 2053c32 | Samsung Galaxy A54 (SM-A546E) / Android 16 / One UI 8.5 | Build | pass | Both profile APKs build (driver 80.4 MB, customer 72.6 MB) once the NDK and Platform 35 are installed |
| 2026-12-09 | 2053c32 | same | DT-01 (part) | pass | Both install; the driver app starts and stays running (no crash in logcat); the phone reaches the API over `adb reverse`. Screens not yet checked (needs the tester) |
| 2026-12-09 | 2053c32 | same | Manifest permissions | pass | `ACCESS_BACKGROUND_LOCATION` not declared; foreground-service-location granted at install; location and notifications not granted before consent |
| 2026-12-09 | 2053c32 | same | DT-01 | **fail → fixed** | The driver app opened on "Update required": `pubspec.yaml` said 0.1.0 and the backend's default minimum is 1.0.0, so every development build was locked out (fake-backend tests could not see it). Apps raised to 1.0.0+1; regression test `test/version_floor_test.dart` in both apps |
| 2026-12-09 | fix commit | same | DT-01, sign-in | pass | Language screen (Amharic script renders); phone number; SMS code via Mailpit; reaches Personal details |
| | | | DT-20 note | to check | The personal-details text fields expose no label to uiautomator; confirm with TalkBack that each field is announced by its label |
| 2026-12-09 | ce2aa20 | A54 | Onboarding | not tested | Selfie and document photos need the camera; the driver was approved through the API and the local database (as the integration tests do) |
| 2026-12-09 | ce2aa20 | A54 | DT-02 | partly | Consent dialog text correct; "Agree" → system location prompt (precise) → notification prompt → online. "Not now" not confirmed (prompts were answered on the phone) |
| 2026-12-09 | ce2aa20 | A54 | DT-03 | pass | Notification permission asked after consent and granted |
| 2026-12-09 | ce2aa20 | A54 | DT-04 | pass | Foreground service type `location` (0x8), ongoing non-dismissible notification |
| 2026-12-09 | ce2aa20 | A54 | DT-16 | **fail → fixed (290dcb2)** | Going offline left the location service and its notification running: `start()` orphaned the platform stream (async stop race), so `stop()` could not end it. The stream also never delivered positions (only the per-beat fallback did). After the fix: offline → no notification, no GPS requests. Regression test `device_tracker_test.dart` |
| 2026-12-09 | 290dcb2 | A54 | DT-05 | **fail → fixed (99c1e61)** | Going online and locking the screen at once: Android refused the location service ("Foreground service started from background can not have location access", SecurityException), One UI froze the app, positions stopped while the driver stayed online. Also the 15 s wait for a first fix failed indoors with the screen off. Now the service starts right after the permission check, a refused stream restarts when the app is in front again, and going online no longer waits for a fix. Regression tests in `work_test.dart` |
| 2026-12-09 | 99c1e61 | A54 | DT-05 | pass | Online then locked within 0.5 s: 8 minutes, newest position never older than 15 s, service kept, no freeze |
| 2026-12-09 | 99c1e61 | A54 | DT-06 | inconclusive | `deviceidle force-idle` refused ("stopped at INACTIVE") with an active location service on USB; positions continued. Repeat unplugged, overnight |
| 2026-12-09 | 99c1e61 | A54 | Offer and accept | pass | Offer reached the phone (10 s timer, earnings, distances, goods, cash); accepted; job screen complete |
| 2026-12-09 | 99c1e61 | A54 | DT-08 | pass | With the API unreachable: "Start loading" → status Loading, "Saved – waiting for network", cancel and no-show hidden. Note: removing `adb reverse` alone does not cut an already-open connection; stop the API container (or the phone's network) instead |
| 2026-12-09 | 99c1e61 | A54 | DT-10 | **fail → fixed (dd454fb)** | Saved step survived a force-stop and was sent once when the API returned (LOADING ×1 in `trip_status_history`). But reopened offline, the app stopped at "Can't connect to Telalaki" and the driver could not see the job until the network was back |
| 2026-12-09 | 99c1e61 | A54 | Outbox at start-up | **fail → fixed (dd454fb)** | The API log showed two event posts for one saved step after the restart: two parallel reads of the saved steps each added them. The server applied the step once (event ids); the phone stored them twice |
| 2026-12-09 | dd454fb | A54 | DT-10 | pass | Signed in, job loaded once online. API container stopped, app force-stopped and reopened: home screen, then the job with its status and saved steps. The first start of a new install without any saved copy still shows "Can't connect" (correct: nothing to show). API back: job refreshes resumed within 15 s |
| 2026-12-09 | 99c1e61 → dd454fb | A54 | DT-11 | pass, with a display defect **fixed (dd454fb)** | Steps taken on the phone while the cable was out (Picked up with photo, Arrived at drop-off, Delivered, 1.8 km from the drop-off) were sent in order: Picked up accepted (IN_TRANSIT), Arrived at drop-off refused by the drop-off location check (422), Delivered held behind it; red card with "Resolved with support". Nothing later applied. Defect: the title said "Delivered" while the trip was in transit; now shows the server's status ("Delivering") |
| 2026-12-09 | 99c1e61 | A54 | Sign-out | explained: most likely the Log out icon | The tester is not sure. Phone log: the driver app process ran from before 10:17 until the 10:35 reinstall (no restart). Camera at 10:18 and 10:21, a call at 10:22, reopened from the launcher at 10:23. No server contact from 10:17 (cable out), so the server cannot have ended the session. The only other path that deletes the tokens is the Log out icon on the home screen: one tap, no confirmation, works offline and with a job open. Saved steps survived and were sent after signing in again as the same driver. Proposed: confirm before logging out, with a warning when a job is open or steps are unsent |
| 2026-12-09 | c23f641 → acbbed0 | A54 | Log out confirmation | pass | With job TL-261209-00026 open, one refused and one waiting step: "Log out?" shows the open-job warning, the refused step (contact support) and "1 step taken offline has not been sent yet"; "Stay logged in" is the main button and keeps the session. The first build counted the refused step as waiting; fixed the same day |
| | | | DT-07, DT-09, DT-12 … DT-15, DT-17 … DT-20 | pending | DT-07 needs driving or walking 300 m; DT-09 and DT-12 need the pickup photos (camera); the rest need the tester |

## 7. Known limitations to confirm on hardware

- Background-location permission ("Allow all the time") is deliberately not requested (DOC-12 §10). Tracking depends on the foreground service, which OEM battery managers may stop. DT-13 and DT-14 measure this.
- Push notifications and full-screen offer alerts are not implemented yet (they need the Firebase project). The driver must keep the app's work screen running to receive offers. Offers arrive by polling every 10 s while online.
- The 30-minute auto-offline runs in the app. If the OS kills the app, the driver stays marked online on the server. However, dispatch only offers jobs to drivers with a fresh position (DOC-15 §6), and consecutive missed offers take the driver offline (`dispatch.missed_offers_auto_offline`). Record in DT-13 and DT-14 how long a killed app stays online.
