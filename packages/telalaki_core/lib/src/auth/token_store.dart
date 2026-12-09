import 'dart:convert';

import '../api/api_client.dart';
import '../api/api_exception.dart';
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

  /// Signing out also removes every cached response: they belong to the account.
  Future<void> clearTokens() async {
    await _store.delete(_tokensKey);
    await clearCache();
  }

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

  // Last good responses, for starting and working without a network.
  String get _cacheIndexKey => '$_prefix.cache_index';
  String _cacheKey(String name) => '$_prefix.cache.$name';

  Future<Json?> readCache(String name) async {
    final raw = await _store.read(_cacheKey(name));
    if (raw == null) return null;
    try {
      return jsonDecode(raw) as Json;
    } on FormatException {
      return null;
    }
  }

  /// Stores [value] under [name]; null removes it.
  Future<void> writeCache(String name, Json? value) async {
    if (value == null) {
      await _store.delete(_cacheKey(name));
      return;
    }
    await _store.write(_cacheKey(name), jsonEncode(value));
    final names = await _cacheNames();
    if (!names.contains(name)) {
      await _store.write(_cacheIndexKey, [...names, name].join(','));
    }
  }

  Future<void> clearCache() async {
    for (final name in await _cacheNames()) {
      await _store.delete(_cacheKey(name));
    }
    await _store.delete(_cacheIndexKey);
  }

  Future<List<String>> _cacheNames() async {
    final raw = await _store.read(_cacheIndexKey);
    return raw == null || raw.isEmpty ? const [] : raw.split(',');
  }

  /// Runs [fetch] and keeps its result under [name]. Only when there is no network
  /// does it answer from that copy instead; server answers (errors included) are never
  /// replaced. Without a copy, the network error is rethrown. [onCached] is told
  /// whether the answer came from the copy.
  Future<Json?> cached(
    String name,
    Future<Json?> Function() fetch, {
    void Function(bool fromCache)? onCached,
  }) async {
    try {
      final value = await fetch();
      await writeCache(name, value);
      onCached?.call(false);
      return value;
    } on ApiException catch (e) {
      if (!e.isNetwork) rethrow;
      final copy = await readCache(name);
      if (copy == null) rethrow;
      onCached?.call(true);
      return copy;
    }
  }
}
