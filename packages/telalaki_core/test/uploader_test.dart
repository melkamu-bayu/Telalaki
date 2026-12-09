import 'dart:convert';
import 'dart:typed_data';

import 'package:crypto/crypto.dart';
import 'package:http/http.dart' as http;
import 'package:http/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:test/test.dart';

final _jpeg = Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xE0, 1, 2, 3, 4]);

void main() {
  test('detects the accepted file types by their first bytes', () {
    expect(contentTypeOf(_jpeg), 'image/jpeg');
    expect(
      contentTypeOf(Uint8List.fromList(utf8.encode('%PDF-1.7'))),
      'application/pdf',
    );
    expect(
      contentTypeOf(Uint8List.fromList(utf8.encode('MZ executable'))),
      isNull,
    );
  });

  group('FileUploader', () {
    late List<String> calls;
    late Map<String, Object?> requested;
    late Map<String, String> putHeaders;
    var scan = 'CLEAN';

    FileUploader uploader() {
      final client = MockClient((r) async {
        calls.add('${r.method} ${r.url}');
        if (r.url.host == 'storage.test') {
          putHeaders = r.headers;
          return http.Response('', 200);
        }
        if (r.url.path == '/v1/files/upload-url') {
          requested = jsonDecode(r.body) as Map<String, Object?>;
          return http.Response(
            jsonEncode({
              'file_id': 'f-1',
              'upload_url': 'http://storage.test/bucket/key?sig=1',
              'headers': {
                'Content-Type': 'image/jpeg',
                'x-amz-checksum-sha256': 'abc',
              },
              'expires_at': '2026-12-05T10:00:00Z',
            }),
            201,
          );
        }
        return http.Response(
          jsonEncode({'id': 'f-1', 'scan_status': scan}),
          200,
        );
      });
      final api = ApiClient(
        baseUrl: Uri.parse('http://api.test'),
        appVersion: '1.0.0',
        httpClient: client,
      );
      return FileUploader(
        authorized: <T>(call) => call(api, 'token'),
        storageClient: client,
      );
    }

    setUp(() {
      calls = [];
      scan = 'CLEAN';
    });

    test('asks for a signed URL, PUTs the bytes and completes', () async {
      final id = await uploader().upload(
        purpose: 'DRIVER_SELFIE',
        bytes: _jpeg,
      );
      expect(id, 'f-1');
      expect(calls, [
        'POST http://api.test/v1/files/upload-url',
        'PUT http://storage.test/bucket/key?sig=1',
        'POST http://api.test/v1/files/f-1/complete',
      ]);
      expect(requested['content_type'], 'image/jpeg');
      expect(requested['size_bytes'], _jpeg.length);
      expect(requested['sha256'], sha256.convert(_jpeg).toString());
      expect(putHeaders['x-amz-checksum-sha256'], 'abc');
    });

    test('refuses unknown types before contacting the server', () async {
      await expectLater(
        uploader().upload(
          purpose: 'DRIVER_SELFIE',
          bytes: Uint8List.fromList([1, 2, 3]),
        ),
        throwsA(
          isA<ApiException>().having(
            (e) => e.code,
            'code',
            'UNSUPPORTED_FILE_TYPE',
          ),
        ),
      );
      expect(calls, isEmpty);
    });

    test('reports a file the server did not accept', () async {
      scan = 'INFECTED';
      await expectLater(
        uploader().upload(purpose: 'DRIVER_SELFIE', bytes: _jpeg),
        throwsA(
          isA<ApiException>().having((e) => e.code, 'code', 'FILE_REJECTED'),
        ),
      );
    });
  });
}
