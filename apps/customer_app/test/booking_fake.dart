// TEST ONLY: an in-memory stand-in for the customer booking API (API-016,
// API-017, API-033, API-037, API-040…047) following the real request and
// response contracts. App code never uses it.

import 'dart:convert';
import 'dart:typed_data';

import 'package:http/http.dart' as http;
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_customer/booking/booking_api.dart';

const furnitureId = '0193a6f0-0000-7000-8000-0000000000f1';
const documentsId = '0193a6f0-0000-7000-8000-0000000000d1';
const weaponsId = '0193a6f0-0000-7000-8000-0000000000w1';
const tripId = '0193a6f0-0000-7000-8000-00000000a001';

class FakeLocation implements LocationSource {
  (double, double) point = (9.0108, 38.7613);
  LocationFailure? failure;

  @override
  Future<(double, double)> current() async {
    if (failure != null) throw LocationException(failure!);
    return point;
  }
}

class FakePhotos implements PhotoPicker {
  int picked = 0;

  @override
  Future<Uint8List?> pick({required bool camera}) async {
    picked++;
    return Uint8List.fromList([0xFF, 0xD8, 0xFF, 0xD9]);
  }
}

class FakeUploader extends FileUploader {
  FakeUploader() : super(authorized: _never);

  static Future<T> _never<T>(Future<T> Function(ApiClient, String) call) =>
      throw UnimplementedError();

  final uploaded = <String>[];

  @override
  Future<String> upload({
    required String purpose,
    required Uint8List bytes,
    DateTime? capturedAt,
  }) async {
    final id =
        '0193a6f0-0000-7000-8000-${(uploaded.length + 1).toString().padLeft(12, '0')}';
    uploaded.add('$purpose:$id');
    return id;
  }
}

class BookingFake {
  BookingFake(this.backend) {
    backend.extra = _handle;
  }

  final FakeBackend backend;
  final quotes = <Map<String, Object?>>[];
  final bookingKeys = <String>[];
  Map<String, Object?>? booked;
  Map<String, Object?>? trip;
  String? cancelKey;
  Map<String, Object?>? rating;

  http.Response _json(Object body, [int status = 200]) => http.Response(
    jsonEncode(body),
    status,
    headers: {'content-type': 'application/json; charset=utf-8'},
  );

  static Map<String, Object?> _cat(
    String id,
    String code,
    String en, {
    bool photo = false,
    bool dims = false,
    bool prohibited = false,
  }) => {
    'id': id,
    'code': code,
    'name_en': en,
    'name_am': en,
    'description_en': null,
    'description_am': null,
    'suggests_helpers': false,
    'requires_dimensions': dims,
    'requires_photo': photo,
    'is_prohibited': prohibited,
  };

  static Map<String, Object?> _money(int a) => {'amount': a, 'currency': 'ETB'};

  Map<String, Object?> _trip(String status, {bool driver = false}) => {
    'id': tripId,
    'reference': 'TL-24-000123',
    'status': status,
    'status_timeline': [
      {'status': 'SEARCHING', 'at': '2026-12-06T10:00:00Z'},
    ],
    'pickup': {
      'lat': 9.0108,
      'lng': 38.7613,
      'address_text': 'Merkato, Anwar mosque',
    },
    'dropoff': {'lat': 8.98, 'lng': 38.75, 'address_text': 'Saris, Abo church'},
    'service_type': {
      'code': 'FURNITURE',
      'name_en': 'Furniture',
      'name_am': 'የቤት እቃ',
    },
    'vehicle_category': {
      'code': 'PICKUP',
      'name_en': 'Pickup',
      'name_am': 'ፒካፕ',
    },
    'customer_order_reference': booked?['customer_order_reference'],
    'cargo': {
      'description': null,
      'total_weight_g': 60000,
      'total_pieces': 1,
      'declared_value': null,
      'items': <Object?>[],
      'photo_count': 1,
    },
    'helpers_count': 1,
    'floors': {'pickup': 0, 'dropoff': 0},
    'driver': driver
        ? {
            'id': 'd1',
            'first_name': 'Dawit',
            'rating': 4.8,
            'phone': '+251922000111',
          }
        : null,
    'vehicle': driver
        ? {
            'make': 'Toyota',
            'model': 'Hilux',
            'colour': 'White',
            'plate': 'AA 3-B12345',
          }
        : null,
    'receiver':
        booked?['receiver'] ??
        {'name': 'Abebe Kebede', 'phone': '+251911234567'},
    'delivery_code': driver ? '4821' : null,
    'payment': {
      'method': 'CASH',
      'status': 'NOT_DUE',
      'quoted_total': _money(95000),
      'final_total': null,
    },
    'cancellation': {'allowed': true, 'fee': _money(0)},
    'allowed_actions': [
      if (const {
        'SEARCHING',
        'DRIVER_ASSIGNED',
        'ARRIVED_AT_PICKUP',
      }.contains(status))
        'CANCEL',
      if (driver) 'CALL_DRIVER',
      if (status == 'COMPLETED' && rating == null) 'RATE',
    ],
    'my_rating': rating,
  };

  void setStatus(String status, {bool driver = true}) =>
      trip = _trip(status, driver: driver);

  Future<http.Response?> _handle(http.Request r) async {
    final path = r.url.path;
    final key = '${r.method} $path';
    switch (key) {
      case 'GET /v1/catalog/service-types':
        return _json({
          'city_id': FakeBackend.cityId,
          'items': [
            {
              'code': 'EXPRESS',
              'name_en': 'Express',
              'name_am': 'ፈጣን',
              'description_en': 'Documents and small parcels',
              'description_am': null,
              'default_cargo_categories': ['DOCUMENTS'],
              'size_presets': [
                {
                  'code': 'ENVELOPE',
                  'length_cm': 35,
                  'width_cm': 25,
                  'height_cm': 3,
                  'max_weight_g': 500,
                },
              ],
              'offers_helpers': false,
              'has_loading_step': false,
            },
            {
              'code': 'FURNITURE',
              'name_en': 'Furniture',
              'name_am': 'የቤት እቃ',
              'description_en': 'Sofas, beds, tables',
              'description_am': null,
              'default_cargo_categories': ['FURNITURE'],
              'size_presets': <Object?>[],
              'offers_helpers': true,
              'has_loading_step': true,
            },
          ],
        });
      case 'GET /v1/catalog/cargo-categories':
        return _json({
          'items': [
            _cat(
              furnitureId,
              'FURNITURE',
              'Furniture',
              photo: true,
              dims: true,
            ),
            _cat(documentsId, 'DOCUMENTS', 'Documents'),
            _cat(weaponsId, 'WEAPONS', 'Weapons', prohibited: true),
          ],
        });
      case 'GET /v1/customer/saved-places':
        return _json({
          'items': [
            {
              'id': 'p1',
              'label': 'Shop',
              'place_type': 'SHOP',
              'lat': 8.98,
              'lng': 38.75,
              'address_text': 'Saris, Abo church',
              'landmark_note': 'Blue gate',
            },
          ],
          'max': 20,
        });
      case 'GET /v1/catalog/service-areas/check':
        final lat = double.parse(r.url.queryParameters['lat']!);
        final inside = lat > 8.8 && lat < 9.2;
        return _json({
          'inside': inside,
          'city_id': inside ? FakeBackend.cityId : null,
          'service_area_id': null,
        });
      case 'POST /v1/quotes':
        final body = jsonDecode(r.body) as Map<String, Object?>;
        quotes.add(body);
        final helpers = body['helpers_count']! as int;
        final furniture = (body['items']! as List).any(
          (i) => (i as Map)['cargo_category_id'] == furnitureId,
        );
        return _json({
          'route': {
            'distance_m': 5400,
            'duration_s': 900,
            'polyline': null,
            'distance_source': 'ESTIMATED',
          },
          'pricing_status': 'PLACEHOLDER',
          'options': [
            {
              'vehicle_category': {
                'id': 'm',
                'code': 'MOTORCYCLE',
                'name_en': 'Motorcycle',
                'name_am': 'ሞተር',
              },
              'suitable': !furniture && helpers == 0,
              'unsuitable_reasons': [
                if (furniture) 'ITEM_TOO_LARGE',
                if (helpers > 0) 'HELPERS_EXCEED_MAX',
              ],
              if (!furniture && helpers == 0) ...{
                'quote_id': 'q-moto-${quotes.length}',
                'total': _money(15000),
                'breakdown': [
                  {
                    'code': 'BASE',
                    'label': 'Base fare',
                    'amount': _money(15000),
                  },
                ],
                'expires_at': '2030-01-01T00:00:00Z',
                'pickup_eta_s': 300,
              },
            },
            {
              'vehicle_category': {
                'id': 'p',
                'code': 'PICKUP',
                'name_en': 'Pickup',
                'name_am': 'ፒካፕ',
              },
              'suitable': true,
              'recommended': true,
              'quote_id': 'q-pickup-${quotes.length}',
              'total': _money(75000 + 20000 * helpers),
              'breakdown': [
                {'code': 'BASE', 'label': 'Base fare', 'amount': _money(75000)},
                if (helpers > 0)
                  {
                    'code': 'HELPERS',
                    'label': 'Helpers',
                    'amount': _money(20000 * helpers),
                  },
              ],
              'expires_at': '2030-01-01T00:00:00Z',
              'pickup_eta_s': 600,
            },
          ],
        });
      case 'POST /v1/trips':
        final idem = r.headers['Idempotency-Key']!;
        bookingKeys.add(idem);
        booked = jsonDecode(r.body) as Map<String, Object?>;
        trip ??= _trip('SEARCHING');
        return _json(trip!, 201);
      case 'GET /v1/trips':
        final active = r.url.queryParameters['status'] == 'active';
        final t = trip;
        final items = [
          if (t != null &&
              (!active ||
                  !const {'COMPLETED', 'CANCELLED'}.contains(t['status'])))
            {
              'id': t['id'],
              'reference': t['reference'],
              'status': t['status'],
              'vehicle_category': t['vehicle_category'],
              'pickup_address': 'Merkato, Anwar mosque',
              'dropoff_address': 'Saris, Abo church',
              'quoted_total': _money(95000),
              'customer_order_reference': t['customer_order_reference'],
              'created_at': '2026-12-06T10:00:00Z',
            },
        ];
        return _json({'items': items, 'next_cursor': null});
      case 'GET /v1/trips/$tripId':
        return _json(trip!);
      case 'GET /v1/trips/$tripId/cancellation-preview':
        return _json({
          'allowed': true,
          'scenario': 'FREE',
          'fee': _money(0),
          'fee_waived_driver_late': false,
          'free_until': null,
        });
      case 'POST /v1/trips/$tripId/cancel':
        cancelKey = r.headers['Idempotency-Key'];
        trip = {...trip!, 'status': 'CANCELLED', 'allowed_actions': <String>[]};
        return _json(trip!);
      case 'POST /v1/trips/$tripId/rating':
        rating = jsonDecode(r.body) as Map<String, Object?>;
        trip = {...trip!, 'my_rating': rating, 'allowed_actions': <String>[]};
        return _json(rating!, 201);
    }
    return null;
  }
}
