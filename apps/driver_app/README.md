# Telalaki Driver (driver app)

Telalaki driver app (DOC-12). Android package `et.telalaki.driver`.

```sh
flutter pub get
flutter analyze
flutter test
flutter run --dart-define=FLAVOR=dev          # backend on the host: make up
```
Staging/production builds must pass `FLAVOR`, `API_BASE_URL` (https) and `WS_URL` (wss).

Status (Milestone 1): skeleton with theme and English/Amharic setup only. No booking features yet.
