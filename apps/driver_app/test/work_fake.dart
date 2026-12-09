// TEST ONLY: an in-memory stand-in for the driver work API (API-072…085,
// API-090, API-110) following the real request and response contracts and
// the backend's event rules (bookings/progress.py). App code never uses it.

import 'dart:async';
import 'dart:convert';
import 'dart:math';

import 'package:http/http.dart' as http;
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_driver/work/location.dart';
import 'package:telalaki_driver/work/work_api.dart';

const offerId = '0193a6f0-0000-7000-8000-00000000f001';
const jobId = '0193a6f0-0000-7000-8000-00000000a001';
const pickupAt = (9.0108, 38.7613);
const dropoffAt = (8.9806, 38.7578);

/// The events a status allows (DRIVER_EVENTS in the backend).
const driverEvents = {
  'DRIVER_ASSIGNED': ['ARRIVED_AT_PICKUP', 'DRIVER_CANCEL'],
  'ARRIVED_AT_PICKUP': ['START_LOADING', 'DRIVER_CANCEL', 'CUSTOMER_NO_SHOW'],
  'LOADING': ['PICKED_UP'],
  'IN_TRANSIT': ['ARRIVED_AT_DROPOFF', 'CANNOT_DELIVER'],
  'ARRIVED_AT_DROPOFF': ['DELIVERED', 'CANNOT_DELIVER'],
};

const _target = {
  'ARRIVED_AT_PICKUP': 'ARRIVED_AT_PICKUP',
  'START_LOADING': 'LOADING',
  'PICKED_UP': 'IN_TRANSIT',
  'ARRIVED_AT_DROPOFF': 'ARRIVED_AT_DROPOFF',
  'DELIVERED': 'DELIVERED',
  'CANNOT_DELIVER': 'DELIVERY_FAILED',
  'DRIVER_CANCEL': 'SEARCHING',
  'CUSTOMER_NO_SHOW': 'CANCELLED',
};

class FakeGps implements FixSource {
  (double, double) at = (9.02, 38.75);
  double accuracy = 8;
  FixFailure? failure;
  int fixes = 0;

  @override
  Future<void> ensurePermission() async {
    final f = failure;
    if (f == FixFailure.denied || f == FixFailure.serviceOff) {
      throw FixException(f!);
    }
  }

  @override
  Future<Fix> current() async {
    if (failure != null) throw FixException(failure!);
    fixes++;
    return Fix(
      lat: at.$1,
      lng: at.$2,
      at: DateTime.now(),
      accuracyM: accuracy,
      headingDeg: 90,
      speedMps: 4,
    );
  }
}

class FakeDialer implements Dialer {
  final called = <String>[];

  @override
  Future<bool> call(String phone) async {
    called.add(phone);
    return true;
  }
}

double _metres((double, double) a, (double, double) b) {
  const r = 6371000.0;
  double rad(double d) => d * pi / 180;
  final dLat = rad(b.$1 - a.$1), dLng = rad(b.$2 - a.$2);
  final h =
      pow(sin(dLat / 2), 2) +
      cos(rad(a.$1)) * cos(rad(b.$1)) * pow(sin(dLng / 2), 2);
  return 2 * r * asin(sqrt(h));
}

class WorkFake {
  WorkFake(this.backend) {
    final previous = backend.extra;
    backend.extra = (r) async => await _handle(r) ?? await previous?.call(r);
  }

  final FakeBackend backend;

  /// No network: every request fails before reaching the server.
  bool down = false;

  /// The next event is applied, but its answer is lost on the way back.
  bool loseNextReply = false;

  bool online = false;
  List<String> ineligible = const [];
  bool offered = false;
  String? status; // the job's status once accepted
  bool cash = true;
  bool cashOpen = false;
  bool canRate = false;
  Map<String, Object?>? rating;
  int codeAttempts = 0;
  final pings = <Map<String, Object?>>[];
  int batches = 0;
  final events = <Map<String, Object?>>[];
  final eventIds = <String>{};
  final acceptKeys = <String>[];
  final declines = <String?>[];
  final cashReports = <Map<String, Object?>>[];

  http.Response _json(Object? body, [int status = 200]) => http.Response(
    body == null ? '' : jsonEncode(body),
    status,
    headers: {'content-type': 'application/json; charset=utf-8'},
  );

  http.Response _problem(int status, String code, [Map<String, Object?>? x]) =>
      _json({'status': status, 'title': code, 'code': code, ...?x}, status);

  static Map<String, Object?> _money(int a) => {'amount': a, 'currency': 'ETB'};

  Map<String, Object?> get offer => {
    'id': offerId,
    'trip_id': jobId,
    'expires_at': DateTime.now()
        .add(const Duration(seconds: 25))
        .toUtc()
        .toIso8601String(),
    'pickup_area': 'Merkato',
    'dropoff_area': 'Saris',
    'pickup_distance_m': 1800,
    'pickup_eta_s': 420,
    'trip_distance_m': 5400,
    'service_type': 'FURNITURE',
    'items': {
      'pieces': 1,
      'total_weight_g': 60000,
      'largest_item_cm': [180, 85, 80],
      'heaviest_piece_g': 60000,
      'handling': ['TWO_PERSON_LIFT'],
    },
    'helpers_count': 1,
    'customer_order_reference': 'SHOP-77',
    'payment_method': cash ? 'CASH' : 'DIGITAL',
    'fare': _money(95000),
    'driver_earning': _money(80750),
    'is_category_upgrade': false,
  };

  Map<String, Object?> get job => {
    'id': jobId,
    'reference': 'TL-24-000123',
    'status': status,
    'pickup': {
      'lat': pickupAt.$1,
      'lng': pickupAt.$2,
      'address_text': 'Merkato, Anwar mosque',
      'landmark_note': 'Blue gate',
    },
    'dropoff': {
      'lat': dropoffAt.$1,
      'lng': dropoffAt.$2,
      'address_text': 'Saris, Abo church',
      'landmark_note': null,
    },
    'customer': {'first_name': 'Abebe', 'phone': '+251911234567'},
    'receiver': {'name': 'Mulu Alemu', 'phone': '+251922000111'},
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
    'customer_order_reference': 'SHOP-77',
    'cargo': {
      'description': 'Living-room furniture',
      'total_weight_g': 60000,
      'total_pieces': 1,
      'declared_value': null,
      'items': [
        {
          'line_no': 1,
          'category': {
            'code': 'FURNITURE',
            'name_en': 'Furniture',
            'name_am': 'የቤት እቃ',
          },
          'description': '3-seat sofa',
          'quantity': 1,
          'weight_per_piece_g': 60000,
          'size_preset': null,
          'dimensions_cm': [180, 85, 80],
          'handling': ['TWO_PERSON_LIFT'],
        },
      ],
      'photo_count': 1,
    },
    'helpers_count': 1,
    'floors': {'pickup': 0, 'dropoff': 3},
    'payment_method': cash ? 'CASH' : 'DIGITAL',
    'quoted_total': _money(95000),
    'driver_earning': _money(80750),
    'status_timeline': [
      {'status': 'DRIVER_ASSIGNED', 'at': '2026-12-06T10:00:00Z'},
      for (final e in events)
        if (e['type'] == 'ARRIVED_AT_PICKUP')
          {'status': 'ARRIVED_AT_PICKUP', 'at': '2026-12-06T10:10:00Z'},
    ],
    'allowed_events': driverEvents[status] ?? <String>[],
    'cash_to_collect': cashOpen ? _money(95000) : null,
    'can_rate': canRate && rating == null,
    'my_rating': rating,
  };

  bool get _onJob =>
      status != null &&
      !const {
        'COMPLETED',
        'CANCELLED',
        'SEARCHING',
        'DELIVERY_FAILED',
      }.contains(status) &&
      !(status == 'DELIVERED' && !cashOpen && !canRate);

  http.Response? _event(Map<String, Object?> body) {
    final type = body['type']! as String;
    final id = body['event_id']! as String;
    if (eventIds.contains(id)) return _json(job); // replay: applied once
    if (!(driverEvents[status] ?? const []).contains(type)) {
      return _problem(409, 'INVALID_STATE_TRANSITION');
    }
    final loc = body['location']! as Map<String, Object?>;
    final here = (
      (loc['lat']! as num).toDouble(),
      (loc['lng']! as num).toDouble(),
    );
    final p = body['payload']! as Map<String, Object?>;
    final photos = (p['photo_file_ids'] as List?) ?? const [];
    if (type == 'ARRIVED_AT_PICKUP' || type == 'ARRIVED_AT_DROPOFF') {
      final stop = type == 'ARRIVED_AT_PICKUP' ? pickupAt : dropoffAt;
      final d = _metres(here, stop).round();
      final accuracy = (loc['accuracy_m'] as num?)?.toDouble();
      final poor = accuracy == null || accuracy > 100;
      if (d > 300 && !(poor && p['geofence_override_reason'] != null)) {
        return _problem(422, 'GEOFENCE_VIOLATION', {
          'distance_m': d,
          'limit_m': 300,
        });
      }
    }
    if ((type == 'PICKED_UP' ||
            type == 'DELIVERED' ||
            type == 'CANNOT_DELIVER') &&
        photos.isEmpty) {
      return _problem(422, 'PHOTO_REQUIRED');
    }
    if (type == 'DELIVERED') {
      if (p['delivery_code'] != '4821') {
        codeAttempts++;
        return _problem(422, 'DELIVERY_CODE_INVALID', {
          'attempts_left': 5 - codeAttempts,
        });
      }
      if (p['receiver_name'] == null) return _problem(422, 'VALIDATION_ERROR');
      cashOpen = cash;
      canRate = true;
    }
    if (type == 'CUSTOMER_NO_SHOW' &&
        ((p['call_attempts'] as List?)?.length ?? 0) < 2) {
      return _problem(422, 'CALLS_REQUIRED');
    }
    if ((type == 'DRIVER_CANCEL' || type == 'CANNOT_DELIVER') &&
        p['reason_code'] == null) {
      return _problem(422, 'VALIDATION_ERROR');
    }
    eventIds.add(id);
    events.add(body);
    status = _target[type];
    if (loseNextReply) {
      loseNextReply = false;
      throw http.ClientException('connection reset');
    }
    return _json(job);
  }

  Future<http.Response?> _handle(http.Request r) async {
    if (down) throw http.ClientException('network down', r.url);
    final path = r.url.path;
    final body = r.body.isEmpty
        ? const <String, Object?>{}
        : jsonDecode(r.body) as Map<String, Object?>;
    switch ('${r.method} $path') {
      case 'POST /v1/driver/availability':
        final want = body['online']! as bool;
        if (want && ineligible.isNotEmpty) {
          return _problem(403, 'DRIVER_NOT_ELIGIBLE', {
            'errors': [
              for (final c in ineligible)
                {'field': 'online', 'code': c, 'message': c},
            ],
          });
        }
        online = want;
        return _json({'online': online});
      case 'POST /v1/driver/locations':
        batches++;
        pings.addAll([
          for (final p in body['points']! as List) p as Map<String, Object?>,
        ]);
        return _json({
          'accepted': (body['points']! as List).length,
          'received_at': DateTime.now().toUtc().toIso8601String(),
        }, 202);
      case 'GET /v1/driver/offers/current':
        return offered && online ? _json(offer) : _json(null, 204);
      case 'POST /v1/driver/offers/$offerId/accept':
        if (!offered) return _problem(409, 'OFFER_NO_LONGER_AVAILABLE');
        acceptKeys.add(r.headers['Idempotency-Key']!);
        offered = false;
        status = 'DRIVER_ASSIGNED';
        return _json(job);
      case 'POST /v1/driver/offers/$offerId/decline':
        declines.add(body['reason'] as String?);
        offered = false;
        return _json(null, 204);
      case 'GET /v1/driver/trips/active':
        return _onJob ? _json(job) : _json(null, 204);
      case 'GET /v1/driver/trips/$jobId':
        return _json(job);
      case 'POST /v1/driver/trips/$jobId/events':
        return _event(body);
      case 'POST /v1/driver/trips/$jobId/cash-confirmation':
        cashReports.add({...body, 'key': r.headers['Idempotency-Key']});
        final amount = ((body['amount']! as Map)['amount']! as num).toInt();
        if (amount != 95000) {
          return _json({
            'status': 'UNDER_REVIEW',
            'expected': _money(95000),
            'reported': _money(amount),
          }, 202);
        }
        cashOpen = false;
        status = 'COMPLETED';
        return _json(job);
      case 'POST /v1/driver/trips/$jobId/rating':
        rating = {
          'stars': body['stars'],
          'tags': body['tags'],
          'comment': null,
        };
        return _json(rating, 201);
    }
    return null;
  }
}

/// Continuous positions under the test's control (the foreground service).
class FakeTracker implements LocationTracker {
  StreamController<Fix>? controller;
  TrackingNotice? notice;
  int stops = 0;

  int starts = 0;

  @override
  Stream<Fix> start(TrackingNotice notice) {
    this.notice = notice;
    starts++;
    return (controller = StreamController<Fix>()).stream;
  }

  /// Like Android refusing the location service from the background.
  void refuse() =>
      controller!.addError(const FixException(FixFailure.unavailable));

  @override
  Future<void> stop() async {
    stops++;
    await controller?.close();
    controller = null;
  }

  void emit(double lat, double lng) => controller!.add(
    Fix(lat: lat, lng: lng, at: DateTime.now(), accuracyM: 8),
  );
}

class FakeNotificationPermission implements NotificationPermission {
  bool grant = true;
  int asked = 0;
  @override
  Future<bool> request() async {
    asked++;
    return grant;
  }
}
