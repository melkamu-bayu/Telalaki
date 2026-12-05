import 'dart:io' show Platform;

import 'package:flutter/services.dart';
import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:package_info_plus/package_info_plus.dart';
import 'package:telalaki_core/telalaki_core.dart';

import 'auth_controller.dart';

/// [KeyValueStore] on Android Keystore / iOS Keychain (DOC-18 §3: tokens never
/// in plain preferences or logs).
class SecureKeyValueStore implements KeyValueStore {
  SecureKeyValueStore([FlutterSecureStorage? storage])
    : _storage =
          storage ??
          const FlutterSecureStorage(
            iOptions: IOSOptions(
              accessibility: KeychainAccessibility.first_unlock_this_device,
            ),
          );

  final FlutterSecureStorage _storage;

  @override
  Future<String?> read(String key) => _storage.read(key: key);

  @override
  Future<void> write(String key, String value) =>
      _storage.write(key: key, value: value);

  @override
  Future<void> delete(String key) => _storage.delete(key: key);
}

/// Builds the controller for a real device.
Future<AuthController> createAuthController({
  required AppConfig config,
  required TelalakiApp app,
}) async {
  final info = await PackageInfo.fromPlatform();
  final store = TokenStore(SecureKeyValueStore(), app);
  final api = ApiClient(baseUrl: config.apiBaseUrl, appVersion: info.version);
  return AuthController(
    auth: AuthService(api: api, store: store, app: app),
    store: store,
    appVersion: info.version,
    platform: Platform.isIOS ? 'IOS' : 'ANDROID',
    osVersion: Platform.operatingSystemVersion,
  );
}

/// Blocks screenshots and screen recording on Android while sensitive screens
/// are shown (DOC-18 §6: `FLAG_SECURE`). The apps' MainActivity implements the
/// channel; elsewhere this is a no-op.
abstract final class SecureScreen {
  static const _channel = MethodChannel('et.telalaki/secure_screen');

  static Future<void> set({required bool enabled}) async {
    if (!Platform.isAndroid) return;
    try {
      await _channel.invokeMethod<void>('set', {'enabled': enabled});
    } on MissingPluginException {
      // Widget tests and hosts without the channel.
    }
  }
}
