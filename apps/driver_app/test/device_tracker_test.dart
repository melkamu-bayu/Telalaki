import 'dart:async';

import 'package:telalaki_driver/work/location.dart';
import 'package:telalaki_driver/work/work_api.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:geolocator_platform_interface/geolocator_platform_interface.dart';

/// Regression (Samsung A54, 2026-12-09): start() awaited-stopped the previous stream after
/// creating the new one, so the new stream was orphaned and its output closed. Positions
/// never arrived from the stream, and the Android location service with its "online"
/// notification stayed up after the driver went offline.
class _FakeGps extends GeolocatorPlatform {
  final controllers = <StreamController<Position>>[];
  int cancelled = 0;

  @override
  Stream<Position> getPositionStream({LocationSettings? locationSettings}) {
    final c = StreamController<Position>(onCancel: () => cancelled++);
    controllers.add(c);
    return c.stream;
  }
}

Position _at(double lat) => Position(
  latitude: lat,
  longitude: 38.76,
  timestamp: DateTime.utc(2026, 12, 9),
  accuracy: 10,
  altitude: 0,
  altitudeAccuracy: 0,
  heading: 0,
  headingAccuracy: 0,
  speed: 0,
  speedAccuracy: 0,
);

void main() {
  const notice = TrackingNotice('t', 'x');
  late _FakeGps gps;

  setUp(() => GeolocatorPlatform.instance = gps = _FakeGps());

  test('positions from the stream reach the listener', () async {
    final tracker = DeviceLocationTracker();
    final fixes = <Fix>[];
    tracker.start(notice).listen(fixes.add);
    await pumpEventQueue();
    gps.controllers.single.add(_at(9.01));
    await pumpEventQueue();
    expect(fixes.map((f) => f.lat), [9.01]);
    await tracker.stop();
  });

  test(
    'stop() cancels the platform stream (ends the foreground service)',
    () async {
      final tracker = DeviceLocationTracker();
      tracker.start(notice).listen((_) {});
      await pumpEventQueue();
      await tracker.stop();
      expect(gps.cancelled, 1);
    },
  );

  test(
    'a restart cancels the old stream and keeps the new one working',
    () async {
      final tracker = DeviceLocationTracker();
      tracker.start(notice).listen((_) {});
      final fixes = <Fix>[];
      tracker.start(notice).listen(fixes.add);
      await pumpEventQueue();
      expect(gps.cancelled, 1);
      gps.controllers.last.add(_at(9.02));
      await pumpEventQueue();
      expect(fixes.map((f) => f.lat), [9.02]);
      await tracker.stop();
      expect(gps.cancelled, 2);
    },
  );
}
