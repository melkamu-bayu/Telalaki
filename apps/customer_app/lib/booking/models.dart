import 'package:intl/intl.dart';
import 'package:telalaki_core/telalaki_core.dart';

/// Shapes of the customer booking API (DOC-10 API-016, API-031, API-037,
/// API-040…047). Only the fields the app shows or sends.

String formatEtb(int santim) {
  final birr = NumberFormat('#,##0.00', 'en').format(santim / 100);
  return '$birr ETB';
}

/// Name in the app's language, falling back to English.
String localName(String language, String en, String am) =>
    language == 'am' && am.isNotEmpty ? am : en;

class Place {
  const Place({
    required this.lat,
    required this.lng,
    required this.addressText,
    this.landmarkNote,
  });

  final double lat;
  final double lng;
  final String addressText;
  final String? landmarkNote;

  Json toJson() => {
    'lat': lat,
    'lng': lng,
    'address_text': addressText,
    if (landmarkNote != null && landmarkNote!.isNotEmpty)
      'landmark_note': landmarkNote,
  };

  static Place fromJson(Json j) => Place(
    lat: (j['lat']! as num).toDouble(),
    lng: (j['lng']! as num).toDouble(),
    addressText: j['address_text']! as String,
    landmarkNote: j['landmark_note'] as String?,
  );
}

class SavedPlace {
  const SavedPlace({
    required this.id,
    required this.label,
    required this.place,
  });

  final String id;
  final String label;
  final Place place;

  static SavedPlace fromJson(Json j) => SavedPlace(
    id: j['id']! as String,
    label: j['label']! as String,
    place: Place.fromJson(j),
  );
}

class SizePreset {
  const SizePreset({
    required this.code,
    required this.lengthCm,
    required this.widthCm,
    required this.heightCm,
    required this.maxWeightG,
  });

  final String code;
  final int lengthCm;
  final int widthCm;
  final int heightCm;
  final int maxWeightG;

  static SizePreset fromJson(Json j) => SizePreset(
    code: j['code']! as String,
    lengthCm: j['length_cm']! as int,
    widthCm: j['width_cm']! as int,
    heightCm: j['height_cm']! as int,
    maxWeightG: j['max_weight_g']! as int,
  );
}

class ServiceType {
  const ServiceType({
    required this.code,
    required this.nameEn,
    required this.nameAm,
    required this.descriptionEn,
    required this.descriptionAm,
    required this.defaultCargoCategories,
    required this.sizePresets,
    required this.offersHelpers,
  });

  final String code;
  final String nameEn;
  final String nameAm;
  final String? descriptionEn;
  final String? descriptionAm;
  final List<String> defaultCargoCategories;
  final List<SizePreset> sizePresets;
  final bool offersHelpers;

  String name(String lang) => localName(lang, nameEn, nameAm);
  String? description(String lang) =>
      lang == 'am' && (descriptionAm ?? '').isNotEmpty
      ? descriptionAm
      : descriptionEn;

  static ServiceType fromJson(Json j) => ServiceType(
    code: j['code']! as String,
    nameEn: j['name_en']! as String,
    nameAm: j['name_am']! as String,
    descriptionEn: j['description_en'] as String?,
    descriptionAm: j['description_am'] as String?,
    defaultCargoCategories: [
      for (final c in j['default_cargo_categories']! as List<Object?>) '$c',
    ],
    sizePresets: [
      for (final p in j['size_presets']! as List<Object?>)
        SizePreset.fromJson(p! as Json),
    ],
    offersHelpers: j['offers_helpers']! as bool,
  );
}

class CargoCategory {
  const CargoCategory({
    required this.id,
    required this.code,
    required this.nameEn,
    required this.nameAm,
    required this.requiresDimensions,
    required this.requiresPhoto,
    required this.isProhibited,
    required this.suggestsHelpers,
  });

  final String id;
  final String code;
  final String nameEn;
  final String nameAm;
  final bool requiresDimensions;
  final bool requiresPhoto;
  final bool isProhibited;
  final bool suggestsHelpers;

  String name(String lang) => localName(lang, nameEn, nameAm);

  static CargoCategory fromJson(Json j) => CargoCategory(
    id: j['id']! as String,
    code: j['code']! as String,
    nameEn: j['name_en']! as String,
    nameAm: j['name_am']! as String,
    requiresDimensions: j['requires_dimensions']! as bool,
    requiresPhoto: j['requires_photo']! as bool,
    isProhibited: j['is_prohibited']! as bool,
    suggestsHelpers: j['suggests_helpers']! as bool,
  );
}

/// One line of the goods list (CS-08), edited in place.
class ItemDraft {
  ItemDraft({
    required this.category,
    this.description = '',
    this.quantity = 1,
    this.preset,
    this.lengthCm,
    this.widthCm,
    this.heightCm,
    this.weightG,
    this.fragile = false,
    this.keepUpright = false,
    this.keepDry = false,
    this.twoPersonLift = false,
  });

  CargoCategory category;
  String description;
  int quantity;
  String? preset;
  int? lengthCm;
  int? widthCm;
  int? heightCm;
  int? weightG;
  bool fragile;
  bool keepUpright;
  bool keepDry;
  bool twoPersonLift;

  bool get hasSize => lengthCm != null && widthCm != null && heightCm != null;

  bool get isValid =>
      description.trim().length >= 2 &&
      description.trim().length <= 120 &&
      quantity >= 1 &&
      quantity <= 100 &&
      (weightG ?? 0) > 0 &&
      (!category.requiresDimensions || hasSize) &&
      !category.isProhibited;

  ItemDraft copy() => ItemDraft(
    category: category,
    description: description,
    quantity: quantity,
    preset: preset,
    lengthCm: lengthCm,
    widthCm: widthCm,
    heightCm: heightCm,
    weightG: weightG,
    fragile: fragile,
    keepUpright: keepUpright,
    keepDry: keepDry,
    twoPersonLift: twoPersonLift,
  );

  Json toJson() => {
    'cargo_category_id': category.id,
    'description': description.trim(),
    'quantity': quantity,
    'weight_per_piece_g': weightG,
    if (lengthCm != null) 'length_cm': lengthCm,
    if (widthCm != null) 'width_cm': widthCm,
    if (heightCm != null) 'height_cm': heightCm,
    if (preset != null) 'size_preset': preset,
    'fragile': fragile,
    'keep_upright': keepUpright,
    'keep_dry': keepDry,
    'two_person_lift': twoPersonLift,
  };
}

class QuoteOption {
  const QuoteOption({
    required this.categoryCode,
    required this.nameEn,
    required this.nameAm,
    required this.suitable,
    required this.recommended,
    required this.quoteId,
    required this.totalSantim,
    required this.breakdown,
    required this.expiresAt,
    required this.pickupEtaS,
    required this.unsuitableReasons,
  });

  final String categoryCode;
  final String nameEn;
  final String nameAm;
  final bool suitable;
  final bool recommended;
  final String? quoteId;
  final int? totalSantim;
  final List<(String, int)> breakdown;
  final DateTime? expiresAt;
  final int? pickupEtaS;
  final List<String> unsuitableReasons;

  String name(String lang) => localName(lang, nameEn, nameAm);

  static QuoteOption fromJson(Json j) {
    final ref = j['vehicle_category']! as Json;
    final total = j['total'] as Json?;
    return QuoteOption(
      categoryCode: ref['code']! as String,
      nameEn: ref['name_en']! as String,
      nameAm: ref['name_am']! as String,
      suitable: j['suitable']! as bool,
      recommended: (j['recommended'] as bool?) ?? false,
      quoteId: j['quote_id'] as String?,
      totalSantim: total?['amount'] as int?,
      breakdown: [
        for (final l in (j['breakdown'] as List<Object?>?) ?? const [])
          (
            (l! as Json)['label']! as String,
            ((l as Json)['amount']! as Json)['amount']! as int,
          ),
      ],
      expiresAt: j['expires_at'] == null
          ? null
          : DateTime.parse(j['expires_at']! as String),
      pickupEtaS: j['pickup_eta_s'] as int?,
      unsuitableReasons: [
        for (final r in (j['unsuitable_reasons'] as List<Object?>?) ?? const [])
          '$r',
      ],
    );
  }
}

class Quotes {
  const Quotes({
    required this.options,
    required this.placeholderPrices,
    required this.distanceM,
    required this.estimatedDistance,
  });

  final List<QuoteOption> options;
  final bool placeholderPrices;
  final int distanceM;
  final bool estimatedDistance;

  static Quotes fromJson(Json j) {
    final route = j['route']! as Json;
    return Quotes(
      options: [
        for (final o in j['options']! as List<Object?>)
          QuoteOption.fromJson(o! as Json),
      ],
      placeholderPrices: j['pricing_status'] == 'PLACEHOLDER',
      distanceM: route['distance_m']! as int,
      estimatedDistance: route['distance_source'] == 'ESTIMATED',
    );
  }
}

class TripSummary {
  const TripSummary({
    required this.id,
    required this.reference,
    required this.status,
    required this.vehicleEn,
    required this.vehicleAm,
    required this.pickup,
    required this.dropoff,
    required this.totalSantim,
    required this.orderReference,
    required this.createdAt,
  });

  final String id;
  final String reference;
  final String status;
  final String vehicleEn;
  final String vehicleAm;
  final String pickup;
  final String dropoff;
  final int totalSantim;
  final String? orderReference;
  final DateTime createdAt;

  static TripSummary fromJson(Json j) {
    final v = j['vehicle_category']! as Json;
    return TripSummary(
      id: j['id']! as String,
      reference: j['reference']! as String,
      status: j['status']! as String,
      vehicleEn: v['name_en']! as String,
      vehicleAm: v['name_am']! as String,
      pickup: j['pickup_address']! as String,
      dropoff: j['dropoff_address']! as String,
      totalSantim: (j['quoted_total']! as Json)['amount']! as int,
      orderReference: j['customer_order_reference'] as String?,
      createdAt: DateTime.parse(j['created_at']! as String),
    );
  }
}

class TripDriver {
  const TripDriver({
    required this.firstName,
    required this.rating,
    required this.phone,
  });

  final String firstName;
  final double? rating;
  final String phone;
}

class TripVehicle {
  const TripVehicle({
    required this.make,
    required this.model,
    required this.colour,
    required this.plate,
  });

  final String make;
  final String model;
  final String colour;
  final String plate;
}

/// API-042 trip as the customer sees it.
class Trip {
  const Trip({
    required this.id,
    required this.reference,
    required this.status,
    required this.pickup,
    required this.dropoff,
    required this.vehicleEn,
    required this.vehicleAm,
    required this.driver,
    required this.vehicle,
    required this.receiverName,
    required this.deliveryCode,
    required this.paymentMethod,
    required this.paymentStatus,
    required this.quotedTotalSantim,
    required this.finalTotalSantim,
    required this.allowedActions,
    required this.myRating,
    required this.orderReference,
    required this.timeline,
  });

  final String id;
  final String reference;
  final String status;
  final Place pickup;
  final Place dropoff;
  final String vehicleEn;
  final String vehicleAm;
  final TripDriver? driver;
  final TripVehicle? vehicle;
  final String receiverName;
  final String? deliveryCode;
  final String paymentMethod;
  final String paymentStatus;
  final int quotedTotalSantim;
  final int? finalTotalSantim;
  final List<String> allowedActions;
  final int? myRating;
  final String? orderReference;
  final List<(String, DateTime)> timeline;

  bool get canCancel => allowedActions.contains('CANCEL');
  bool get canRate => allowedActions.contains('RATE');
  bool get isFinished => const {
    'COMPLETED',
    'CANCELLED',
    'NO_DRIVER_FOUND',
    'RETURNED',
  }.contains(status);

  static Trip fromJson(Json j) {
    final d = j['driver'] as Json?;
    final v = j['vehicle'] as Json?;
    final cat = j['vehicle_category']! as Json;
    final pay = j['payment']! as Json;
    final rating = j['my_rating'] as Json?;
    return Trip(
      id: j['id']! as String,
      reference: j['reference']! as String,
      status: j['status']! as String,
      pickup: Place.fromJson(j['pickup']! as Json),
      dropoff: Place.fromJson(j['dropoff']! as Json),
      vehicleEn: cat['name_en']! as String,
      vehicleAm: cat['name_am']! as String,
      driver: d == null
          ? null
          : TripDriver(
              firstName: d['first_name']! as String,
              rating: (d['rating'] as num?)?.toDouble(),
              phone: d['phone']! as String,
            ),
      vehicle: v == null
          ? null
          : TripVehicle(
              make: v['make']! as String,
              model: v['model']! as String,
              colour: v['colour']! as String,
              plate: v['plate']! as String,
            ),
      receiverName: (j['receiver']! as Json)['name']! as String,
      deliveryCode: j['delivery_code'] as String?,
      paymentMethod: pay['method']! as String,
      paymentStatus: pay['status']! as String,
      quotedTotalSantim: (pay['quoted_total']! as Json)['amount']! as int,
      finalTotalSantim: (pay['final_total'] as Json?)?['amount'] as int?,
      allowedActions: [
        for (final a in j['allowed_actions']! as List<Object?>) '$a',
      ],
      myRating: rating?['stars'] as int?,
      orderReference: j['customer_order_reference'] as String?,
      timeline: [
        for (final t in (j['status_timeline'] as List<Object?>?) ?? const [])
          (
            (t! as Json)['status']! as String,
            DateTime.parse((t as Json)['at']! as String),
          ),
      ],
    );
  }
}

class CancellationPreview {
  const CancellationPreview({
    required this.allowed,
    required this.feeSantim,
    required this.freeUntil,
  });

  final bool allowed;
  final int feeSantim;
  final DateTime? freeUntil;

  static CancellationPreview fromJson(Json j) => CancellationPreview(
    allowed: j['allowed']! as bool,
    feeSantim: (j['fee']! as Json)['amount']! as int,
    freeUntil: j['free_until'] == null
        ? null
        : DateTime.parse(j['free_until']! as String),
  );
}
