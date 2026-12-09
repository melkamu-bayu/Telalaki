import 'dart:async';
import 'dart:convert';
import 'dart:io';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/legacy.dart';
import 'package:path_provider/path_provider.dart';
import 'package:telalaki_core/telalaki_core.dart';

import 'work_api.dart';

/// Job steps that may be saved offline and sent later, in order (DOC-12 §8).
/// A driver cancellation and a customer no-show change who pays and who is
/// released, so they are only sent online.
const offlineSteps = {
  'ARRIVED_AT_PICKUP',
  'START_LOADING',
  'PICKED_UP',
  'ARRIVED_AT_DROPOFF',
  'DELIVERED',
  'CANNOT_DELIVER',
};

/// The status each step leads to, and what may follow (mirrors the server's
/// `DRIVER_EVENTS`/`TARGET`); used only to let the driver continue while a
/// step waits for the network. The server stays the authority.
const stepTarget = {
  'ARRIVED_AT_PICKUP': 'ARRIVED_AT_PICKUP',
  'START_LOADING': 'LOADING',
  'PICKED_UP': 'IN_TRANSIT',
  'ARRIVED_AT_DROPOFF': 'ARRIVED_AT_DROPOFF',
  'DELIVERED': 'DELIVERED',
  'CANNOT_DELIVER': 'DELIVERY_FAILED',
};
const _next = {
  'DRIVER_ASSIGNED': ['ARRIVED_AT_PICKUP'],
  'ARRIVED_AT_PICKUP': ['START_LOADING'],
  'LOADING': ['PICKED_UP'],
  'IN_TRANSIT': ['ARRIVED_AT_DROPOFF', 'CANNOT_DELIVER'],
  'ARRIVED_AT_DROPOFF': ['DELIVERED', 'CANNOT_DELIVER'],
  'DELIVERY_FAILED': <String>[],
};

/// Steps allowed after [status] while earlier steps are still queued.
List<String> offlineNext(String status) => _next[status] ?? const [];

/// A photo taken for a step: kept on the device until uploaded.
class PendingPhoto {
  PendingPhoto({
    required this.path,
    required this.purpose,
    required this.capturedAt,
    this.fileId,
  });

  PendingPhoto.fromJson(Json j)
    : path = j['path']! as String,
      purpose = j['purpose']! as String,
      capturedAt = DateTime.parse(j['captured_at']! as String),
      fileId = j['file_id'] as String?;

  final String path, purpose;
  final DateTime capturedAt;
  String? fileId;

  Json toJson() => {
    'path': path,
    'purpose': purpose,
    'captured_at': capturedAt.toIso8601String(),
    'file_id': fileId,
  };
}

/// One job step waiting to be accepted by the server. [eventId] is generated
/// once and sent on every attempt, so the server applies it once (FR-DRV-16).
class PendingStep {
  PendingStep({
    required this.eventId,
    required this.tripId,
    required this.type,
    required this.payload,
    required this.clientTime,
    required this.location,
    required this.photos,
    this.attempts = 0,
    this.failedCode,
  });

  PendingStep.fromJson(Json j)
    : eventId = j['event_id']! as String,
      tripId = j['trip_id']! as String,
      type = j['type']! as String,
      payload = (j['payload']! as Json),
      clientTime = DateTime.parse(j['client_time']! as String),
      location = j['location']! as Json,
      photos = [
        for (final p in j['photos']! as List) PendingPhoto.fromJson(p as Json),
      ],
      attempts = (j['attempts']! as num).toInt(),
      failedCode = j['failed_code'] as String?;

  final String eventId, tripId, type;
  final Json payload, location;
  final DateTime clientTime;
  final List<PendingPhoto> photos;
  int attempts;

  /// Set when the server refused the step: it is no longer sent, and the
  /// driver is shown a banner with a support action.
  String? failedCode;

  bool get failed => failedCode != null;

  Json toJson() => {
    'event_id': eventId,
    'trip_id': tripId,
    'type': type,
    'payload': payload,
    'client_time': clientTime.toIso8601String(),
    'location': location,
    'photos': [for (final p in photos) p.toJson()],
    'attempts': attempts,
    'failed_code': failedCode,
  };
}

/// Where the queue and its photos live.
abstract interface class OutboxStore {
  Future<List<Json>> read();
  Future<void> write(List<Json> steps);
  Future<String> savePhoto(String name, Uint8List bytes);
  Future<Uint8List> readPhoto(String path);
  Future<void> deletePhoto(String path);
}

/// The app's private documents folder: the queue file is replaced atomically
/// (write then rename), so a killed app never leaves half a file.
class FileOutboxStore implements OutboxStore {
  FileOutboxStore(this._dir);

  static Future<FileOutboxStore> open() async {
    final base = await getApplicationSupportDirectory();
    final dir = Directory('${base.path}/outbox');
    await dir.create(recursive: true);
    return FileOutboxStore(dir);
  }

  final Directory _dir;
  File get _file => File('${_dir.path}/steps.json');

  @override
  Future<List<Json>> read() async {
    if (!await _file.exists()) return [];
    try {
      return [
        for (final s in jsonDecode(await _file.readAsString()) as List)
          s as Json,
      ];
    } on FormatException {
      // Only possible if storage was corrupted outside the app: kept aside
      // for support rather than overwritten.
      await _file.rename(
        '${_file.path}.corrupt-${DateTime.now().millisecondsSinceEpoch}',
      );
      return [];
    }
  }

  @override
  Future<void> write(List<Json> steps) async {
    final tmp = File('${_file.path}.tmp');
    await tmp.writeAsString(jsonEncode(steps), flush: true);
    await tmp.rename(_file.path);
  }

  @override
  Future<String> savePhoto(String name, Uint8List bytes) async {
    final f = File('${_dir.path}/$name.jpg');
    await f.writeAsBytes(bytes, flush: true);
    return f.path;
  }

  @override
  Future<Uint8List> readPhoto(String path) => File(path).readAsBytes();

  @override
  Future<void> deletePhoto(String path) async {
    final f = File(path);
    if (await f.exists()) await f.delete();
  }
}

/// For tests, and the stand-in until the file store opens.
class MemoryOutboxStore implements OutboxStore {
  List<Json> saved = [];
  final photos = <String, Uint8List>{};

  @override
  Future<List<Json>> read() async => [
    for (final s in saved) jsonDecode(jsonEncode(s)) as Json,
  ];

  @override
  Future<void> write(List<Json> steps) async =>
      saved = [for (final s in steps) jsonDecode(jsonEncode(s)) as Json];

  @override
  Future<String> savePhoto(String name, Uint8List bytes) async {
    photos[name] = bytes;
    return name;
  }

  @override
  Future<Uint8List> readPhoto(String path) async => photos[path]!;

  @override
  Future<void> deletePhoto(String path) async => photos.remove(path);
}

/// What happened to a step the driver just took.
sealed class StepResult {}

/// The server accepted it; [job] is the new state.
class StepApplied extends StepResult {
  StepApplied(this.job);
  final Job job;
}

/// Saved on the device; it is sent when the network is back.
class StepQueued extends StepResult {}

/// The server refused it before it was queued (e.g. too far from the stop,
/// wrong delivery code): the driver can correct it and try again.
class StepRejected extends StepResult {
  StepRejected(this.error);
  final ApiException error;
}

/// Errors worth retrying later rather than showing as a refusal.
bool _transient(Object e) =>
    e is! ApiException ||
    e.code == ApiException.networkError ||
    e.status == 408 ||
    e.status == 429 ||
    e.status >= 500;

/// The durable queue of job steps (DOC-12 §8). Photos are uploaded first,
/// then events in the order taken; each is saved before and after every
/// network call, so an app killed at any point resumes where it stopped and
/// never sends a step twice under a new id.
class JobOutbox extends ChangeNotifier {
  JobOutbox(this._store, this._api);

  final OutboxStore _store;
  final WorkApi _api;
  final _steps = <PendingStep>[];
  Future<void>? _loading;
  Future<void>? _syncing;

  List<PendingStep> stepsFor(String tripId) => [
    for (final s in _steps)
      if (s.tripId == tripId) s,
  ];

  List<PendingStep> get all => List.unmodifiable(_steps);

  /// Reads the saved steps once. Callers at start-up share one read: two reads
  /// in parallel each added the saved steps, doubling them (seen offline on the
  /// A54, 2026-12-09).
  Future<void> load() => _loading ??= _load();

  Future<void> _load() async {
    final saved = [
      for (final j in await _store.read()) PendingStep.fromJson(j),
    ];
    _steps
      ..clear()
      ..addAll(saved);
    notifyListeners();
  }

  Future<void> _save() => _store.write([for (final s in _steps) s.toJson()]);

  /// Records a step and tries to send it now. With nothing queued before it,
  /// a refusal is returned for the driver to correct; with earlier steps
  /// still queued, it waits its turn.
  Future<StepResult> take({
    required String tripId,
    required String type,
    required Fix fix,
    Json payload = const {},
    List<(String purpose, Uint8List bytes)> photos = const [],
  }) async {
    await load();
    final id = newUuid();
    final step = PendingStep(
      eventId: id,
      tripId: tripId,
      type: type,
      payload: payload,
      clientTime: DateTime.now().toUtc(),
      location: fix.toEventLocation(),
      photos: [
        for (final (i, (purpose, bytes)) in photos.indexed)
          PendingPhoto(
            path: await _store.savePhoto('$id-$i', bytes),
            purpose: purpose,
            capturedAt: DateTime.now(),
          ),
      ],
    );
    final first = stepsFor(tripId).isEmpty;
    _steps.add(step);
    await _save();
    notifyListeners();
    if (!first) {
      unawaited(sync());
      return StepQueued();
    }
    try {
      final job = await _send(step);
      return StepApplied(job);
    } on ApiException catch (e) {
      if (_transient(e)) return StepQueued();
      // Refused while the driver is still here: forget it so it can be fixed.
      await _drop(step);
      return StepRejected(e);
    } on Object {
      return StepQueued();
    }
  }

  /// Sends what is queued, oldest first; stops at the first network problem
  /// so steps stay in order.
  Future<void> sync() =>
      _syncing ??= _sync().whenComplete(() => _syncing = null);

  Future<void> _sync() async {
    await load();
    for (final step in List.of(_steps)) {
      if (step.failed) continue;
      if (_steps.any((s) => s.tripId == step.tripId && s.failed)) continue;
      try {
        await _send(step);
      } on Object catch (e) {
        if (_transient(e)) return;
        // DOC-12 §8: a step the server refuses later (e.g. the trip was
        // cancelled meanwhile) is kept as failed and shown with support.
        step.failedCode = (e as ApiException).code;
        await _save();
        notifyListeners();
      }
    }
  }

  Future<Job> _send(PendingStep step) async {
    step.attempts++;
    await _save();
    for (final p in step.photos) {
      if (p.fileId != null) continue;
      p.fileId = await _api.upload(p.purpose, await _store.readPhoto(p.path));
      await _save();
    }
    final job = await _api.event(
      step.tripId,
      eventId: step.eventId,
      type: step.type,
      clientTime: step.clientTime,
      location: step.location,
      payload: {
        ...step.payload,
        if (step.photos.isNotEmpty)
          'photo_file_ids': [for (final p in step.photos) p.fileId],
      },
    );
    await _drop(step);
    return job;
  }

  Future<void> _drop(PendingStep step) async {
    _steps.remove(step);
    await _save();
    for (final p in step.photos) {
      await _store.deletePhoto(p.path);
    }
    notifyListeners();
  }

  /// After support has resolved a refused step, the driver clears it.
  Future<void> dismiss(PendingStep step) => _drop(step);
}

/// Replaced in `main` with the file store; tests use memory.
final outboxStoreProvider = Provider<OutboxStore>((ref) => MemoryOutboxStore());

final outboxProvider = ChangeNotifierProvider<JobOutbox>(
  (ref) =>
      JobOutbox(ref.watch(outboxStoreProvider), ref.watch(workApiProvider))
        ..load(),
);
