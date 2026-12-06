import 'package:meta/meta.dart';

import '../api/api_client.dart';

/// Which app is signing in (backend `App`, separate token audiences).
enum TelalakiApp {
  customer('CUSTOMER'),
  driver('DRIVER');

  const TelalakiApp(this.wire);
  final String wire;
}

@immutable
class OtpChallenge {
  const OtpChallenge({
    required this.id,
    required this.phone,
    required this.expiresIn,
    required this.resendAfter,
  });

  factory OtpChallenge.fromJson(Json json, String phone) => OtpChallenge(
    id: json['challenge_id']! as String,
    phone: phone,
    expiresIn: json['expires_in']! as int,
    resendAfter: json['resend_after']! as int,
  );

  final String id;
  final String phone;
  final int expiresIn;
  final int resendAfter;
}

@immutable
class TelalakiUser {
  const TelalakiUser({
    required this.id,
    required this.phone,
    required this.language,
    required this.status,
    this.fullName,
    this.email,
  });

  factory TelalakiUser.fromJson(Json json) => TelalakiUser(
    id: json['id']! as String,
    phone: json['phone']! as String,
    fullName: json['full_name'] as String?,
    email: json['email'] as String?,
    language: json['language']! as String,
    status: json['status']! as String,
  );

  final String id;
  final String phone;
  final String? fullName;
  final String? email;
  final String language;

  /// ACTIVE, SUSPENDED, DELETION_REQUESTED, …
  final String status;

  bool get isActive => status == 'ACTIVE';
}

/// `PROFILE_REQUIRED`, `COMPLETE` (customer) or `DRIVER_<status>` (driver).
@immutable
class Account {
  const Account({required this.user, required this.profileStatus});

  factory Account.fromJson(Json json) => Account(
    user: TelalakiUser.fromJson(json['user']! as Json),
    profileStatus: json['profile_status']! as String,
  );

  final TelalakiUser user;
  final String profileStatus;

  bool get needsProfile => profileStatus == 'PROFILE_REQUIRED';

  Account copyWith({String? profileStatus, TelalakiUser? user}) => Account(
    user: user ?? this.user,
    profileStatus: profileStatus ?? this.profileStatus,
  );
}

/// Tokens kept in secure storage. The access token lives 15 min, the refresh
/// token rotates on every use (DOC-18 §3).
@immutable
class StoredTokens {
  const StoredTokens({
    required this.accessToken,
    required this.refreshToken,
    required this.accessExpiresAt,
  });

  factory StoredTokens.fromResponse(Json json, DateTime now) => StoredTokens(
    accessToken: json['access_token']! as String,
    refreshToken: json['refresh_token']! as String,
    accessExpiresAt: now.add(Duration(seconds: json['expires_in']! as int)),
  );

  factory StoredTokens.fromJson(Json json) => StoredTokens(
    accessToken: json['a']! as String,
    refreshToken: json['r']! as String,
    accessExpiresAt: DateTime.parse(json['e']! as String),
  );

  final String accessToken;
  final String refreshToken;
  final DateTime accessExpiresAt;

  Json toJson() => {
    'a': accessToken,
    'r': refreshToken,
    'e': accessExpiresAt.toUtc().toIso8601String(),
  };
}

/// Device facts sent at sign-in (API-002 `device`).
@immutable
class DeviceInfo {
  const DeviceInfo({
    required this.installId,
    required this.platform,
    this.model,
    this.osVersion,
    this.appVersion,
  });

  final String installId;

  /// ANDROID or IOS.
  final String platform;
  final String? model;
  final String? osVersion;
  final String? appVersion;

  Json toJson() => {
    'install_id': installId,
    'platform': platform,
    if (model != null) 'model': model,
    if (osVersion != null) 'os_version': osVersion,
    if (appVersion != null) 'app_version': appVersion,
  };
}

@immutable
class City {
  const City({required this.id, required this.nameEn, required this.nameAm});

  final String id;
  final String nameEn;
  final String nameAm;

  String name(String language) => language == 'am' ? nameAm : nameEn;
}

/// Public app configuration (API-014).
@immutable
class RemoteConfig {
  const RemoteConfig({
    required this.minSupportedVersion,
    required this.cities,
    this.supportPhone,
    this.termsVersion,
    this.privacyVersion,
  });

  factory RemoteConfig.fromJson(Json json) {
    final legal = json['legal']! as Json;
    return RemoteConfig(
      minSupportedVersion: {
        for (final e in (json['min_supported_version']! as Json).entries)
          e.key: e.value! as String,
      },
      supportPhone: json['support_phone'] as String?,
      cities: [
        for (final c in (json['cities']! as List<Object?>).cast<Json>())
          City(
            id: c['id']! as String,
            nameEn: c['name_en']! as String,
            nameAm: c['name_am']! as String,
          ),
      ],
      termsVersion: legal['terms_version'] as String?,
      privacyVersion: legal['privacy_version'] as String?,
    );
  }

  final Map<String, String> minSupportedVersion;
  final String? supportPhone;
  final List<City> cities;

  /// Null until the legal texts are published (profile creation is then refused).
  final String? termsVersion;
  final String? privacyVersion;

  bool get legalPublished => termsVersion != null && privacyVersion != null;

  /// True when [appVersion] (semver `x.y.z`) is below the minimum for [app].
  bool requiresUpdate(TelalakiApp app, String appVersion) {
    final minimum = minSupportedVersion[app.name];
    return minimum != null && compareVersions(appVersion, minimum) < 0;
  }
}

/// Compares dotted numeric versions (`1.10.0` > `1.9.3`). Build suffixes after
/// `+` or `-` are ignored.
int compareVersions(String a, String b) {
  List<int> parts(String v) => v
      .split(RegExp('[+-]'))
      .first
      .split('.')
      .map((p) => int.tryParse(p) ?? 0)
      .toList();
  final x = parts(a);
  final y = parts(b);
  for (var i = 0; i < 3; i++) {
    final d = (i < x.length ? x[i] : 0) - (i < y.length ? y[i] : 0);
    if (d != 0) return d.sign;
  }
  return 0;
}
