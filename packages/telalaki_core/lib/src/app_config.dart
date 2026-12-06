import 'package:meta/meta.dart';

/// Build flavor (DOC-20 §12). Set with `--dart-define=FLAVOR=staging`.
enum Flavor { dev, staging, prod }

/// Build-time configuration from `--dart-define` values (DOC-20 §7).
///
/// Development defaults point at the backend on the host machine as seen from
/// the Android emulator (10.0.2.2). Staging and production must use TLS.
@immutable
class AppConfig {
  const AppConfig._({
    required this.flavor,
    required this.apiBaseUrl,
    required this.wsUrl,
  });

  /// Reads FLAVOR, API_BASE_URL and WS_URL from the compile-time environment.
  factory AppConfig.fromEnvironment() => AppConfig.parse(
    flavor: const String.fromEnvironment('FLAVOR', defaultValue: 'dev'),
    apiBaseUrl: const String.fromEnvironment('API_BASE_URL'),
    wsUrl: const String.fromEnvironment('WS_URL'),
  );

  /// Validates raw values. Throws [ArgumentError] for an unknown flavor, an
  /// invalid URL, or a non-TLS URL outside development.
  factory AppConfig.parse({
    required String flavor,
    String apiBaseUrl = '',
    String wsUrl = '',
  }) {
    final f = Flavor.values.where((v) => v.name == flavor).firstOrNull;
    if (f == null) {
      throw ArgumentError.value(
        flavor,
        'FLAVOR',
        'must be one of dev, staging, prod',
      );
    }
    final api = Uri.parse(
      apiBaseUrl.isEmpty && f == Flavor.dev ? _devApi : apiBaseUrl,
    );
    final ws = Uri.parse(wsUrl.isEmpty && f == Flavor.dev ? _devWs : wsUrl);
    if (!api.hasAuthority || !ws.hasAuthority) {
      throw ArgumentError(
        'API_BASE_URL and WS_URL are required for the ${f.name} flavor',
      );
    }
    if (f != Flavor.dev && (api.scheme != 'https' || ws.scheme != 'wss')) {
      throw ArgumentError(
        'The ${f.name} flavor must use https:// and wss:// (DOC-18 §6)',
      );
    }
    return AppConfig._(flavor: f, apiBaseUrl: api, wsUrl: ws);
  }

  static const _devApi = 'http://10.0.2.2:8000';
  static const _devWs = 'ws://10.0.2.2:8001';

  final Flavor flavor;
  final Uri apiBaseUrl;
  final Uri wsUrl;

  bool get isProduction => flavor == Flavor.prod;
}
