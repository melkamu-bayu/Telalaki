# Telalaki (customer app)

Telalaki customer app (DOC-11). Android package `et.telalaki.customer`.

```sh
flutter pub get
flutter analyze
flutter test
flutter run --dart-define=FLAVOR=dev          # backend on the host: make up
```
Staging/production builds must pass `FLAVOR`, `API_BASE_URL` (https) and `WS_URL` (wss).

Status (Milestone 1): skeleton with theme and English/Amharic setup only. No booking features yet.
