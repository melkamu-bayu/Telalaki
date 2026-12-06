import 'dart:async';
import 'dart:math';

import 'package:flutter/foundation.dart';
import 'package:telalaki_core/telalaki_core.dart';

/// Where the app is in the sign-in flow. The app's router maps each stage to a
/// screen (DOC-11 §2, DOC-12 §2).
enum AuthStage {
  /// Splash (CS-01/DS-01): loading app-config and the stored session.
  starting,

  /// app-config could not be loaded and there is no usable session.
  startFailed,

  /// Below `min_supported_version` (TC-CUS-038).
  updateRequired,

  /// First launch: CS-02/DS-02.
  chooseLanguage,

  /// CS-03/DS-03, then CS-04/DS-04 while [AuthController.challenge] is set.
  signedOut,

  /// Signed in, profile not created yet: CS-05/DS-06.
  needsProfile,

  /// Signed in with a profile.
  signedIn,

  /// FR-AUTH-10: suspended, deactivated or deletion requested (CS-29/DS-31).
  blocked,
}

/// Sign-in state for one app. Screens call its methods; failures are thrown as
/// [ApiException] for the screen to show.
class AuthController extends ChangeNotifier {
  AuthController({
    required this.auth,
    required this.store,
    required this.appVersion,
    required this.platform,
    this.osVersion,
    Random? random,
  }) : _random = random ?? Random.secure() {
    _sessionEnded = auth.sessionEnded.listen((_) => _signedOut());
  }

  final AuthService auth;
  final TokenStore store;
  final String appVersion;

  /// ANDROID or IOS.
  final String platform;
  final String? osVersion;
  final Random _random;
  late final StreamSubscription<void> _sessionEnded;

  AuthStage _stage = AuthStage.starting;
  AuthStage get stage => _stage;

  RemoteConfig? config;
  Account? account;
  OtpChallenge? challenge;

  /// The number of the last code request, to pre-fill phone entry.
  String? lastPhone;

  /// `am` or `en`; null until chosen on first launch.
  String? language;

  /// Loads the language, app-config and stored session. Safe to call again
  /// after [AuthStage.startFailed].
  Future<void> start() async {
    _set(AuthStage.starting);
    language = await store.readLanguage();
    if (language != null) auth.api.language = language!;
    try {
      config = await auth.appConfig();
    } on ApiException {
      _set(AuthStage.startFailed);
      return;
    }
    if (config!.requiresUpdate(auth.app, appVersion)) {
      _set(AuthStage.updateRequired);
      return;
    }
    if (language == null) {
      _set(AuthStage.chooseLanguage);
      return;
    }
    try {
      account = await auth.restore();
    } on ApiException {
      // Server unreachable with stored tokens: retry from the splash.
      _set(AuthStage.startFailed);
      return;
    }
    _fromAccount();
  }

  /// Shows the app in [code] at once, before it is confirmed (CS-02).
  void selectLanguage(String code) {
    language = code;
    auth.api.language = code;
    notifyListeners();
  }

  /// Saves the language; on first launch, continues to phone entry.
  Future<void> chooseLanguage(String code) async {
    language = code;
    auth.api.language = code;
    await store.writeLanguage(code);
    if (_stage == AuthStage.chooseLanguage) {
      _set(AuthStage.signedOut);
    } else {
      notifyListeners();
    }
  }

  Future<void> requestCode(String phone) async {
    challenge = await auth.requestCode(phone);
    notifyListeners();
  }

  /// Sends a new code to the same number.
  Future<void> resendCode() async {
    final current = challenge;
    if (current == null) return;
    challenge = await auth.requestCode(current.phone);
    notifyListeners();
  }

  void changeNumber() {
    lastPhone = challenge?.phone ?? lastPhone;
    challenge = null;
    notifyListeners();
  }

  Future<void> verifyCode(String code) async {
    final current = challenge;
    if (current == null) return;
    account = await auth.verifyCode(current, code, await _device());
    challenge = null;
    _fromAccount();
  }

  /// Reloads app-config, e.g. after `LEGAL_VERSION_OUTDATED`.
  Future<void> reloadConfig() async {
    config = await auth.appConfig();
    notifyListeners();
  }

  /// After the profile screen created the profile.
  Future<void> profileCreated() async {
    account = await auth.me();
    _fromAccount();
  }

  Future<void> logout() async {
    await auth.logout();
    _signedOut();
  }

  /// Runs an authenticated call for a screen; a session that cannot continue
  /// moves the app back to phone entry.
  Future<T> authorized<T>(
    Future<T> Function(ApiClient api, String bearer) call,
  ) => auth.authorized((bearer) => call(auth.api, bearer));

  Future<DeviceInfo> _device() async {
    var installId = await store.readInstallId();
    if (installId == null) {
      const alphabet = 'abcdefghijklmnopqrstuvwxyz0123456789';
      installId = List.generate(
        32,
        (_) => alphabet[_random.nextInt(alphabet.length)],
      ).join();
      await store.writeInstallId(installId);
    }
    return DeviceInfo(
      installId: installId,
      platform: platform,
      osVersion: osVersion == null || osVersion!.length <= 50
          ? osVersion
          : osVersion!.substring(0, 50),
      appVersion: appVersion,
    );
  }

  void _fromAccount() {
    final a = account;
    if (a == null) {
      _set(AuthStage.signedOut);
    } else if (!a.user.isActive) {
      _set(AuthStage.blocked);
    } else if (a.needsProfile) {
      _set(AuthStage.needsProfile);
    } else {
      _set(AuthStage.signedIn);
    }
  }

  void _signedOut() {
    account = null;
    challenge = null;
    if (_stage != AuthStage.starting) _set(AuthStage.signedOut);
  }

  void _set(AuthStage next) {
    _stage = next;
    notifyListeners();
  }

  @override
  void dispose() {
    unawaited(_sessionEnded.cancel());
    super.dispose();
  }
}
