import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:http/http.dart' as http;

import '../api/api_client.dart';
import '../api/api_exception.dart';

/// Content types the backend accepts (DOC-18 §7).
String? contentTypeOf(Uint8List bytes) {
  bool starts(List<int> magic, [int offset = 0]) =>
      bytes.length >= offset + magic.length &&
      [for (var i = 0; i < magic.length; i++) bytes[offset + i]].join(',') ==
          magic.join(',');
  if (starts([0xFF, 0xD8, 0xFF])) return 'image/jpeg';
  if (starts([0x89, 0x50, 0x4E, 0x47])) return 'image/png';
  if (starts([0x52, 0x49, 0x46, 0x46]) && starts([0x57, 0x45, 0x42, 0x50], 8)) {
    return 'image/webp';
  }
  if (starts([0x66, 0x74, 0x79, 0x70], 4)) return 'image/heic';
  if (starts([0x25, 0x50, 0x44, 0x46])) return 'application/pdf';
  return null;
}

/// Largest upload the backend accepts (10 MiB, API-021).
const maxUploadBytes = 10 * 1024 * 1024;

/// Uploads a file the way API-021/022 require: ask for a signed URL bound to
/// the exact type, size and SHA-256, PUT the bytes straight to storage, then
/// ask the backend to check it (virus scan, re-encoding). Returns the file id
/// once the file is `CLEAN`.
class FileUploader {
  FileUploader({required this.authorized, http.Client? storageClient})
    : _storage = storageClient ?? http.Client();

  /// Runs an API call with a fresh access token (AuthController.authorized).
  final Future<T> Function<T>(
    Future<T> Function(ApiClient api, String bearer) call,
  )
  authorized;
  final http.Client _storage;

  Future<String> upload({
    required String purpose,
    required Uint8List bytes,
    DateTime? capturedAt,
  }) async {
    final type = contentTypeOf(bytes);
    if (type == null) {
      throw const ApiException(status: 422, code: 'UNSUPPORTED_FILE_TYPE');
    }
    if (bytes.length > maxUploadBytes) {
      throw const ApiException(status: 422, code: 'FILE_TOO_LARGE');
    }
    final signed = (await authorized(
      (api, bearer) => api.post(
        '/v1/files/upload-url',
        bearer: bearer,
        body: {
          'purpose': purpose,
          'content_type': type,
          'size_bytes': bytes.length,
          'sha256': sha256.convert(bytes).toString(),
          if (capturedAt != null)
            'captured_at': capturedAt.toUtc().toIso8601String(),
        },
      ),
    ))!;
    final headers = {
      for (final e in (signed['headers']! as Map<String, Object?>).entries)
        e.key: '${e.value}',
    };
    final http.Response put;
    try {
      put = await _storage.put(
        Uri.parse(signed['upload_url']! as String),
        headers: headers,
        body: bytes,
      );
    } on http.ClientException {
      throw const ApiException.network();
    }
    if (put.statusCode != 200) {
      throw ApiException(status: put.statusCode, code: 'UPLOAD_FAILED');
    }
    final id = signed['file_id']! as String;
    final done = (await authorized(
      (api, bearer) => api.post('/v1/files/$id/complete', bearer: bearer),
    ))!;
    if (done['scan_status'] != 'CLEAN') {
      throw const ApiException(status: 422, code: 'FILE_REJECTED');
    }
    return id;
  }
}
