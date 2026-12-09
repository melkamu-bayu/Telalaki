import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:geolocator/geolocator.dart';
import 'package:permission_handler/permission_handler.dart';

import 'work_api.dart';

/// The ongoing notification shown while the position is shared; Android
/// requires one for a location foreground service (DOC-12 §10).
class TrackingNotice {
  const TrackingNotice(this.title, this.text);
  final String title, text;
}

/// Continuous positions while the driver is online, also with the app in the
/// background. Android runs it as a location foreground service with an
/// ongoing notification; no background-location permission is asked
/// (DOC-12 §10: "Background location: avoided").
abstract interface class LocationTracker {
  Stream<Fix> start(TrackingNotice notice);
  Future<void> stop();
}

class DeviceLocationTracker implements LocationTracker {
  StreamSubscription<Position>? _sub;
  StreamController<Fix>? _out;

  @override
  Stream<Fix> start(TrackingNotice notice) {
    // End any previous stream synchronously: an awaited stop() would resume after the
    // new stream is set up and cancel or close the new one instead (found on a
    // Samsung A54: the stream never delivered, and the service outlived going offline).
    _end();
    final out = _out = StreamController<Fix>.broadcast();
    final LocationSettings settings = switch (defaultTargetPlatform) {
      TargetPlatform.android => AndroidSettings(
        accuracy: LocationAccuracy.high,
        // [BASELINE] battery: a fix every 10 s or 25 m, whichever is later.
        distanceFilter: 25,
        intervalDuration: const Duration(seconds: 10),
        foregroundNotificationConfig: ForegroundNotificationConfig(
          notificationTitle: notice.title,
          notificationText: notice.text,
          notificationChannelName: notice.title,
          setOngoing: true,
        ),
      ),
      TargetPlatform.iOS => AppleSettings(
        accuracy: LocationAccuracy.high,
        distanceFilter: 25,
        activityType: ActivityType.automotiveNavigation,
        pauseLocationUpdatesAutomatically: false,
        allowBackgroundLocationUpdates: true,
        showBackgroundLocationIndicator: true,
      ),
      _ => const LocationSettings(
        accuracy: LocationAccuracy.high,
        distanceFilter: 25,
      ),
    };
    _sub = Geolocator.getPositionStream(locationSettings: settings).listen(
      (p) => out.add(
        Fix(
          lat: p.latitude,
          lng: p.longitude,
          at: p.timestamp,
          accuracyM: p.accuracy,
          headingDeg: p.heading,
          speedMps: p.speed,
          mock: p.isMocked,
        ),
      ),
      onError: (Object e) => out.addError(
        e is LocationServiceDisabledException
            ? const FixException(FixFailure.serviceOff)
            : e is PermissionDeniedException
            ? const FixException(FixFailure.denied)
            : const FixException(FixFailure.unavailable),
      ),
    );
    return out.stream;
  }

  @override
  Future<void> stop() => _end();

  /// Takes the current stream out of the fields before awaiting, so a later start()
  /// is never affected.
  Future<void> _end() async {
    final sub = _sub;
    final out = _out;
    _sub = null;
    _out = null;
    await sub?.cancel();
    await out?.close();
  }
}

/// No continuous positions (tests, unsupported platforms): the reporter
/// asks for one fix per beat instead.
class NoLocationTracker implements LocationTracker {
  const NoLocationTracker();
  @override
  Stream<Fix> start(TrackingNotice notice) => const Stream.empty();
  @override
  Future<void> stop() async {}
}

/// Sends the driver's positions while online, on a job or not (FR-DRV-06, FR-SYS-03,
/// customer tracking). Positions are batched every [beat] (at most 100,
/// API-071) and kept for the next beat when the network is down.
class LocationReporter {
  LocationReporter(
    this._api,
    this._tracker,
    this._fallback, {
    this.beat = const Duration(seconds: 10),
    DateTime Function()? now,
  }) : _now = now ?? DateTime.now;

  final WorkApi _api;
  final LocationTracker _tracker;
  final FixSource _fallback;
  final Duration beat;
  final DateTime Function() _now;

  final _buffer = <Fix>[];
  StreamSubscription<Fix>? _sub;
  Timer? _timer;
  bool _sending = false;

  /// Last GPS problem (null when fixes arrive), for the work screen.
  final problem = ValueNotifier<FixException?>(null);

  /// When the driver last moved [movedM] or more; for auto-offline.
  DateTime? lastMovedAt;
  Fix? _anchor;
  static const movedM = 100.0;

  bool get running => _timer != null;

  /// Starts only the location service (nothing is sent), while the app is still in
  /// the foreground; [start] begins reporting once the driver is online.
  void prepare(TrackingNotice notice) {
    if (_sub == null) _listen(notice);
  }

  void start(TrackingNotice notice) {
    if (running) return;
    lastMovedAt = _now();
    _anchor = null;
    if (_sub == null) _listen(notice);
    _timer = Timer.periodic(beat, (_) => flush());
    unawaited(flush());
  }

  /// True when the continuous stream failed, e.g. Android refused the location service
  /// because the app was no longer in the foreground when it started (Android 14+;
  /// found on a Samsung A54). The per-beat fallback still runs while the app is visible.
  bool get streamFailed => _streamFailed;
  bool _streamFailed = false;

  void _listen(TrackingNotice notice) {
    _streamFailed = false;
    _sub = _tracker
        .start(notice)
        .listen(
          _add,
          onError: (Object e) {
            _streamFailed = true;
            if (e is FixException) problem.value = e;
          },
        );
  }

  /// Starts the stream again after it failed; called when the app is back in the
  /// foreground, where Android allows the location service to start.
  Future<void> restartIfFailed(TrackingNotice notice) async {
    if (!running || !_streamFailed) return;
    final old = _sub;
    _sub = null;
    await old?.cancel();
    await _tracker.stop();
    if (running) _listen(notice);
  }

  Future<void> stop() async {
    _timer?.cancel();
    _timer = null;
    await _sub?.cancel();
    _sub = null;
    await _tracker.stop();
    _buffer.clear();
  }

  void _add(Fix f) {
    problem.value = null;
    final a = _anchor;
    if (a == null || _distanceM(a, f) >= movedM) {
      _anchor = f;
      if (a != null) lastMovedAt = _now();
    }
    _buffer.add(f);
    if (_buffer.length > 100) _buffer.removeRange(0, _buffer.length - 100);
  }

  /// Sends what was collected; with nothing collected, takes one fix.
  Future<void> flush() async {
    if (_sending) return;
    _sending = true;
    try {
      if (_buffer.isEmpty) {
        try {
          _add(await _fallback.current());
        } on FixException catch (e) {
          problem.value = e;
          return;
        }
      }
      final batch = List.of(_buffer);
      await _api.sendLocations(batch);
      _buffer.removeWhere(batch.contains);
    } on Object {
      // Kept for the next beat (network down); the newest 100 are kept.
    } finally {
      _sending = false;
    }
  }

  static double _distanceM(Fix a, Fix b) =>
      Geolocator.distanceBetween(a.lat, a.lng, b.lat, b.lng);
}

/// Android 13+ hides a foreground service's notification unless the app may post
/// notifications; the driver must see that the location is being shared.
abstract interface class NotificationPermission {
  /// Asks if needed; true when notifications can be shown.
  Future<bool> request();
}

class DeviceNotificationPermission implements NotificationPermission {
  @override
  Future<bool> request() async {
    if (defaultTargetPlatform != TargetPlatform.android) return true;
    final status = await Permission.notification.request();
    return status.isGranted || status.isLimited;
  }
}

final notificationPermissionProvider = Provider<NotificationPermission>(
  (ref) => DeviceNotificationPermission(),
);

/// The clock for idle and movement times (tests move it forward).
final clockProvider = Provider<DateTime Function()>((ref) => DateTime.now);

final locationTrackerProvider = Provider<LocationTracker>(
  (ref) => DeviceLocationTracker(),
);

final locationReporterProvider = Provider<LocationReporter>((ref) {
  final r = LocationReporter(
    ref.watch(workApiProvider),
    ref.watch(locationTrackerProvider),
    ref.watch(fixSourceProvider),
    now: ref.watch(clockProvider),
  );
  ref.onDispose(r.stop);
  return r;
});
