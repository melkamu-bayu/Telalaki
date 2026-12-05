// TEST ONLY: an in-memory stand-in for the driver onboarding API (API-015,
// API-021/022, API-060…071) and for object storage, following the real
// request/response contracts. App code never uses it.

import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:image/image.dart' as img;
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_driver/onboarding/capture.dart';

/// A small real JPEG, as the camera would return.
final testJpeg = Uint8List.fromList(
  img.encodeJpg(
    img.Image(width: 8, height: 8)..clear(img.ColorRgb8(90, 120, 200)),
  ),
);

class FakeCamera implements PhotoSource {
  int taken = 0;
  bool cancel = false;

  @override
  Future<Uint8List?> take({required bool selfie}) async {
    if (cancel) return null;
    taken++;
    return testJpeg;
  }
}

class OnboardingFake {
  OnboardingFake(this.backend) {
    backend.extra = _handle;
  }

  final FakeBackend backend;
  String status = 'REGISTERED';
  String? statusReason;
  bool selfie = false;
  final docs = <String, String>{}; // doc type -> status
  final docNotes = <String, (String, String?)>{}; // doc type -> rejection
  Map<String, Object?>? vehicle;
  final vehicleDocs = <String, String>{};
  final photos = <String>{};
  final uploads = <String, String>{}; // file id -> purpose
  final calls = <String>[];
  int _ids = 0;

  static const pickupDocs = ['LIBRE', 'INSURANCE', 'INSPECTION'];
  static const pickupPhotos = ['FRONT', 'BACK', 'LEFT', 'RIGHT', 'CARGO_AREA'];

  static final categories = [
    {
      'code': 'PICKUP',
      'vehicle_class': 'PICKUP',
      'cargo_space_type': 'OPEN_BED',
      'name_en': 'Pickup',
      'name_am': 'ፒክአፕ',
      'description_en': null,
      'description_am': null,
      'max_weight_kg': 1000,
      'max_volume_m3': 3.5,
      'max_length_cm': 190,
      'max_width_cm': 150,
      'max_height_cm': 150,
      'max_load_height_cm': 180,
      'max_pieces': 60,
      'max_single_item_weight_kg': 300,
      'is_weather_protected': false,
      'max_helpers': 4,
      'required_documents': pickupDocs,
      'required_photos': pickupPhotos,
      'required_licence_classes': <String>[],
      'allowed_cargo_categories': <String>[],
    },
  ]; // fmt: skip

  http.Response _json(Object? body, [int status = 200]) => http.Response(
    jsonEncode(body),
    status,
    headers: {'content-type': 'application/json; charset=utf-8'},
  );

  http.Response _problem(int status, String code, [List<Object?>? errors]) =>
      _json({
        'status': status,
        'title': code,
        'code': code,
        'errors': ?errors,
      }, status);

  /// Storage side of uploads: accepts the signed PUT.
  Future<http.Response> storage(http.Request r) async {
    calls.add('PUT storage');
    return http.Response('', 200);
  }

  Map<String, Object?> _item(
    String key,
    String status, {
    bool required = true,
  }) {
    final rejection = docNotes[key.split(':').last];
    return {
      'key': key,
      'required': required,
      'status': status,
      'rejection_code': status == 'REJECTED' ? rejection?.$1 : null,
      'rejection_note': status == 'REJECTED' ? rejection?.$2 : null,
      'expires_on': null,
    };
  }

  Map<String, Object?> checklist() {
    final identity = docs['NATIONAL_ID'] ?? docs['PASSPORT'];
    final items = [
      _item('SELFIE', selfie ? 'PROVIDED' : 'MISSING'),
      {
        ..._item('IDENTITY', identity ?? 'MISSING'),
        if (identity == 'REJECTED') ...{
          'rejection_code':
              (docNotes['NATIONAL_ID'] ?? docNotes['PASSPORT'])?.$1,
          'rejection_note':
              (docNotes['NATIONAL_ID'] ?? docNotes['PASSPORT'])?.$2,
        },
      },
      _item('DRIVING_LICENCE', docs['DRIVING_LICENCE'] ?? 'MISSING'),
      _item('VEHICLE', vehicle == null ? 'MISSING' : 'PENDING'),
      if (vehicle != null) ...[
        for (final d in pickupDocs)
          _item('VEHICLE_DOCUMENT:$d', vehicleDocs[d] ?? 'MISSING'),
        for (final p in pickupPhotos)
          _item(
            'VEHICLE_PHOTO:$p',
            photos.contains(p) ? 'PROVIDED' : 'MISSING',
          ),
      ],
      _item('TIN_CERTIFICATE', 'MISSING', required: false),
      _item('POLICE_CLEARANCE', 'MISSING', required: false),
    ];
    final complete = items.every(
      (i) =>
          i['required'] == false ||
          !{'MISSING', 'REJECTED', 'EXPIRED'}.contains(i['status']),
    );
    return {
      'status': status,
      'status_reason': statusReason,
      'vehicle_id': vehicle?['id'],
      'items': items,
      'can_submit':
          complete && (status == 'REGISTERED' || status == 'CHANGES_REQUESTED'),
    };
  }

  Map<String, Object?> _vehicleOut() => {
    ...vehicle!,
    'required_documents': pickupDocs,
    'required_photos': pickupPhotos,
    'documents': [
      for (final e in vehicleDocs.entries)
        {
          'id': 'vd-${e.key}',
          'doc_type': e.key,
          'status': e.value,
          'expires_on': null,
          'rejection_code': null,
          'rejection_note': null,
          'created_at': '2026-12-05T10:00:00Z',
        },
    ],
    'photos': [
      for (final p in photos) {'angle': p, 'file_id': 'f-$p'},
    ],
  }; // fmt: skip

  bool _usable(Object? id, String purpose) =>
      id is String && uploads.remove(id) == purpose;

  Future<http.Response?> _handle(http.Request r) async {
    final path = r.url.path;
    final route = '${r.method} $path';
    final body = r.body.isEmpty
        ? const <String, Object?>{}
        : jsonDecode(r.body) as Map<String, Object?>;
    calls.add(route);
    switch (route) {
      case 'GET /v1/driver/onboarding':
        return _json(checklist());
      case 'GET /v1/driver/profile':
        return _json({
          'user_id': 'u-1',
          'full_name': 'Selam Tesfaye',
          'date_of_birth': '1990-01-01',
          'gender': null,
          'city_id': FakeBackend.cityId,
          'emergency_contact_name': 'T',
          'emergency_contact_phone': '+251922000000',
          'status': status,
          'status_reason': statusReason,
          'created_at': '2026-12-05T10:00:00Z',
        }); // fmt: skip
      case 'PATCH /v1/driver/profile':
        if (!_usable(body['selfie_file_id'], 'DRIVER_SELFIE')) {
          return _problem(422, 'VALIDATION_ERROR');
        }
        selfie = true;
        return _json({'status': status});
      case 'GET /v1/catalog/vehicle-categories':
        return _json({
          'city_id': r.url.queryParameters['city_id'],
          'items': categories,
        });
      case 'POST /v1/files/upload-url':
        final id = 'file-${++_ids}';
        uploads[id] = body['purpose']! as String;
        return _json({
          'file_id': id,
          'upload_url': 'http://storage.test/bucket/$id?sig=1',
          'method': 'PUT',
          'headers': {'Content-Type': body['content_type']},
          'expires_at': '2026-12-05T10:10:00Z',
        }, 201);
      case 'POST /v1/driver/documents':
        final type = body['doc_type']! as String;
        if (!_usable(body['front_file_id'], 'DRIVER_DOCUMENT')) {
          return _problem(422, 'VALIDATION_ERROR');
        }
        if (body['back_file_id'] != null &&
            !_usable(body['back_file_id'], 'DRIVER_DOCUMENT')) {
          return _problem(422, 'VALIDATION_ERROR');
        }
        if (type == 'PASSPORT' || type == 'NATIONAL_ID') {
          docs
            ..remove('PASSPORT')
            ..remove('NATIONAL_ID');
        }
        docs[type] = 'PENDING';
        return _json({
          'id': 'd-$type',
          'doc_type': type,
          'status': 'PENDING',
        }, 201);
      case 'GET /v1/driver/vehicles':
        return _json({
          'items': [if (vehicle != null) _vehicleOut()],
        });
      case 'POST /v1/driver/vehicles':
        if (body['plate_number'] == 'B00001') {
          return _problem(409, 'PLATE_ALREADY_REGISTERED');
        }
        vehicle = {
          ...body,
          'id': 'v-1',
          'owner_name': body['owner_name'] ?? 'Selam Tesfaye',
          'status': 'PENDING',
          'status_reason': null,
        };
        return _json(_vehicleOut(), 201);
      case 'POST /v1/driver/application/submit':
        if (checklist()['can_submit'] != true) {
          return _problem(422, 'APPLICATION_INCOMPLETE');
        }
        status = 'PENDING_REVIEW';
        return _json(checklist());
    }
    if (r.method == 'POST' &&
        path.startsWith('/v1/files/') &&
        path.endsWith('/complete')) {
      return _json({
        'id': path.split('/')[3],
        'scan_status': 'CLEAN',
        'status': 'UPLOADED',
      });
    }
    if (r.method == 'POST' && path == '/v1/driver/vehicles/v-1/documents') {
      final type = body['doc_type']! as String;
      if (!_usable(body['file_id'], 'VEHICLE_DOCUMENT')) {
        return _problem(422, 'VALIDATION_ERROR');
      }
      if ({'INSURANCE', 'INSPECTION'}.contains(type) &&
          body['expires_on'] == null) {
        return _problem(422, 'VALIDATION_ERROR', [
          {
            'field': 'expires_on',
            'code': 'required',
            'message': 'Enter the expiry date.',
          },
        ]);
      }
      vehicleDocs[type] = 'PENDING';
      return _json(_vehicleOut(), 201);
    }
    if (r.method == 'PUT' &&
        path.startsWith('/v1/driver/vehicles/v-1/photos/')) {
      if (!_usable(body['file_id'], 'VEHICLE_PHOTO')) {
        return _problem(422, 'VALIDATION_ERROR');
      }
      photos.add(path.split('/').last);
      return _json(_vehicleOut());
    }
    return null;
  }
}
