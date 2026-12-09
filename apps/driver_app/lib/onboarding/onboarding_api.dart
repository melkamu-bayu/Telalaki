import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';

import 'models.dart';

/// Driver onboarding calls (API-060…071, API-015, API-021/022).
class OnboardingApi {
  OnboardingApi(this._controller, this._uploader);

  final AuthController _controller;
  final FileUploader _uploader;

  Future<Json?> _call(
    Future<Json?> Function(ApiClient api, String bearer) call,
  ) => _controller.authorized(call);

  /// Without a network, the last checklist loaded (the app can start offline).
  Future<Checklist> checklist() async => Checklist.fromJson(
    (await _controller.store.cached(
      'driver_checklist',
      () => _call((api, b) => api.get('/v1/driver/onboarding', bearer: b)),
    ))!,
  );

  Future<String> cityId() async =>
      (await _call(
            (api, b) => api.get('/v1/driver/profile', bearer: b),
          ))!['city_id']!
          as String;

  Future<List<VehicleCategory>> categories(String cityId) async {
    final json = (await _call(
      (api, b) => api.get(
        '/v1/catalog/vehicle-categories',
        bearer: b,
        query: {'city_id': cityId},
      ),
    ))!;
    return [
      for (final c in json['items']! as List<Object?>)
        VehicleCategory.fromJson(c! as Json),
    ];
  }

  Future<Vehicle?> vehicle() async {
    final json = (await _call(
      (api, b) => api.get('/v1/driver/vehicles', bearer: b),
    ))!;
    final items = json['items']! as List<Object?>;
    return items.isEmpty ? null : Vehicle.fromJson(items.first! as Json);
  }

  /// Uploads a photo or scan and returns its file id once it is clean.
  Future<String> upload(String purpose, Uint8List bytes) => _uploader.upload(
    purpose: purpose,
    bytes: bytes,
    capturedAt: DateTime.now(),
  );

  Future<void> setSelfie(String fileId) => _call(
    (api, b) => api.patch(
      '/v1/driver/profile',
      bearer: b,
      body: {'selfie_file_id': fileId},
    ),
  );

  Future<void> addDocument(Json body) => _call(
    (api, b) => api.post('/v1/driver/documents', bearer: b, body: body),
  );

  Future<Vehicle> saveVehicle(String? id, Json body) async => Vehicle.fromJson(
    (await _call(
      (api, b) => id == null
          ? api.post('/v1/driver/vehicles', bearer: b, body: body)
          : api.patch('/v1/driver/vehicles/$id', bearer: b, body: body),
    ))!,
  );

  Future<Vehicle> addVehicleDocument(String vehicleId, Json body) async =>
      Vehicle.fromJson(
        (await _call(
          (api, b) => api.post(
            '/v1/driver/vehicles/$vehicleId/documents',
            bearer: b,
            body: body,
          ),
        ))!,
      );

  Future<Vehicle> putPhoto(
    String vehicleId,
    String angle,
    String fileId,
  ) async => Vehicle.fromJson(
    (await _call(
      (api, b) => api.put(
        '/v1/driver/vehicles/$vehicleId/photos/$angle',
        bearer: b,
        body: {'file_id': fileId},
      ),
    ))!,
  );

  Future<Checklist> submit() async => Checklist.fromJson(
    (await _call(
      (api, b) => api.post('/v1/driver/application/submit', bearer: b),
    ))!,
  );
}

/// Builds the uploader; tests swap in one wired to a fake storage.
final uploaderProvider = Provider<FileUploader Function(AuthController)>(
  (ref) =>
      (controller) => FileUploader(authorized: controller.authorized),
);

final onboardingApiProvider = Provider<OnboardingApi>((ref) {
  final controller = ref.watch(authControllerProvider);
  return OnboardingApi(controller, ref.watch(uploaderProvider)(controller));
});
