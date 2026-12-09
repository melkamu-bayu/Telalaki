import 'package:flutter_test/flutter_test.dart';
import 'package:http/testing.dart';
import 'package:image/image.dart' as img;
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_driver/main.dart';
import 'package:telalaki_driver/onboarding/capture.dart';
import 'package:telalaki_driver/onboarding/onboarding_api.dart';

import 'onboarding_fake.dart';

final _config = AppConfig.parse(flavor: 'dev');

class _Env {
  _Env(this.backend, this.fake, this.camera);

  final FakeBackend backend;
  final OnboardingFake fake;
  final FakeCamera camera;
  int blurryShots = 0;
}

Future<_Env> _launch(
  WidgetTester tester, {
  void Function(OnboardingFake fake)? setup,
  int blurryShots = 0,
}) async {
  tester.view.physicalSize = const Size(1080, 2400);
  addTearDown(tester.view.resetPhysicalSize);
  final backend = FakeBackend(profileStatus: 'DRIVER_REGISTERED');
  final fake = OnboardingFake(backend);
  setup?.call(fake);
  final env = _Env(backend, fake, FakeCamera())..blurryShots = blurryShots;
  final store = TokenStore(backend.kv, TelalakiApp.driver);
  await store.writeLanguage('en');
  await store.writeTokens(
    StoredTokens(
      accessToken: 'access',
      refreshToken: 'refresh-token-value-000000',
      accessExpiresAt: DateTime.now().add(const Duration(minutes: 10)),
    ),
  );
  final controller = backend.controller(TelalakiApp.driver);
  await tester.pumpWidget(
    DriverApp(
      config: _config,
      controller: controller,
      overrides: [
        photoSourceProvider.overrideWithValue(env.camera),
        blurCheckProvider.overrideWithValue((_) async => env.blurryShots-- > 0),
        uploaderProvider.overrideWithValue(
          (c) => FileUploader(
            authorized: c.authorized,
            storageClient: MockClient(fake.storage),
          ),
        ),
      ],
    ),
  );
  await tester.runAsync(controller.start);
  await _settle(tester);
  return env;
}

Future<void> _settle(WidgetTester tester) async {
  for (var i = 0; i < 3; i++) {
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 20)),
    );
    await tester.pumpAndSettle();
  }
}

Future<void> _tap(WidgetTester tester, Finder finder) async {
  if (finder.evaluate().isEmpty) {
    await tester.scrollUntilVisible(
      finder,
      200,
      scrollable: find.byType(Scrollable).last,
    );
  }
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await _settle(tester);
}

Future<FilledButton> _button(WidgetTester tester, String key) async {
  final finder = find.byKey(Key(key));
  if (finder.evaluate().isEmpty) {
    await tester.scrollUntilVisible(
      finder,
      200,
      scrollable: find.byType(Scrollable).last,
    );
  }
  return tester.widget<FilledButton>(
    find.descendant(of: finder, matching: find.byType(FilledButton)),
  );
}

/// Scrolls a lazily built field into view, then types into it.
Future<void> _enter(WidgetTester tester, String key, String text) async {
  final field = find.byKey(Key(key));
  await tester.scrollUntilVisible(
    field,
    200,
    scrollable: find.byType(Scrollable).last,
  );
  await tester.enterText(field, text);
  await tester.pump();
}

/// Accepts the date picker's suggested date.
Future<void> _confirmDate(WidgetTester tester) async {
  await tester.tap(find.text('OK'));
  await _settle(tester);
}

Future<void> _back(WidgetTester tester) async {
  await tester.pageBack();
  await _settle(tester);
}

void main() {
  testWidgets(
    'driver completes onboarding and submits (DS-05…09, DS-11, DS-12)',
    (tester) async {
      final env = await _launch(tester);
      final fake = env.fake;
      expect(find.byKey(const Key('status-REGISTERED')), findsOneWidget);
      expect((await _button(tester, 'review-submit')).onPressed, isNull);

      // DS-06 selfie.
      await _tap(tester, find.byKey(const Key('step-selfie')));
      expect((await _button(tester, 'save-selfie')).onPressed, isNull);
      await _tap(tester, find.byKey(const Key('take-selfie')));
      await _tap(tester, find.byKey(const Key('save-selfie')));
      expect(fake.selfie, isTrue);
      expect(find.byKey(const Key('status-REGISTERED')), findsOneWidget);

      // DS-07 identity: a national ID needs both sides; no ID number is asked for.
      await _tap(tester, find.byKey(const Key('step-identity')));
      await _tap(tester, find.byKey(const Key('national_id-front')));
      await _tap(tester, find.byKey(const Key('save-identity')));
      expect(find.textContaining('Take this photo.'), findsOneWidget);
      expect(fake.docs, isEmpty);
      await _tap(tester, find.byKey(const Key('national_id-back')));
      await _tap(tester, find.byKey(const Key('save-identity')));
      expect(fake.docs, {'NATIONAL_ID': 'PENDING'});
      expect(
        fake.backend.bodies['/v1/driver/documents']!.containsKey(
          'document_number',
        ),
        isFalse,
      );

      await _tap(tester, find.byKey(const Key('driving_licence-front')));
      await _tap(tester, find.byKey(const Key('driving_licence-back')));
      await _enter(tester, 'licence-number', 'AA-123456');
      await _enter(tester, 'licence-class', '4');
      await _tap(tester, find.byKey(const Key('licence-expiry')));
      await _confirmDate(tester);
      await _tap(tester, find.byKey(const Key('save-licence')));
      expect(fake.docs['DRIVING_LICENCE'], 'PENDING');
      final licence = fake.backend.bodies['/v1/driver/documents']!;
      expect(licence['licence_class'], '4');
      expect(licence['expires_on'], isA<String>());
      await _back(tester);

      // DS-08 vehicle: values above the category maximum are refused on the device.
      await _tap(tester, find.byKey(const Key('step-vehicle')));
      await _tap(tester, find.byKey(const Key('category-PICKUP')));
      await _enter(tester, 'make', 'Toyota');
      await _enter(tester, 'model', 'Hilux');
      await _enter(tester, 'colour', 'White');
      await _enter(tester, 'plate-code', '3');
      await _enter(tester, 'plate-number', 'B12345');
      await _enter(tester, 'capacity', '1200');
      await _enter(tester, 'length', '180');
      await _enter(tester, 'width', '140');
      await _enter(tester, 'height', '150');
      await _tap(tester, find.byKey(const Key('save-vehicle')));
      expect(find.text('At most 1000.'), findsOneWidget);
      expect(fake.vehicle, isNull);
      await _enter(tester, 'capacity', '900');
      await _tap(tester, find.byKey(const Key('save-vehicle')));
      expect(fake.vehicle!['category_code'], 'PICKUP');
      expect(fake.vehicle!['plate_region'], 'AA');
      expect(fake.vehicle!['capacity_kg'], 900);

      // DS-09 documents (insurance and inspection ask for the expiry) and photos.
      await _tap(tester, find.byKey(const Key('step-vehicleFiles')));
      for (final type in OnboardingFake.pickupDocs) {
        await _tap(tester, find.byKey(Key('doc-$type')));
        if (type != 'LIBRE') await _confirmDate(tester);
      }
      expect(fake.vehicleDocs.keys, unorderedEquals(OnboardingFake.pickupDocs));
      for (final angle in OnboardingFake.pickupPhotos) {
        await _tap(tester, find.byKey(Key('photo-$angle')));
      }
      expect(fake.photos, OnboardingFake.pickupPhotos.toSet());
      await _back(tester);

      // DS-11 review and submit.
      await _tap(tester, find.byKey(const Key('review-submit')));
      expect((await _button(tester, 'submit-application')).onPressed, isNull);
      await _tap(tester, find.byKey(const Key('truthful-checkbox')));
      await _tap(tester, find.byKey(const Key('goods-checkbox')));
      await _tap(tester, find.byKey(const Key('submit-application')));
      expect(fake.status, 'PENDING_REVIEW');
      expect(find.byKey(const Key('status-PENDING_REVIEW')), findsOneWidget);
      expect(
        find.text(
          'We review applications within 48 hours. We will let you know the result.',
        ),
        findsOneWidget,
      );
      expect(find.byKey(const Key('review-submit')), findsNothing);
      // Every upload went to storage before being attached.
      expect(fake.calls.where((c) => c == 'PUT storage').length, 1 + 4 + 3 + 5);
    },
  );

  testWidgets('blurry photos can be retaken (DS-07)', (tester) async {
    final env = await _launch(tester, blurryShots: 1);
    await _tap(tester, find.byKey(const Key('step-identity')));
    await _tap(tester, find.byKey(const Key('national_id-front')));
    expect(find.text('Photo looks blurry'), findsOneWidget);
    await _tap(tester, find.byKey(const Key('retake')));
    expect(env.camera.taken, 2);
    expect(find.text('Photo looks blurry'), findsNothing);
  });

  testWidgets('changes requested shows the reasons (DS-12)', (tester) async {
    await _launch(
      tester,
      setup: (fake) {
        fake
          ..status = 'CHANGES_REQUESTED'
          ..statusReason = 'Please retake the ID.'
          ..selfie = true
          ..docs['NATIONAL_ID'] = 'REJECTED'
          ..docNotes['NATIONAL_ID'] = ('BLURRY_IMAGE', 'Retake in daylight.');
      },
    );
    expect(find.byKey(const Key('status-CHANGES_REQUESTED')), findsOneWidget);
    expect(find.text('Please retake the ID.'), findsOneWidget);
    expect(
      find.text('The photo is blurry. — Retake in daylight.'),
      findsOneWidget,
    );
  });

  testWidgets('a taken plate is explained (TC-DRV-005)', (tester) async {
    await _launch(tester);
    await _tap(tester, find.byKey(const Key('step-vehicle')));
    await _tap(tester, find.byKey(const Key('category-PICKUP')));
    for (final (key, value) in [
      ('make', 'Toyota'),
      ('model', 'Hilux'),
      ('colour', 'White'),
      ('plate-code', '3'),
      ('plate-number', 'B00001'),
      ('capacity', '900'),
      ('length', '180'),
      ('width', '140'),
      ('height', '150'),
    ]) {
      await _enter(tester, key, value);
    } // fmt: skip
    await _tap(tester, find.byKey(const Key('save-vehicle')));
    expect(
      find.text(
        'This plate is already registered. Contact support if it is yours.',
      ),
      findsOneWidget,
    );
  });

  testWidgets('rejected application shows the reason and support', (
    tester,
  ) async {
    await _launch(
      tester,
      setup: (fake) => fake
        ..status = 'REJECTED'
        ..statusReason = 'SUSPECTED_FRAUD',
    );
    expect(find.text('Application not approved'), findsOneWidget);
    expect(find.text('The document could not be verified.'), findsOneWidget);
    expect(find.text('Support: +251911000000'), findsOneWidget);
    expect(find.byKey(const Key('step-selfie')), findsOneWidget);
    expect(find.byKey(const Key('review-submit')), findsNothing);
  });

  test('sharpness separates sharp edges from flat images', () {
    final flat = img.Image(width: 64, height: 64)
      ..clear(img.ColorRgb8(128, 128, 128));
    final sharp = img.Image(width: 64, height: 64);
    for (var y = 0; y < 64; y++) {
      for (var x = 0; x < 64; x++) {
        final on = (x ~/ 4 + y ~/ 4).isEven;
        sharp.setPixelRgb(x, y, on ? 255 : 0, on ? 255 : 0, on ? 255 : 0);
      }
    }
    expect(sharpness(img.encodePng(flat)), lessThan(blurThreshold));
    expect(sharpness(img.encodePng(sharp)), greaterThan(blurThreshold));
  });
}
