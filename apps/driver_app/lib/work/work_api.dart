import 'dart:math';
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:geolocator/geolocator.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:url_launcher/url_launcher.dart';

import '../onboarding/onboarding_api.dart';

int _int(Object? v) => (v! as num).toInt();
int _money(Object? v) => _int((v! as Json)['amount']);

/// A job offer (API-074, FR-DRV-07): areas only, no address or contact yet.
class Offer {
  Offer.fromJson(Json j)
    : id = j['id']! as String,
      expiresAt = DateTime.parse(j['expires_at']! as String),
      pickupArea = j['pickup_area']! as String,
      dropoffArea = j['dropoff_area']! as String,
      pickupDistanceM = _int(j['pickup_distance_m']),
      tripDistanceM = _int(j['trip_distance_m']),
      serviceType = j['service_type']! as String,
      pieces = _int((j['items']! as Json)['pieces']),
      weightG = _int((j['items']! as Json)['total_weight_g']),
      largestCm = [
        for (final v in (j['items']! as Json)['largest_item_cm']! as List)
          _int(v),
      ],
      handling = [
        for (final v in (j['items']! as Json)['handling']! as List) v as String,
      ],
      helpers = _int(j['helpers_count']),
      orderReference = j['customer_order_reference'] as String?,
      paymentMethod = j['payment_method']! as String,
      fareSantim = _money(j['fare']),
      earningSantim = _money(j['driver_earning']),
      upgrade = j['is_category_upgrade'] == true;

  final String id;
  final DateTime expiresAt;
  final String pickupArea, dropoffArea, serviceType, paymentMethod;
  final int pickupDistanceM, tripDistanceM, pieces, weightG, helpers;
  final List<int> largestCm;
  final List<String> handling;
  final String? orderReference;
  final int fareSantim, earningSantim;
  final bool upgrade;
}

class JobPlace {
  JobPlace.fromJson(Json j)
    : lat = (j['lat']! as num).toDouble(),
      lng = (j['lng']! as num).toDouble(),
      address = j['address_text']! as String,
      landmark = j['landmark_note'] as String?;

  final double lat, lng;
  final String address;
  final String? landmark;
}

class JobItem {
  JobItem.fromJson(Json j)
    : description = j['description']! as String,
      quantity = _int(j['quantity']),
      weightG = _int(j['weight_per_piece_g']),
      dimensionsCm = (j['dimensions_cm'] as List?)?.map(_int).toList(),
      handling = [for (final h in j['handling']! as List) h as String];

  final String description;
  final int quantity, weightG;
  final List<int>? dimensionsCm;
  final List<String> handling;
}

/// The driver's view of an accepted trip (API-077/078, FR-DRV-09).
class Job {
  Job.fromJson(Json j)
    : id = j['id']! as String,
      reference = j['reference']! as String,
      status = j['status']! as String,
      pickup = JobPlace.fromJson(j['pickup']! as Json),
      dropoff = JobPlace.fromJson(j['dropoff']! as Json),
      customerName = (j['customer']! as Json)['first_name']! as String,
      customerPhone = (j['customer']! as Json)['phone']! as String,
      receiverName = (j['receiver']! as Json)['name']! as String,
      receiverPhone = (j['receiver']! as Json)['phone']! as String,
      orderReference = j['customer_order_reference'] as String?,
      cargoNote = (j['cargo']! as Json)['description'] as String?,
      items = [
        for (final i in (j['cargo']! as Json)['items']! as List)
          JobItem.fromJson(i as Json),
      ],
      helpers = _int(j['helpers_count']),
      floorsPickup = _int((j['floors']! as Json)['pickup']),
      floorsDropoff = _int((j['floors']! as Json)['dropoff']),
      paymentMethod = j['payment_method']! as String,
      quotedSantim = _money(j['quoted_total']),
      earningSantim = _money(j['driver_earning']),
      allowedEvents = [
        for (final e in j['allowed_events']! as List) e as String,
      ],
      cashSantim = j['cash_to_collect'] == null
          ? null
          : _money(j['cash_to_collect']),
      canRate = j['can_rate'] == true,
      myStars = (j['my_rating'] as Json?)?['stars'] as int?,
      arrivedPickupAt = [
        for (final t in j['status_timeline']! as List)
          if ((t as Json)['status'] == 'ARRIVED_AT_PICKUP')
            DateTime.parse(t['at']! as String),
      ].firstOrNull;

  final String id, reference, status;
  final JobPlace pickup, dropoff;
  final String customerName, customerPhone, receiverName, receiverPhone;
  final String? orderReference, cargoNote;
  final List<JobItem> items;
  final int helpers, floorsPickup, floorsDropoff;
  final String paymentMethod;
  final int quotedSantim, earningSantim;
  final List<String> allowedEvents;
  final int? cashSantim;
  final bool canRate;
  final int? myStars;
  final DateTime? arrivedPickupAt;

  /// Before pickup the driver heads to the customer; afterwards to the receiver.
  bool get beforePickup => const {
    'DRIVER_ASSIGNED',
    'ARRIVED_AT_PICKUP',
    'LOADING',
  }.contains(status);
}

/// One GPS fix.
class Fix {
  const Fix({
    required this.lat,
    required this.lng,
    required this.at,
    this.accuracyM,
    this.headingDeg,
    this.speedMps,
    this.mock = false,
  });

  final double lat, lng;
  final DateTime at;
  final double? accuracyM, headingDeg, speedMps;
  final bool mock;

  Json toPoint() => {
    'lat': lat,
    'lng': lng,
    'recorded_at': at.toUtc().toIso8601String(),
    'accuracy_m': ?accuracyM,
    if (headingDeg != null && headingDeg! >= 0)
      'heading_deg': headingDeg!.round() % 360,
    if (speedMps != null && speedMps! >= 0) 'speed_mps': min(speedMps!, 100.0),
    'is_mock': mock,
  };

  Json toEventLocation() => {'lat': lat, 'lng': lng, 'accuracy_m': ?accuracyM};
}

enum FixFailure { serviceOff, denied, unavailable }

class FixException implements Exception {
  const FixException(this.failure);
  final FixFailure failure;
}

abstract class FixSource {
  /// Location on and permission granted (asking if needed), without waiting for a fix.
  Future<void> ensurePermission();
  Future<Fix> current();
}

/// The phone's GPS, asking for permission when needed (foreground only).
class DeviceFixSource implements FixSource {
  @override
  Future<void> ensurePermission() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      throw const FixException(FixFailure.serviceOff);
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied ||
        permission == LocationPermission.deniedForever) {
      throw const FixException(FixFailure.denied);
    }
  }

  @override
  Future<Fix> current() async {
    await ensurePermission();
    try {
      final p = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 15),
        ),
      );
      return Fix(
        lat: p.latitude,
        lng: p.longitude,
        at: p.timestamp,
        accuracyM: p.accuracy,
        headingDeg: p.heading,
        speedMps: p.speed,
        mock: p.isMocked,
      );
    } on Exception {
      throw const FixException(FixFailure.unavailable);
    }
  }
}

/// Opens the phone's dialler; returns whether it opened.
abstract class Dialer {
  Future<bool> call(String phone);
}

class DeviceDialer implements Dialer {
  @override
  Future<bool> call(String phone) => launchUrl(Uri(scheme: 'tel', path: phone));
}

final fixSourceProvider = Provider<FixSource>((ref) => DeviceFixSource());
final dialerProvider = Provider<Dialer>((ref) => DeviceDialer());

/// A random version-4 UUID for Idempotency-Key and event ids.
String newUuid() {
  final r = Random.secure();
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  final h = b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-'
      '${h.substring(16, 20)}-${h.substring(20)}';
}

/// Driver work calls (API-072…085, API-090, API-110).
class WorkApi {
  WorkApi(this._controller, this._uploader);

  final AuthController _controller;
  final FileUploader _uploader;

  Future<Json?> _call(Future<Json?> Function(ApiClient api, String b) c) =>
      _controller.authorized(c);

  Future<bool> setOnline(bool online) async =>
      (await _call(
            (api, b) => api.post(
              '/v1/driver/availability',
              bearer: b,
              body: {'online': online},
            ),
          ))!['online']!
          as bool;

  Future<void> sendLocations(List<Fix> fixes) => _call(
    (api, b) => api.post(
      '/v1/driver/locations',
      bearer: b,
      body: {
        'points': [for (final f in fixes) f.toPoint()],
      },
    ),
  );

  Future<Offer?> currentOffer() async {
    final j = await _call(
      (api, b) => api.get('/v1/driver/offers/current', bearer: b),
    );
    return j == null ? null : Offer.fromJson(j);
  }

  /// Statuses in which the server keeps the driver on the trip
  /// (`drivers.current_trip_id`); the job is kept on the phone only then.
  static const openStatuses = {
    'DRIVER_ASSIGNED',
    'ARRIVED_AT_PICKUP',
    'LOADING',
    'IN_TRANSIT',
    'ARRIVED_AT_DROPOFF',
    'DELIVERY_FAILED',
  };

  static const _jobCache = 'driver_active_job';

  /// Keeps the latest copy of the driver's job for starting offline, and drops
  /// it once the job is over.
  Future<Job> _keep(Json j) async {
    await _controller.store.writeCache(
      _jobCache,
      openStatuses.contains(j['status']) ? j : null,
    );
    return Job.fromJson(j);
  }

  /// Whether a job the driver is on was last seen on this phone (no network
  /// needed).
  Future<bool> hasOpenJob() async =>
      await _controller.store.readCache(_jobCache) != null;

  Future<Job> accept(String offerId, String key) async => _keep(
    (await _call(
      (api, b) => api.post(
        '/v1/driver/offers/$offerId/accept',
        bearer: b,
        headers: {'Idempotency-Key': key},
      ),
    ))!,
  );

  Future<void> decline(String offerId, String? reason) => _call(
    (api, b) => api.post(
      '/v1/driver/offers/$offerId/decline',
      bearer: b,
      body: {'reason': ?reason},
    ),
  );

  /// Without a network, the job last loaded, so a driver who restarts the app
  /// offline gets back to it (saved steps are sent when the network returns).
  Future<Job?> activeJob() async {
    final j = await _controller.store.cached(
      _jobCache,
      () => _call((api, b) => api.get('/v1/driver/trips/active', bearer: b)),
    );
    return j == null ? null : Job.fromJson(j);
  }

  Future<Job> job(String id) async => _keep(
    (await _call((api, b) => api.get('/v1/driver/trips/$id', bearer: b)))!,
  );

  /// API-080. [eventId] is kept by the caller across retries of the same
  /// action, so a resent event is applied once.
  Future<Job> event(
    String tripId, {
    required String eventId,
    required String type,
    required DateTime clientTime,
    required Json location,
    Json payload = const {},
  }) async => _keep(
    (await _call(
      (api, b) => api.post(
        '/v1/driver/trips/$tripId/events',
        bearer: b,
        body: {
          'event_id': eventId,
          'type': type,
          'client_time': clientTime.toUtc().toIso8601String(),
          'location': location,
          'payload': payload,
        },
      ),
    ))!,
  );

  /// The full amount completes the trip (returns the job); another amount
  /// goes to support (returns null).
  Future<Job?> confirmCash(
    String tripId,
    int santim,
    String? note,
    String key,
  ) async {
    final j = (await _call(
      (api, b) => api.post(
        '/v1/driver/trips/$tripId/cash-confirmation',
        bearer: b,
        headers: {'Idempotency-Key': key},
        body: {
          'amount': {'amount': santim, 'currency': 'ETB'},
          'note': ?note,
        },
      ),
    ))!;
    if (j['status'] == 'UNDER_REVIEW') return null;
    return _keep(j);
  }

  Future<void> rate(String tripId, int stars, List<String> tags) => _call(
    (api, b) => api.post(
      '/v1/driver/trips/$tripId/rating',
      bearer: b,
      body: {'stars': stars, 'tags': tags},
    ),
  );

  Future<String> upload(String purpose, Uint8List bytes) => _uploader.upload(
    purpose: purpose,
    bytes: bytes,
    capturedAt: DateTime.now(),
  );
}

final workApiProvider = Provider<WorkApi>((ref) {
  final controller = ref.watch(authControllerProvider);
  return WorkApi(controller, ref.watch(uploaderProvider)(controller));
});
