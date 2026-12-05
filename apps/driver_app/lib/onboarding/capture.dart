import 'dart:typed_data';

import 'package:flutter/foundation.dart' show compute;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:image/image.dart' as img;
import 'package:image_picker/image_picker.dart';

/// Takes photos with the camera only: no gallery, so documents and the
/// selfie are captured live (DS-06, DS-07, DS-09).
abstract class PhotoSource {
  /// Null when the driver cancels.
  Future<Uint8List?> take({required bool selfie});
}

class CameraPhotoSource implements PhotoSource {
  final _picker = ImagePicker();

  @override
  Future<Uint8List?> take({required bool selfie}) async {
    final file = await _picker.pickImage(
      source: ImageSource.camera,
      preferredCameraDevice: selfie ? CameraDevice.front : CameraDevice.rear,
      // Large enough to read a document, small enough for mobile data and the
      // 10 MiB upload limit; the server re-encodes anyway.
      maxWidth: 2400,
      maxHeight: 2400,
      imageQuality: 85,
    );
    return file?.readAsBytes();
  }
}

final photoSourceProvider = Provider<PhotoSource>((ref) => CameraPhotoSource());

/// Variance of the Laplacian of a downscaled greyscale copy; low values mean
/// few sharp edges, i.e. a blurry or shaken photo (DS-07).
double sharpness(Uint8List bytes) {
  final decoded = img.decodeImage(bytes);
  if (decoded == null) return 0;
  final small = img.grayscale(
    decoded.width > decoded.height
        ? img.copyResize(decoded, width: 512)
        : img.copyResize(decoded, height: 512),
  );
  final w = small.width, h = small.height;
  if (w < 3 || h < 3) return 0;
  double luminance(int x, int y) => small.getPixel(x, y).r.toDouble();
  var sum = 0.0, squares = 0.0;
  var n = 0;
  for (var y = 1; y < h - 1; y++) {
    for (var x = 1; x < w - 1; x++) {
      final v =
          luminance(x - 1, y) +
          luminance(x + 1, y) +
          luminance(x, y - 1) +
          luminance(x, y + 1) -
          4 * luminance(x, y);
      sum += v;
      squares += v * v;
      n++;
    }
  }
  final mean = sum / n;
  return squares / n - mean * mean;
}

/// Below this the app warns that the photo may be unreadable; the driver may
/// still use it and the officer decides. Initial value: tune it with real
/// document photos during the pilot.
const blurThreshold = 60.0;

typedef BlurCheck = Future<bool> Function(Uint8List bytes);

/// True when the photo looks blurry. Runs off the UI thread.
final blurCheckProvider = Provider<BlurCheck>(
  (ref) =>
      (bytes) async => await compute(sharpness, bytes) < blurThreshold,
);
