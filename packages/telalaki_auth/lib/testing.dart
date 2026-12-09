/// TEST ONLY: an in-memory stand-in for the Telalaki API used by the apps'
/// widget tests. It follows the real request/response contracts (DOC-10,
/// API-001…005, API-014, API-030, API-060) but is never used by app code.
library;

import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';

import 'src/auth_controller.dart';

class FakeBackend {
  FakeBackend({
    this.minVersion = '1.0.0',
    this.termsVersion = 'draft-2026-12',
    this.privacyVersion = 'draft-2026-12',
    this.userStatus = 'ACTIVE',
    this.profileStatus = 'PROFILE_REQUIRED',
    this.code = '123456',
  });

  String minVersion;
  String? termsVersion;
  String? privacyVersion;
  String userStatus;
  String profileStatus;
  String code;
  String? fullName;
  int remainingAttempts = 5;

  /// Extra routes for an app's own tests; consulted first, null falls through.
  Future<http.Response?> Function(http.Request request)? extra;

  /// No network at all: every request fails before reaching the server.
  bool offline = false;

  /// Request paths in order, and the decoded JSON bodies by path.
  final paths = <String>[];
  final bodies = <String, Map<String, Object?>>{};
  final kv = MemoryKeyValueStore();

  static const cityId = '01a24767-e9ef-72dd-8284-95d23f8c37f2';

  Map<String, Object?> get _user => {
    'id': '0193a6f0-0000-7000-8000-000000000001',
    'phone': '+251911234567',
    'full_name': fullName,
    'email': null,
    'language': 'en',
    'status': userStatus,
  };

  Map<String, Object?> get _tokens => {
    'access_token': 'access',
    'refresh_token': 'refresh-token-value-000000',
    'token_type': 'Bearer',
    'expires_in': 900,
    'user': _user,
    'profile_status': profileStatus,
  };

  http.Response _json(Object body, [int status = 200]) => http.Response(
    jsonEncode(body),
    status,
    headers: {'content-type': 'application/json; charset=utf-8'},
  );

  http.Response _problem(
    int status,
    String code, [
    Map<String, Object?>? extra,
  ]) =>
      _json({'status': status, 'title': code, 'code': code, ...?extra}, status);

  Future<http.Response> _handle(http.Request r) async {
    if (offline) throw http.ClientException('no network', r.url);
    paths.add('${r.method} ${r.url.path}');
    if (r.body.isNotEmpty) {
      bodies[r.url.path] = jsonDecode(r.body) as Map<String, Object?>;
    }
    final handled = await extra?.call(r);
    if (handled != null) return handled;
    switch ('${r.method} ${r.url.path}') {
      case 'GET /v1/catalog/app-config':
        return _json({
          'min_supported_version': {
            'customer': minVersion,
            'driver': minVersion,
          },
          'support_phone': '+251911000000',
          'languages': [
            {'code': 'am', 'name': 'Amharic', 'native_name': 'አማርኛ'},
            {'code': 'en', 'name': 'English', 'native_name': 'English'},
          ],
          'cities': [
            {'id': cityId, 'name_en': 'Addis Ababa', 'name_am': 'አዲስ አበባ'},
          ],
          'legal': {
            'terms_version': termsVersion,
            'privacy_version': privacyVersion,
          },
          'features': <String, bool>{},
        });
      case 'POST /v1/auth/otp/request':
        return _json({
          'challenge_id': 'c-1',
          'expires_in': 300,
          'resend_after': 60,
        }, 202);
      case 'POST /v1/auth/otp/verify':
        final body = jsonDecode(r.body) as Map<String, Object?>;
        if (body['code'] != code) {
          remainingAttempts--;
          return _problem(401, 'OTP_INVALID', {
            'remaining_attempts': remainingAttempts,
          });
        }
        return _json(_tokens);
      case 'POST /v1/auth/token/refresh':
        return _json(_tokens);
      case 'GET /v1/me':
        return _json({
          'user': _user,
          'app': 'CUSTOMER',
          'profile_status': profileStatus,
        });
      case 'POST /v1/customer/profile':
        final body = jsonDecode(r.body) as Map<String, Object?>;
        if (body['accepted_terms_version'] != termsVersion) {
          return _problem(409, 'LEGAL_VERSION_OUTDATED');
        }
        fullName = body['full_name'] as String?;
        profileStatus = 'COMPLETE';
        return _json({'user_id': _user['id']}, 201);
      case 'POST /v1/driver/profile':
        final body = jsonDecode(r.body) as Map<String, Object?>;
        fullName = body['full_name'] as String?;
        profileStatus = 'DRIVER_REGISTERED';
        return _json({'user_id': _user['id'], 'status': 'REGISTERED'}, 201);
      case 'POST /v1/auth/logout':
        return http.Response('', 204);
      default:
        return _problem(404, 'NOT_FOUND');
    }
  }

  /// A controller wired to this backend, as `createAuthController` builds it
  /// on a device.
  AuthController controller(TelalakiApp app, {String appVersion = '1.0.0'}) {
    final store = TokenStore(kv, app);
    return AuthController(
      auth: AuthService(
        api: ApiClient(
          baseUrl: Uri.parse('http://api.test'),
          appVersion: appVersion,
          httpClient: MockClient(_handle),
        ),
        store: store,
        app: app,
      ),
      store: store,
      appVersion: appVersion,
      platform: 'ANDROID',
    );
  }
}
