import 'dart:math';
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:geolocator/geolocator.dart';
import 'package:image_picker/image_picker.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';

import 'models.dart';

/// Customer booking calls (API-016, API-017, API-033, API-037, API-040…047).
class BookingApi {
  BookingApi(this._controller);

  final AuthController _controller;

  Future<Json?> _call(
    Future<Json?> Function(ApiClient api, String bearer) call,
  ) => _controller.authorized(call);

  /// The first launched city; service tiles are shown before a pickup is chosen.
  String get cityId => _controller.config?.cities.firstOrNull?.id ?? '';

  Future<List<ServiceType>> serviceTypes() async {
    final j = (await _call(
      (api, b) => api.get(
        '/v1/catalog/service-types',
        bearer: b,
        query: {'city_id': cityId},
      ),
    ))!;
    return [
      for (final s in j['items']! as List<Object?>)
        ServiceType.fromJson(s! as Json),
    ];
  }

  Future<List<CargoCategory>> cargoCategories() async {
    final j = (await _call(
      (api, b) => api.get('/v1/catalog/cargo-categories', bearer: b),
    ))!;
    return [
      for (final c in j['items']! as List<Object?>)
        CargoCategory.fromJson(c! as Json),
    ];
  }

  Future<List<SavedPlace>> savedPlaces() async {
    final j = (await _call(
      (api, b) => api.get('/v1/customer/saved-places', bearer: b),
    ))!;
    return [
      for (final p in j['items']! as List<Object?>)
        SavedPlace.fromJson(p! as Json),
    ];
  }

  /// The city whose service area contains the point, or null outside every area.
  Future<String?> serviceAreaCity(double lat, double lng) async {
    final j = (await _call(
      (api, b) => api.get(
        '/v1/catalog/service-areas/check',
        bearer: b,
        query: {'lat': '$lat', 'lng': '$lng'},
      ),
    ))!;
    return j['inside'] == true ? j['city_id'] as String? : null;
  }

  Future<Quotes> quote({
    required Place pickup,
    required Place dropoff,
    required String serviceType,
    required List<ItemDraft> items,
    required int helpers,
    required int floorsPickup,
    required int floorsDropoff,
  }) async => Quotes.fromJson(
    (await _call(
      (api, b) => api.post(
        '/v1/quotes',
        bearer: b,
        body: {
          'pickup': pickup.toJson(),
          'dropoff': dropoff.toJson(),
          'service_type': serviceType,
          'items': [for (final i in items) i.toJson()],
          'helpers_count': helpers,
          'floors': {'pickup': floorsPickup, 'dropoff': floorsDropoff},
        },
      ),
    ))!,
  );

  /// API-040. The same [idempotencyKey] must be reused when the user retries.
  Future<Trip> book({
    required String quoteId,
    required String receiverName,
    required String receiverPhone,
    required String? orderReference,
    required String? description,
    required List<String> photoIds,
    required String idempotencyKey,
  }) async => Trip.fromJson(
    (await _call(
      (api, b) => api.post(
        '/v1/trips',
        bearer: b,
        headers: {'Idempotency-Key': idempotencyKey},
        body: {
          'quote_id': quoteId,
          // Digital payment needs the payment provider, which is not connected yet.
          'payment_method': 'CASH',
          'receiver': {'name': receiverName, 'phone': receiverPhone},
          if (orderReference != null && orderReference.isNotEmpty)
            'customer_order_reference': orderReference,
          'cargo': {
            if (description != null && description.isNotEmpty)
              'description': description,
            'photo_file_ids': photoIds,
            'prohibited_goods_declared': true,
          },
        },
      ),
    ))!,
  );

  Future<List<TripSummary>> trips({String? status}) async {
    final j = (await _call(
      (api, b) => api.get(
        '/v1/trips',
        bearer: b,
        query: {'limit': '50', 'status': ?status},
      ),
    ))!;
    return [
      for (final t in j['items']! as List<Object?>)
        TripSummary.fromJson(t! as Json),
    ];
  }

  Future<Trip> trip(String id) async => Trip.fromJson(
    (await _call((api, b) => api.get('/v1/trips/$id', bearer: b)))!,
  );

  Future<CancellationPreview> cancellationPreview(String id) async =>
      CancellationPreview.fromJson(
        (await _call(
          (api, b) => api.get('/v1/trips/$id/cancellation-preview', bearer: b),
        ))!,
      );

  Future<Trip> cancel(
    String id, {
    required String reason,
    required int acceptedFeeSantim,
    required String idempotencyKey,
  }) async => Trip.fromJson(
    (await _call(
      (api, b) => api.post(
        '/v1/trips/$id/cancel',
        bearer: b,
        headers: {'Idempotency-Key': idempotencyKey},
        body: {
          'reason_code': reason,
          if (acceptedFeeSantim > 0)
            'accepted_fee': {'amount': acceptedFeeSantim},
        },
      ),
    ))!,
  );

  Future<void> rate(String id, int stars, List<String> tags, String? comment) =>
      _call(
        (api, b) => api.post(
          '/v1/trips/$id/rating',
          bearer: b,
          body: {
            'stars': stars,
            'tags': tags,
            if (comment != null && comment.trim().isNotEmpty)
              'comment': comment.trim(),
          },
        ),
      );
}

final bookingApiProvider = Provider<BookingApi>(
  (ref) => BookingApi(ref.watch(authControllerProvider)),
);

/// A random UUID v4 for Idempotency-Key headers.
String newIdempotencyKey() {
  final r = Random.secure();
  final b = List<int>.generate(16, (_) => r.nextInt(256));
  b[6] = (b[6] & 0x0f) | 0x40;
  b[8] = (b[8] & 0x3f) | 0x80;
  final h = b.map((x) => x.toRadixString(16).padLeft(2, '0')).join();
  return '${h.substring(0, 8)}-${h.substring(8, 12)}-${h.substring(12, 16)}-'
      '${h.substring(16, 20)}-${h.substring(20)}';
}

enum LocationFailure { serviceOff, denied, deniedForever, unavailable }

class LocationException implements Exception {
  const LocationException(this.failure);
  final LocationFailure failure;
}

/// Where "use my current location" comes from; replaced in tests.
abstract class LocationSource {
  Future<(double, double)> current();
}

class DeviceLocationSource implements LocationSource {
  @override
  Future<(double, double)> current() async {
    if (!await Geolocator.isLocationServiceEnabled()) {
      throw const LocationException(LocationFailure.serviceOff);
    }
    var permission = await Geolocator.checkPermission();
    if (permission == LocationPermission.denied) {
      permission = await Geolocator.requestPermission();
    }
    if (permission == LocationPermission.denied) {
      throw const LocationException(LocationFailure.denied);
    }
    if (permission == LocationPermission.deniedForever) {
      throw const LocationException(LocationFailure.deniedForever);
    }
    try {
      final p = await Geolocator.getCurrentPosition(
        locationSettings: const LocationSettings(
          accuracy: LocationAccuracy.high,
          timeLimit: Duration(seconds: 20),
        ),
      );
      return (p.latitude, p.longitude);
    } on Exception {
      throw const LocationException(LocationFailure.unavailable);
    }
  }
}

/// Cargo photos (CS-08): camera or gallery, resized on the device.
abstract class PhotoPicker {
  /// Null when the customer cancels.
  Future<Uint8List?> pick({required bool camera});
}

class DevicePhotoPicker implements PhotoPicker {
  final _picker = ImagePicker();

  @override
  Future<Uint8List?> pick({required bool camera}) async {
    final file = await _picker.pickImage(
      source: camera ? ImageSource.camera : ImageSource.gallery,
      maxWidth: 1600,
      maxHeight: 1600,
      imageQuality: 80,
    );
    return file?.readAsBytes();
  }
}

final photoPickerProvider = Provider<PhotoPicker>((ref) => DevicePhotoPicker());

final uploaderProvider = Provider<FileUploader>(
  (ref) =>
      FileUploader(authorized: ref.watch(authControllerProvider).authorized),
);

final locationSourceProvider = Provider<LocationSource>(
  (ref) => DeviceLocationSource(),
);
