import 'dart:async';
import 'dart:convert';
import 'dart:io' show SocketException, HandshakeException;

import 'package:http/http.dart' as http;

import 'api_exception.dart';

typedef Json = Map<String, Object?>;

/// Thin JSON client for the Telalaki REST API (DOC-10). Sends the app version
/// and language on every request and turns problem responses into
/// [ApiException]. Never logs bodies or headers (tokens, phone numbers).
class ApiClient {
  ApiClient({
    required Uri baseUrl,
    required this.appVersion,
    http.Client? httpClient,
    this.timeout = const Duration(seconds: 20),
  }) : _base = baseUrl,
       _http = httpClient ?? http.Client();

  final Uri _base;
  final http.Client _http;
  final String appVersion;
  final Duration timeout;

  /// `am` or `en`; sent as `Accept-Language`.
  String language = 'am';

  Future<Json?> get(
    String path, {
    String? bearer,
    Map<String, String>? query,
  }) => _send('GET', path, bearer: bearer, query: query);

  Future<Json?> post(
    String path, {
    Object? body,
    String? bearer,
    Map<String, String>? headers,
  }) => _send('POST', path, body: body, bearer: bearer, headers: headers);

  Future<Json?> patch(String path, {Object? body, String? bearer}) =>
      _send('PATCH', path, body: body, bearer: bearer);

  Future<Json?> put(String path, {Object? body, String? bearer}) =>
      _send('PUT', path, body: body, bearer: bearer);

  Future<Json?> delete(String path, {String? bearer}) =>
      _send('DELETE', path, bearer: bearer);

  Future<Json?> _send(
    String method,
    String path, {
    Object? body,
    String? bearer,
    Map<String, String>? query,
    Map<String, String>? headers,
  }) async {
    final uri = _base.replace(
      path: '${_base.path.replaceAll(RegExp(r'/$'), '')}$path',
      queryParameters: query,
    );
    final request = http.Request(method, uri)
      ..headers.addAll({
        'Accept': 'application/json',
        'Accept-Language': language,
        'X-App-Version': appVersion,
        if (bearer != null) 'Authorization': 'Bearer $bearer',
        ...?headers,
      });
    if (body != null) {
      request.headers['Content-Type'] = 'application/json';
      request.body = jsonEncode(body);
    }
    final http.Response response;
    try {
      response = await http.Response.fromStream(
        await _http.send(request).timeout(timeout),
      );
    } on TimeoutException {
      throw const ApiException.network();
    } on SocketException {
      throw const ApiException.network();
    } on HandshakeException {
      throw const ApiException.network();
    } on http.ClientException {
      throw const ApiException.network();
    }
    final decoded = _decode(response);
    if (response.statusCode >= 200 && response.statusCode < 300) {
      return decoded;
    }
    throw _problem(response.statusCode, decoded);
  }

  static Json? _decode(http.Response response) {
    if (response.bodyBytes.isEmpty) return null;
    try {
      final value = jsonDecode(utf8.decode(response.bodyBytes));
      return value is Map<String, Object?> ? value : {'items': value};
    } on FormatException {
      return null;
    }
  }

  static ApiException _problem(int status, Json? body) {
    if (body == null || body['code'] is! String) {
      return ApiException(status: status, code: ApiException.unexpected);
    }
    final known = {
      'type',
      'title',
      'status',
      'detail',
      'instance',
      'code',
      'errors',
      'request_id',
    };
    return ApiException(
      status: status,
      code: body['code']! as String,
      title: body['title'] as String?,
      detail: body['detail'] as String?,
      errors: [
        for (final e in (body['errors'] as List<Object?>?) ?? const [])
          if (e is Map<String, Object?>)
            FieldProblem(
              field: '${e['field'] ?? ''}',
              code: '${e['code'] ?? ''}',
              message: e['message'] as String?,
            ),
      ],
      extra: {
        for (final entry in body.entries)
          if (!known.contains(entry.key)) entry.key: entry.value,
      },
    );
  }

  void close() => _http.close();
}
