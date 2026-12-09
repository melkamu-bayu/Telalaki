# telalaki_auth

Shared sign-in flow for the customer and driver apps (DOC-11 CS-01…04, DOC-12 DS-01…04):

- `AuthController`: the flow's state (splash, update required, language, phone, code,
  profile, signed in, blocked) on top of `telalaki_core`'s `AuthService`.
- `buildAuthRouter`: go_router routes guarded by that state.
- Screens: splash, language, phone, SMS code, blocking states (force update, suspended,
  deletion requested). Profile screens stay in each app.
- `SecureKeyValueStore`: tokens in Android Keystore / iOS Keychain storage.
- `SecureScreen`: `FLAG_SECURE` through the `et.telalaki/secure_screen` channel that each
  app's `MainActivity` implements.
- `testing.dart` (tests only): `FakeBackend`, an in-memory API with the real contracts.

Strings: `lib/src/l10n/auth_{en,am}.arb`, regenerate with `flutter gen-l10n`. The Amharic
texts are drafts for translator review.
