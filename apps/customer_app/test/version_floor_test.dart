import 'dart:io';

import 'package:flutter_test/flutter_test.dart';

/// The backend refuses app versions below `app.min_supported_version.*`, whose default is
/// 1.0.0 (apps/backend/src/telalaki/modules/catalog/service.py). A local build below that
/// floor opens on "Update required" and cannot be used (found on a Samsung A54, 2026-12-09).
void main() {
  test('pubspec version is at least the backend default minimum (1.0.0)', () {
    final line = File('pubspec.yaml')
        .readAsLinesSync()
        .firstWhere((l) => l.startsWith('version:'));
    final parts = line
        .split(':')[1]
        .trim()
        .split('+')[0]
        .split('.')
        .map(int.parse)
        .toList();
    expect(parts[0], greaterThanOrEqualTo(1), reason: line);
  });
}
