import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_driver/main.dart';

import 'onboarding_fake.dart';

final _config = AppConfig.parse(flavor: 'dev');

Future<FakeBackend> _launch(
  WidgetTester tester, {
  FakeBackend? backend,
  Locale? locale,
  bool signedIn = false,
}) async {
  final fake = backend ?? FakeBackend();
  OnboardingFake(fake); // the signed-in home loads the onboarding checklist
  final store = TokenStore(fake.kv, TelalakiApp.driver);
  await store.writeLanguage('en');
  if (signedIn) {
    await store.writeTokens(
      StoredTokens(
        accessToken: 'access',
        refreshToken: 'refresh-token-value-000000',
        accessExpiresAt: DateTime.now().add(const Duration(minutes: 10)),
      ),
    );
  }
  final controller = fake.controller(TelalakiApp.driver);
  await tester.pumpWidget(
    DriverApp(config: _config, controller: controller, locale: locale),
  );
  await tester.runAsync(controller.start);
  await tester.pumpAndSettle();
  return fake;
}

Future<void> _settle(WidgetTester tester) async {
  await tester.runAsync(
    () => Future<void>.delayed(const Duration(milliseconds: 20)),
  );
  await tester.pumpAndSettle();
}

Future<void> _tap(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.pumpAndSettle();
  await tester.tap(finder);
  await _settle(tester);
}

void main() {
  testWidgets('driver signs in and registers personal details (DS-03/04/06)', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1080, 2400);
    addTearDown(tester.view.resetPhysicalSize);
    final fake = await _launch(tester);
    await tester.enterText(find.byKey(const Key('phone-field')), '0911234567');
    await _settle(tester);
    await _tap(tester, find.widgetWithText(FilledButton, 'Continue'));
    expect(fake.bodies['/v1/auth/otp/request']!['app'], 'DRIVER');
    await tester.enterText(find.byKey(const Key('code-field')), '123456');
    await _settle(tester);

    expect(find.text('Personal details'), findsOneWidget);
    await _tap(tester, find.byKey(const Key('terms-checkbox')));
    await _tap(tester, find.widgetWithText(FilledButton, 'Continue'));
    expect(find.text('Choose your date of birth.'), findsOneWidget);
    expect(find.text('Enter an Ethiopian mobile number.'), findsOneWidget);
    expect(fake.bodies.containsKey('/v1/driver/profile'), isFalse);

    await tester.enterText(find.byKey(const Key('name-field')), 'ሰላም ተስፋዬ');
    await tester.enterText(
      find.byKey(const Key('contact-name-field')),
      'Tigist Alemu',
    );
    await tester.enterText(
      find.byKey(const Key('contact-phone-field')),
      '0922000000',
    );
    await _tap(tester, find.byKey(const Key('birth-date')));
    await _tap(tester, find.text('OK'));
    await _tap(tester, find.widgetWithText(FilledButton, 'Continue'));

    final body = fake.bodies['/v1/driver/profile']!;
    expect(body['full_name'], 'ሰላም ተስፋዬ');
    expect(body['city_id'], FakeBackend.cityId); // the only active city
    expect(body['emergency_contact_phone'], '+251922000000');
    final born = DateTime.parse(body['date_of_birth']! as String);
    final now = DateTime.now();
    expect(born.year, now.year - 21);
    // DS-05: the onboarding checklist is the next step.
    expect(find.byKey(const Key('status-REGISTERED')), findsOneWidget);
  });

  testWidgets('Amharic strings', (tester) async {
    await _launch(tester, locale: const Locale('am'));
    expect(find.text('ስልክ ቁጥርዎን ያስገቡ'), findsOneWidget);
  });

  testWidgets('registered driver opens the onboarding checklist', (
    tester,
  ) async {
    final fake = FakeBackend(profileStatus: 'DRIVER_REGISTERED')
      ..fullName = 'Selam';
    await _launch(tester, backend: fake, signedIn: true);
    expect(find.byKey(const Key('status-REGISTERED')), findsOneWidget);
    expect(find.byKey(const Key('step-selfie')), findsOneWidget);
  });
}
