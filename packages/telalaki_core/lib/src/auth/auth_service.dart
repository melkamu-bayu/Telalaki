import 'dart:async';

import '../api/api_client.dart';
import '../api/api_exception.dart';
import '../phone.dart';
import 'models.dart';
import 'token_store.dart';

/// Thrown when the session cannot continue (refresh token revoked, reused or
/// expired). The app returns to phone entry; tokens are already cleared.
class SessionEndedException implements Exception {
  const SessionEndedException();
}

/// Phone sign-in, token storage and refresh for one app (FR-AUTH-01…05).
///
/// Refresh is single-flight: concurrent callers share one refresh request, so
/// the rotating refresh token is never sent twice (a second use would look
/// like token theft and end every session of the family, DOC-18 §3).
class AuthService {
  AuthService({
    required this.api,
    required this.store,
    required this.app,
    DateTime Function()? clock,
  }) : _now = clock ?? DateTime.now;

  final ApiClient api;
  final TokenStore store;
  final TelalakiApp app;
  final DateTime Function() _now;

  StoredTokens? _tokens;
  Future<StoredTokens>? _refreshing;
  final _ended = StreamController<void>.broadcast();

  /// Fires when the session ends without the user logging out.
  Stream<void> get sessionEnded => _ended.stream;

  bool get hasSession => _tokens != null;

  /// Loads stored tokens and the account. Null when signed out.
  Future<Account?> restore() async {
    _tokens = await store.readTokens();
    if (_tokens == null) return null;
    try {
      return await me();
    } on SessionEndedException {
      return null;
    }
  }

  Future<OtpChallenge> requestCode(String phoneInput) async {
    final phone = normalizeEtMobile(phoneInput);
    if (phone == null) {
      throw const ApiException(
        status: 422,
        code: 'VALIDATION_ERROR',
        errors: [FieldProblem(field: 'phone', code: 'invalid_phone')],
      );
    }
    final json = await api.post(
      '/v1/auth/otp/request',
      body: {'phone': phone, 'app': app.wire, 'language': api.language},
    );
    return OtpChallenge.fromJson(json!, phone);
  }

  Future<Account> verifyCode(
    OtpChallenge challenge,
    String code,
    DeviceInfo device,
  ) async {
    final json = await api.post(
      '/v1/auth/otp/verify',
      body: {
        'challenge_id': challenge.id,
        'code': code,
        'device': device.toJson(),
      },
    );
    await _save(StoredTokens.fromResponse(json!, _now()));
    return Account.fromJson(json);
  }

  /// The signed-in account; without a network, the last one loaded (so the app can
  /// start offline and show work already on the phone).
  Future<Account> me() async {
    final json = await store.cached(
      'me',
      () => authorized((bearer) => api.get('/v1/me', bearer: bearer)),
    );
    return Account.fromJson(json!);
  }

  /// Runs [call] with a valid access token, refreshing first when it is about
  /// to expire and once more if the server reports `TOKEN_EXPIRED`.
  /// 401 codes about a code the user typed, answered on authorized calls.
  static const codeErrors = {
    'OTP_INVALID',
    'OTP_EXPIRED',
    'MFA_INVALID',
    'INVALID_CREDENTIALS',
  };

  Future<T> authorized<T>(Future<T> Function(String bearer) call) async {
    var tokens = _tokens;
    if (tokens == null) throw const SessionEndedException();
    if (!tokens.accessExpiresAt.isAfter(
      _now().add(const Duration(seconds: 30)),
    )) {
      tokens = await _refresh();
    }
    try {
      return await call(tokens.accessToken);
    } on ApiException catch (e) {
      if (e.status != 401) rethrow;
      // A wrong or expired confirmation code on a signed-in screen (payout
      // method, phone change, step-up) is not a dead session.
      if (codeErrors.contains(e.code)) rethrow;
      if (e.code != 'TOKEN_EXPIRED') {
        await _end(); // revoked session, logged out elsewhere, deleted account
        throw const SessionEndedException();
      }
      tokens = await _refresh();
      return call(tokens.accessToken);
    }
  }

  Future<StoredTokens> _refresh() {
    return _refreshing ??= _doRefresh().whenComplete(() => _refreshing = null);
  }

  Future<StoredTokens> _doRefresh() async {
    final current = _tokens;
    if (current == null) throw const SessionEndedException();
    try {
      final json = await api.post(
        '/v1/auth/token/refresh',
        body: {'refresh_token': current.refreshToken},
      );
      final next = StoredTokens.fromResponse(json!, _now());
      await _save(next);
      return next;
    } on ApiException catch (e) {
      if (e.status == 401 || e.status == 403) {
        await _end();
        throw const SessionEndedException();
      }
      rethrow; // offline or server error: keep the session, the caller retries
    }
  }

  /// FR-AUTH-05. Local tokens are removed even when the server cannot be reached.
  Future<void> logout() async {
    final tokens = _tokens;
    if (tokens != null) {
      try {
        await api.post('/v1/auth/logout', bearer: tokens.accessToken);
      } on ApiException {
        // Expired access token or offline: the refresh token is still deleted
        // below and expires server side.
      }
    }
    _tokens = null;
    await store.clearTokens();
  }

  Future<void> _save(StoredTokens tokens) async {
    _tokens = tokens;
    await store.writeTokens(tokens);
  }

  Future<void> _end() async {
    _tokens = null;
    await store.clearTokens();
    _ended.add(null);
  }

  /// app-config; without a network, the last one loaded. The very first start
  /// still needs a connection.
  Future<RemoteConfig> appConfig() async => RemoteConfig.fromJson(
    (await store.cached(
      'app_config',
      () => api.get('/v1/catalog/app-config'),
    ))!,
  );

  void dispose() => _ended.close();
}
