import 'dart:io';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:telalaki_driver/work/outbox.dart';

void main() {
  late Directory dir;
  setUp(() async => dir = await Directory.systemTemp.createTemp('outbox'));
  tearDown(() => dir.delete(recursive: true));

  test('the queue and photos are read back by a new store (restart)', () async {
    final first = FileOutboxStore(dir);
    expect(await first.read(), isEmpty);
    final path = await first.savePhoto('e1-0', Uint8List.fromList([1, 2, 3]));
    await first.write([
      {
        'event_id': 'e1',
        'photos': [path],
      },
    ]);

    final second = FileOutboxStore(dir);
    expect(await second.read(), [
      {
        'event_id': 'e1',
        'photos': [path],
      },
    ]);
    expect(await second.readPhoto(path), [1, 2, 3]);
    await second.deletePhoto(path);
    expect(File(path).existsSync(), isFalse);
    // The temporary file of the atomic write never stays behind.
    expect(File('${dir.path}/steps.json.tmp').existsSync(), isFalse);
  });

  test('a corrupted queue file is not fatal', () async {
    await File('${dir.path}/steps.json').writeAsString('{not json');
    expect(await FileOutboxStore(dir).read(), isEmpty);
    final kept = dir.listSync().where((f) => f.path.contains('.corrupt-'));
    expect(kept, hasLength(1));
  });
}
