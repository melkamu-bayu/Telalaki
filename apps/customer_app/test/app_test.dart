import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_customer/main.dart';

import 'booking_fake.dart';

final _config = AppConfig.parse(flavor: 'dev');

Future<FakeBackend> _launch(
  WidgetTester tester, {
  FakeBackend? backend,
  Locale? locale,
  String? language = 'en',
  bool signedIn = false,
}) async {
  final fake = backend ?? FakeBackend();
  if (fake.extra == null) BookingFake(fake);
  final store = TokenStore(fake.kv, TelalakiApp.customer);
  if (language != null) await store.writeLanguage(language);
  if (signedIn) {
    await store.writeTokens(
      StoredTokens(
        accessToken: 'access',
        refreshToken: 'refresh-token-value-000000',
        accessExpiresAt: DateTime.now().add(const Duration(minutes: 10)),
      ),
    );
  }
  final controller = fake.controller(TelalakiApp.customer);
  await tester.pumpWidget(
    CustomerApp(config: _config, controller: controller, locale: locale),
  );
  await tester.runAsync(controller.start);
  await tester.pumpAndSettle();
  return fake;
}

Future<void> _tapAndSettle(WidgetTester tester, Finder finder) async {
  await tester.ensureVisible(finder);
  await tester.tap(finder);
  await tester.runAsync(
    () => Future<void>.delayed(const Duration(milliseconds: 20)),
  );
  await tester.pumpAndSettle();
}

Future<void> _enter(WidgetTester tester, Key key, String text) async {
  await tester.enterText(find.byKey(key), text);
  await tester.runAsync(
    () => Future<void>.delayed(const Duration(milliseconds: 20)),
  );
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('first launch: language, phone, code, profile, home, logout', (
    tester,
  ) async {
    tester.view.physicalSize = const Size(1080, 2400); // 360 dp phone
    addTearDown(tester.view.resetPhysicalSize);
    final fake = await _launch(tester, language: null);
    expect(find.text('Choose your language'), findsOneWidget);
    await _tapAndSettle(tester, find.text('English'));
    await _tapAndSettle(tester, find.text('Continue'));

    expect(find.text('Enter your phone number'), findsOneWidget);
    final continueButton = find.widgetWithText(FilledButton, 'Continue');
    expect(tester.widget<FilledButton>(continueButton).onPressed, isNull);
    await _enter(tester, const Key('phone-field'), '0911234567');
    expect(find.text('911 234 567'), findsOneWidget);
    await _tapAndSettle(tester, continueButton);
    expect(fake.bodies['/v1/auth/otp/request']!['phone'], '+251911234567');

    expect(find.text('We sent a code to +251 911 234 567'), findsOneWidget);
    await _enter(tester, const Key('code-field'), '000000');
    expect(find.text('Wrong code. 4 attempts left.'), findsOneWidget);
    await _enter(tester, const Key('code-field'), '123456');
    final device = fake.bodies['/v1/auth/otp/verify']!['device']! as Map;
    expect(device['platform'], 'ANDROID');
    expect((device['install_id']! as String).length, 32);

    expect(find.text('Your details'), findsOneWidget);
    await _enter(tester, const Key('name-field'), '  Abebe   Kebede ');
    await _tapAndSettle(tester, find.byKey(const Key('terms-checkbox')));
    await _tapAndSettle(tester, find.text('Start'));
    final profile = fake.bodies['/v1/customer/profile']!;
    expect(profile['full_name'], 'Abebe Kebede');
    expect(profile['accepted_terms_version'], 'draft-2026-12');

    expect(find.text('Hello, Abebe Kebede'), findsOneWidget);
    await _tapAndSettle(tester, find.byTooltip('Log out'));
    expect(find.text('Enter your phone number'), findsOneWidget);
    expect(fake.paths, contains('POST /v1/auth/logout'));
    expect(
      await TokenStore(fake.kv, TelalakiApp.customer).readTokens(),
      isNull,
    );
  });

  testWidgets('Amharic is the language screen default text', (tester) async {
    await _launch(tester, language: null, locale: const Locale('am'));
    expect(find.text('ቋንቋ ይምረጡ'), findsOneWidget);
  });

  testWidgets('a stored session opens home directly', (tester) async {
    final fake = FakeBackend(profileStatus: 'COMPLETE')..fullName = 'Abebe';
    await _launch(tester, backend: fake, signedIn: true);
    expect(find.text('Hello, Abebe'), findsOneWidget);
  });

  testWidgets('outdated app must update (TC-CUS-038)', (tester) async {
    await _launch(tester, backend: FakeBackend(minVersion: '9.0.0'));
    expect(find.text('Update required'), findsOneWidget);
  });

  testWidgets('suspended account is blocked (FR-AUTH-10)', (tester) async {
    await _launch(
      tester,
      backend: FakeBackend(userStatus: 'SUSPENDED'),
      signedIn: true,
    );
    expect(find.text('Account suspended'), findsOneWidget);
    expect(find.text('Support: +251 911 000 000'), findsOneWidget);
  });

  testWidgets('registration waits for published legal texts', (tester) async {
    await _launch(
      tester,
      backend: FakeBackend(termsVersion: null),
      signedIn: true,
    );
    expect(
      find.text(
        'Registration opens once the Terms of Service and Privacy Notice are published.',
      ),
      findsOneWidget,
    );
    final start = find.widgetWithText(FilledButton, 'Start');
    expect(tester.widget<FilledButton>(start).onPressed, isNull);
  });
}
