# Telalaki Driver (driver app)

Telalaki driver app (DOC-12). Android package `et.telalaki.driver`.

```sh
flutter pub get
flutter analyze
flutter test
flutter run --dart-define=FLAVOR=dev          # backend on the host: make up
```
Staging/production builds must pass `FLAVOR`, `API_BASE_URL` (https) and `WS_URL` (wss).

Status (Milestone 2.4): sign-in works against the backend: splash with version check,
language, phone, SMS code and personal details (DS-01…04, DS-06 without the selfie), then a placeholder home with logout. Tokens are kept in
Keystore/Keychain storage (`flutter_secure_storage`) and refreshed automatically, one refresh at
a time. The code screen blocks screenshots on Android (`FLAG_SECURE`).

Local sign-in: run the backend (`make up`), start the app on an Android emulator, and read the
SMS code at http://localhost:8025 (Mailpit). The shared flow lives in `packages/telalaki_auth`.

Not yet: Android SMS User Consent autofill (the code field accepts the system's one-time-code
autofill and paste), links to the Terms and Privacy Notice (no published texts yet), and the
Amharic texts need translator review.
