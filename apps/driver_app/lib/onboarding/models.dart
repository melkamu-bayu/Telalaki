/// Driver onboarding data as returned by API-060…071 and API-015.
library;

import 'package:telalaki_core/telalaki_core.dart' show Json;

List<Json> _list(Object? v) => [
  for (final e in (v as List<Object?>? ?? const [])) e! as Json,
];

DateTime? _date(Object? v) => v == null ? null : DateTime.parse(v as String);

/// One line of the onboarding checklist (API-063).
class ChecklistItem {
  ChecklistItem.fromJson(Json j)
    : key = j['key']! as String,
      required = j['required']! as bool,
      status = j['status']! as String,
      rejectionCode = j['rejection_code'] as String?,
      rejectionNote = j['rejection_note'] as String?,
      expiresOn = _date(j['expires_on']);

  /// SELFIE, IDENTITY, DRIVING_LICENCE, VEHICLE, `VEHICLE_DOCUMENT:<type>`,
  /// `VEHICLE_PHOTO:<angle>`, TIN_CERTIFICATE, POLICE_CLEARANCE.
  final String key;
  final bool required;

  /// MISSING, PROVIDED, PENDING, APPROVED, REJECTED or EXPIRED.
  final String status;
  final String? rejectionCode;
  final String? rejectionNote;
  final DateTime? expiresOn;

  bool get done =>
      status != 'MISSING' && status != 'REJECTED' && status != 'EXPIRED';
  bool get needsFix => status == 'REJECTED' || status == 'EXPIRED';
}

class Checklist {
  Checklist.fromJson(Json j)
    : status = j['status']! as String,
      statusReason = j['status_reason'] as String?,
      vehicleId = j['vehicle_id'] as String?,
      items = [for (final i in _list(j['items'])) ChecklistItem.fromJson(i)],
      canSubmit = j['can_submit']! as bool;

  /// Driver status: REGISTERED, PENDING_REVIEW, CHANGES_REQUESTED, ACTIVE,
  /// SUSPENDED, REJECTED or DEACTIVATED.
  final String status;
  final String? statusReason;
  final String? vehicleId;
  final List<ChecklistItem> items;
  final bool canSubmit;

  bool get editable => status == 'REGISTERED' || status == 'CHANGES_REQUESTED';

  ChecklistItem? item(String key) {
    for (final i in items) {
      if (i.key == key) return i;
    }
    return null;
  }

  /// Items of one onboarding step (DS-06…09), by key prefix.
  List<ChecklistItem> step(OnboardingStep step) => [
    for (final i in items)
      if (step.covers(i.key)) i,
  ];
}

/// The editable steps of the hub (DS-05).
enum OnboardingStep {
  selfie,
  identity,
  vehicle,
  vehicleFiles;

  bool covers(String key) => switch (this) {
    selfie => key == 'SELFIE',
    identity => key == 'IDENTITY' || key == 'DRIVING_LICENCE',
    vehicle => key == 'VEHICLE',
    vehicleFiles =>
      key.startsWith('VEHICLE_DOCUMENT:') || key.startsWith('VEHICLE_PHOTO:'),
  };
}

/// A vehicle category offered in the driver's city (API-015).
class VehicleCategory {
  VehicleCategory.fromJson(Json j)
    : code = j['code']! as String,
      vehicleClass = j['vehicle_class']! as String,
      cargoSpaceType = j['cargo_space_type']! as String,
      nameEn = j['name_en']! as String,
      nameAm = j['name_am']! as String,
      maxWeightKg = j['max_weight_kg']! as int,
      maxLengthCm = j['max_length_cm']! as int,
      maxWidthCm = j['max_width_cm']! as int,
      maxHeightCm = j['max_height_cm']! as int,
      maxLoadHeightCm = j['max_load_height_cm'] as int?,
      requiredDocuments = [
        for (final d in j['required_documents']! as List<Object?>) d! as String,
      ],
      requiredPhotos = [
        for (final p in j['required_photos']! as List<Object?>) p! as String,
      ];

  final String code;
  final String vehicleClass;
  final String cargoSpaceType;
  final String nameEn;
  final String nameAm;
  final int maxWeightKg;
  final int maxLengthCm;
  final int maxWidthCm;
  final int maxHeightCm;
  final int? maxLoadHeightCm;
  final List<String> requiredDocuments;
  final List<String> requiredPhotos;

  String name(String language) => language == 'am' ? nameAm : nameEn;

  /// Open beds are measured to the safe load height (fit rule F4).
  int get heightLimitCm => maxLoadHeightCm ?? maxHeightCm;
}

class VehicleDocument {
  VehicleDocument.fromJson(Json j)
    : docType = j['doc_type']! as String,
      status = j['status']! as String,
      expiresOn = _date(j['expires_on']),
      rejectionCode = j['rejection_code'] as String?,
      rejectionNote = j['rejection_note'] as String?;

  final String docType;
  final String status;
  final DateTime? expiresOn;
  final String? rejectionCode;
  final String? rejectionNote;
}

/// The driver's vehicle (API-066…070).
class Vehicle {
  Vehicle.fromJson(Json j)
    : id = j['id']! as String,
      categoryCode = j['category_code']! as String,
      make = j['make']! as String,
      model = j['model']! as String,
      year = j['year'] as int?,
      colour = j['colour']! as String,
      plateRegion = j['plate_region']! as String,
      plateCode = j['plate_code']! as String,
      plateNumber = j['plate_number']! as String,
      ownerIsDriver = j['owner_is_driver']! as bool,
      ownerName = j['owner_name']! as String,
      capacityKg = j['capacity_kg']! as int,
      cargoLengthCm = j['cargo_length_cm']! as int,
      cargoWidthCm = j['cargo_width_cm']! as int,
      cargoHeightCm = j['cargo_height_cm']! as int,
      hasWeatherCover = j['has_weather_cover']! as bool,
      status = j['status']! as String,
      requiredDocuments = [
        for (final d in j['required_documents']! as List<Object?>) d! as String,
      ],
      requiredPhotos = [
        for (final p in j['required_photos']! as List<Object?>) p! as String,
      ],
      documents = [
        for (final d in _list(j['documents'])) VehicleDocument.fromJson(d),
      ],
      photoAngles = {for (final p in _list(j['photos'])) p['angle']! as String};

  final String id;
  final String categoryCode;
  final String make;
  final String model;
  final int? year;
  final String colour;
  final String plateRegion;
  final String plateCode;
  final String plateNumber;
  final bool ownerIsDriver;
  final String ownerName;
  final int capacityKg;
  final int cargoLengthCm;
  final int cargoWidthCm;
  final int cargoHeightCm;
  final bool hasWeatherCover;
  final String status;
  final List<String> requiredDocuments;
  final List<String> requiredPhotos;
  final List<VehicleDocument> documents;
  final Set<String> photoAngles;

  bool get editable => status == 'PENDING' || status == 'REJECTED';

  VehicleDocument? document(String type) {
    for (final d in documents) {
      if (d.docType == type) return d;
    }
    return null;
  }
}

/// Insurance and inspection need an expiry date (DS-09).
const expiryRequired = {'INSURANCE', 'INSPECTION'};
