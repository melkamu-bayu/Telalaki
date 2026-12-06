import 'dart:convert';

import 'models.dart';

/// Where tokens and the install id live. The apps use Android Keystore /
/// iOS Keychain backed storage (DOC-18 §3); tests use [MemoryKeyValueStore].
abstract interface class KeyValueStore {
  Future<String?> read(String key);
  Future<void> write(String key, String value);
  Future<void> delete(String key);
}

class MemoryKeyValueStore implements KeyValueStore {
  final Map<String, String> values = {};

  @override
  Future<String?> read(String key) async => values[key];

  @override
  Future<void> write(String key, String value) async => values[key] = value;

  @override
  Future<void> delete(String key) async => values.remove(key);
}

/// Typed access to the secure values the auth flow keeps.
class TokenStore {
  TokenStore(this._store, TelalakiApp app) : _prefix = 'telalaki.${app.name}';

  final KeyValueStore _store;
  final String _prefix;

  String get _tokensKey => '$_prefix.tokens';

  Future<StoredTokens?> readTokens() async {
    final raw = await _store.read(_tokensKey);
    if (raw == null) return null;
    try {
      return StoredTokens.fromJson(jsonDecode(raw) as Map<String, Object?>);
    } on Object {
      await _store.delete(_tokensKey); // unreadable: sign in again
      return null;
    }
  }

  Future<void> writeTokens(StoredTokens tokens) =>
      _store.write(_tokensKey, jsonEncode(tokens.toJson()));

  Future<void> clearTokens() => _store.delete(_tokensKey);

  Future<String?> readLanguage() => _store.read('$_prefix.language');

  Future<void> writeLanguage(String code) =>
      _store.write('$_prefix.language', code);

  Future<String?> readInstallId() => _store.read('$_prefix.install_id');

  Future<void> writeInstallId(String id) =>
      _store.write('$_prefix.install_id', id);

  /// A small device setting of this app (e.g. a consent already given).
  Future<String?> readSetting(String name) =>
      _store.read('$_prefix.setting.$name');

  Future<void> writeSetting(String name, String value) =>
      _store.write('$_prefix.setting.$name', value);
}
