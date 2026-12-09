import 'dart:async';
import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:test/test.dart';

const _user = {
  'id': '0193a6f0-0000-7000-8000-000000000001',
  'phone': '+251911234567',
  'full_name': null,
  'email': null,
  'language': 'am',
  'status': 'ACTIVE',
};

Map<String, Object?> _tokens(int n, {int expiresIn = 900}) => {
  'access_token': 'access-$n',
  'refresh_token': 'refresh-$n',
  'token_type': 'Bearer',
  'expires_in': expiresIn,
  'user': _user,
  'profile_status': 'PROFILE_REQUIRED',
};

http.Response _json(Object body, [int status = 200]) => http.Response(
  jsonEncode(body),
  status,
  headers: {'content-type': 'application/json'},
);

http.Response _problem(
  int status,
  String code, [
  Map<String, Object?>? extra,
]) => _json({'status': status, 'title': code, 'code': code, ...?extra}, status);

class _Harness {
  _Harness(Future<http.Response> Function(http.Request) handler) {
    client = MockClient((request) {
      requests.add(request);
      return handler(request);
    });
    auth = AuthService(
      api: ApiClient(
        baseUrl: Uri.parse('http://api.test'),
        appVersion: '1.0.0',
        httpClient: client,
      ),
      store: TokenStore(kv, TelalakiApp.customer),
      app: TelalakiApp.customer,
      clock: () => now,
    );
  }

  late final MockClient client;
  late final AuthService auth;
  final kv = MemoryKeyValueStore();
  final requests = <http.Request>[];
  DateTime now = DateTime.utc(2026, 12, 5, 12);

  Iterable<String> get paths => requests.map((r) => r.url.path);
}

const _device = DeviceInfo(installId: 'install-12345678', platform: 'ANDROID');

Future<Account> _signIn(_Harness h) async {
  final challenge = await h.auth.requestCode('0911 234 567');
  return h.auth.verifyCode(challenge, '123456', _device);
}

Future<http.Response> _signInHandler(http.Request r) async =>
    switch (r.url.path) {
      '/v1/auth/otp/request' => _json({
        'challenge_id': 'c-1',
        'expires_in': 300,
        'resend_after': 60,
      }, 202),
      '/v1/auth/otp/verify' => _json(_tokens(1)),
      _ => _problem(404, 'NOT_FOUND'),
    };

void main() {
  test('sign-in normalises the phone and stores tokens', () async {
    final h = _Harness(_signInHandler);
    final account = await _signIn(h);
    expect(account.needsProfile, isTrue);
    final request = jsonDecode(h.requests.first.body) as Map<String, Object?>;
    expect(request['phone'], '+251911234567');
    expect(request['app'], 'CUSTOMER');
    expect(h.requests.first.headers['X-App-Version'], '1.0.0');
    final stored = await TokenStore(h.kv, TelalakiApp.customer).readTokens();
    expect(stored!.refreshToken, 'refresh-1');
  });

  test('invalid phone is rejected before any request', () async {
    final h = _Harness(_signInHandler);
    await expectLater(
      h.auth.requestCode('0811 234 567'),
      throwsA(
        isA<ApiException>().having((e) => e.code, 'code', 'VALIDATION_ERROR'),
      ),
    );
    expect(h.requests, isEmpty);
  });

  test('problem details are parsed', () async {
    final h = _Harness(
      (r) async => _problem(429, 'RATE_LIMITED', {'retry_after': 42}),
    );
    await expectLater(
      h.auth.requestCode('0911234567'),
      throwsA(
        isA<ApiException>().having((e) => e.retryAfter, 'retryAfter', 42),
      ),
    );
  });

  test(
    'concurrent calls share one refresh (refresh token sent once)',
    () async {
      var refreshes = 0;
      final gate = Completer<void>();
      final h = _Harness((r) async {
        switch (r.url.path) {
          case '/v1/auth/token/refresh':
            refreshes++;
            await gate.future;
            return _json(_tokens(2));
          case '/v1/me':
            return r.headers['Authorization'] == 'Bearer access-2'
                ? _json({
                    'user': _user,
                    'app': 'CUSTOMER',
                    'profile_status': 'COMPLETE',
                  })
                : _problem(401, 'TOKEN_EXPIRED');
          default:
            return _signInHandler(r);
        }
      });
      await _signIn(h);
      h.now = h.now.add(const Duration(minutes: 16)); // access token expired
      final calls = [h.auth.me(), h.auth.me(), h.auth.me()];
      gate.complete();
      final results = await Future.wait(calls);
      expect(results.every((a) => a.profileStatus == 'COMPLETE'), isTrue);
      expect(refreshes, 1);
    },
  );

  test('server TOKEN_EXPIRED triggers one refresh and a retry', () async {
    final h = _Harness((r) async {
      switch (r.url.path) {
        case '/v1/auth/token/refresh':
          return _json(_tokens(2));
        case '/v1/me':
          return r.headers['Authorization'] == 'Bearer access-2'
              ? _json({
                  'user': _user,
                  'app': 'CUSTOMER',
                  'profile_status': 'COMPLETE',
                })
              : _problem(401, 'TOKEN_EXPIRED');
        default:
          return _signInHandler(r);
      }
    });
    await _signIn(h);
    expect((await h.auth.me()).profileStatus, 'COMPLETE');
    expect(h.paths.where((p) => p == '/v1/auth/token/refresh'), hasLength(1));
  });

  test('a wrong confirmation code is an error, not a lost session', () async {
    final h = _Harness(
      (r) async => switch (r.url.path) {
        '/v1/driver/payout-methods' => _problem(401, 'OTP_INVALID'),
        '/v1/me/phone/confirm' => _problem(401, 'OTP_EXPIRED'),
        _ => _signInHandler(r),
      },
    );
    await _signIn(h);
    for (final (path, code) in [
      ('/v1/driver/payout-methods', 'OTP_INVALID'),
      ('/v1/me/phone/confirm', 'OTP_EXPIRED'),
    ]) {
      await expectLater(
        h.auth.authorized((b) => h.auth.api.post(path, bearer: b)),
        throwsA(isA<ApiException>().having((e) => e.code, 'code', code)),
      );
    }
    expect(h.auth.hasSession, isTrue);
    expect(h.paths, isNot(contains('/v1/auth/token/refresh')));
    expect(
      await TokenStore(h.kv, TelalakiApp.customer).readTokens(),
      isNotNull,
    );
  });

  test('an unauthenticated answer still ends the session', () async {
    final h = _Harness(
      (r) async => switch (r.url.path) {
        '/v1/me' => _problem(401, 'UNAUTHENTICATED'),
        _ => _signInHandler(r),
      },
    );
    await _signIn(h);
    await expectLater(h.auth.me(), throwsA(isA<SessionEndedException>()));
    expect(h.auth.hasSession, isFalse);
  });

  test('a rejected refresh ends the session and clears tokens', () async {
    final h = _Harness(
      (r) async => switch (r.url.path) {
        '/v1/auth/token/refresh' => _problem(401, 'UNAUTHENTICATED'),
        '/v1/me' => _problem(401, 'TOKEN_EXPIRED'),
        _ => _signInHandler(r),
      },
    );
    await _signIn(h);
    final ended = h.auth.sessionEnded.first;
    await expectLater(h.auth.me(), throwsA(isA<SessionEndedException>()));
    await ended;
    expect(h.auth.hasSession, isFalse);
    expect(await TokenStore(h.kv, TelalakiApp.customer).readTokens(), isNull);
  });

  test('offline refresh keeps the session', () async {
    final h = _Harness((r) async {
      if (r.url.path == '/v1/auth/token/refresh') {
        throw http.ClientException('offline');
      }
      return _signInHandler(r);
    });
    await _signIn(h);
    h.now = h.now.add(const Duration(minutes: 16));
    await expectLater(
      h.auth.me(),
      throwsA(
        isA<ApiException>().having((e) => e.isNetwork, 'isNetwork', isTrue),
      ),
    );
    expect(h.auth.hasSession, isTrue);
  });

  test('logout clears tokens even when the server is unreachable', () async {
    final h = _Harness((r) async {
      if (r.url.path == '/v1/auth/logout') {
        throw http.ClientException('offline');
      }
      return _signInHandler(r);
    });
    await _signIn(h);
    await h.auth.logout();
    expect(h.auth.hasSession, isFalse);
    expect(await TokenStore(h.kv, TelalakiApp.customer).readTokens(), isNull);
  });

  test('restore without stored tokens makes no request', () async {
    final h = _Harness(_signInHandler);
    expect(await h.auth.restore(), isNull);
    expect(h.requests, isEmpty);
  });

  group('offline start (Samsung A54, 2026-12-09)', () {
    const config = {
      'min_supported_version': {'customer': '1.0.0', 'driver': '1.0.0'},
      'support_phone': null,
      'languages': <Object?>[],
      'cities': <Object?>[],
      'legal': {'terms_version': 't-1', 'privacy_version': 'p-1'},
      'features': <String, Object?>{},
    };
    var online = true;
    Future<http.Response> handler(http.Request r) async {
      if (!online) throw http.ClientException('offline');
      return switch (r.url.path) {
        '/v1/catalog/app-config' => _json(config),
        '/v1/me' => _json({
          'user': _user,
          'app': 'CUSTOMER',
          'profile_status': 'COMPLETE',
        }),
        _ => await _signInHandler(r),
      };
    }

    setUp(() => online = true);

    test(
      'without a network, the last app-config and account are used',
      () async {
        final h = _Harness(handler);
        await _signIn(h);
        await h.auth.appConfig();
        await h.auth.me();
        online = false;
        final again = _Harness(handler);
        again.kv.values.addAll(h.kv.values);
        expect((await again.auth.appConfig()).termsVersion, 't-1');
        expect((await again.auth.restore())!.user.phone, '+251911234567');
      },
    );

    test('nothing saved yet: the network error stands', () async {
      online = false;
      final h = _Harness(handler);
      await expectLater(
        h.auth.appConfig(),
        throwsA(
          isA<ApiException>().having((e) => e.isNetwork, 'network', true),
        ),
      );
    });

    test('a server answer is never replaced by the saved copy', () async {
      final h = _Harness(handler);
      await h.auth.appConfig();
      final down = _Harness((r) async => _problem(503, 'UNAVAILABLE'));
      down.kv.values.addAll(h.kv.values);
      await expectLater(
        down.auth.appConfig(),
        throwsA(isA<ApiException>().having((e) => e.status, 'status', 503)),
      );
    });

    test('signing out deletes the saved copies', () async {
      final h = _Harness(handler);
      await _signIn(h);
      await h.auth.me();
      await h.auth.appConfig();
      expect(
        h.kv.values.keys.where((k) => k.contains('.cache.')),
        hasLength(2),
      );
      await h.auth.logout();
      expect(h.kv.values.keys.where((k) => k.contains('.cache')), isEmpty);
    });
  });
}
