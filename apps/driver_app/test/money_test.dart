import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_driver/main.dart';

import 'money_fake.dart';
import 'onboarding_fake.dart';

final _config = AppConfig.parse(flavor: 'dev');

/// An approved driver on the welcome screen with its account menu.
Future<MoneyFake> _launch(WidgetTester tester) async {
  tester.view.physicalSize = const Size(1080, 2400);
  addTearDown(tester.view.resetPhysicalSize);
  final backend = FakeBackend(profileStatus: 'DRIVER_REGISTERED');
  OnboardingFake(backend).status = 'ACTIVE';
  final money = MoneyFake(backend);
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
  await tester.pumpWidget(DriverApp(config: _config, controller: controller));
  await tester.runAsync(controller.start);
  await _settle(tester);
  return money;
}

Future<void> _settle(WidgetTester tester) async {
  for (var i = 0; i < 6; i++) {
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 20)),
    );
    await tester.pump(const Duration(milliseconds: 100));
  }
}

Future<void> _tap(WidgetTester tester, Finder finder) async {
  if (finder.evaluate().isEmpty) {
    await tester.scrollUntilVisible(
      finder,
      300,
      scrollable: find.byType(Scrollable).last,
    );
  }
  await tester.ensureVisible(finder.last);
  await tester.pump(const Duration(milliseconds: 500));
  await tester.tap(finder.last);
  await _settle(tester);
}

Future<void> _enter(WidgetTester tester, String key, String text) async {
  await tester.enterText(find.byKey(Key(key)), text);
  await _settle(tester);
}

bool _enabled(WidgetTester tester, String key) =>
    tester
        .widget<FilledButton>(
          find.descendant(
            of: find.byKey(Key(key)),
            matching: find.byType(FilledButton),
          ),
        )
        .onPressed !=
    null;

void main() {
  testWidgets('earnings by period with the per-trip breakdown', (tester) async {
    final money = await _launch(tester);
    await _tap(tester, find.byKey(const Key('menu-earnings')));
    expect(find.text('807.50 ETB'), findsWidgets);
    expect(money.earningsQueries.single['period'], 'today');
    await _tap(tester, find.text('This week'));
    expect(money.earningsQueries.last['period'], 'week');
    expect(
      tester.widget<Text>(find.byKey(const Key('earnings-net'))).data,
      '1,190.00 ETB',
    );
    await _tap(tester, find.text('TL-24-000123'));
    expect(find.text('− 142.50 ETB'), findsWidgets);
    expect(find.textContaining('Cash trip'), findsOneWidget);
  });

  testWidgets('wallet: owed balance, blocked state, statement, no top-up', (
    tester,
  ) async {
    final money = await _launch(tester);
    money
      ..balance = -250000
      ..walletState = 'BLOCKED';
    await _tap(tester, find.byKey(const Key('menu-wallet')));
    expect(
      tester.widget<Text>(find.byKey(const Key('wallet-balance'))).data,
      '-2,500.00 ETB',
    );
    expect(find.text('You owe Telalaki this amount.'), findsOneWidget);
    expect(find.textContaining('cannot go online'), findsOneWidget);
    expect(
      tester.widget<OutlinedButton>(find.byKey(const Key('top-up'))).onPressed,
      isNull,
    );
    expect(find.text('Commission TL-24-000123'), findsOneWidget);
  });

  testWidgets('payouts: add a method with a code, cooling, then request once', (
    tester,
  ) async {
    final money = await _launch(tester);
    await _tap(tester, find.byKey(const Key('menu-payouts')));
    expect(find.text('Add a payout method first.'), findsOneWidget);
    expect(_enabled(tester, 'request-payout'), isFalse);

    await _tap(tester, find.byKey(const Key('add-method')));
    await _enter(tester, 'account-name', 'Selam Tesfaye');
    await _enter(tester, 'account-number', '0911234567');
    await _tap(tester, find.byKey(const Key('send-method-code')));
    expect(money.challenge, isNotNull);
    await _enter(tester, 'method-code', '000000');
    await _tap(tester, find.byKey(const Key('save-method')));
    expect(find.text('The code is not correct.'), findsOneWidget);
    await _enter(tester, 'method-code', '123456');
    await _tap(tester, find.byKey(const Key('save-method')));

    // Back on payouts: the new method waits 24 h.
    expect(find.textContaining('telebirr'), findsOneWidget);
    expect(find.textContaining('••4567'), findsOneWidget);
    expect(find.textContaining('Usable from'), findsOneWidget);
    expect(find.textContaining('24 hours after it was added'), findsOneWidget);

    // A day later the payout can be requested, once.
    money.methods.single['usable_from'] = DateTime.now()
        .subtract(const Duration(minutes: 1))
        .toUtc()
        .toIso8601String();
    await tester.drag(find.byType(ListView).last, const Offset(0, 400));
    await tester.pump(const Duration(seconds: 1));
    await _settle(tester);
    expect(_enabled(tester, 'request-payout'), isTrue);
    await _tap(tester, find.byKey(const Key('request-payout')));
    await _tap(tester, find.byKey(const Key('confirm-payout')));
    expect(money.payoutKeys, hasLength(1));
    expect(find.text('1,200.00 ETB · Requested'), findsOneWidget);
    expect(find.text('You can request one payout a day.'), findsOneWidget);
  });

  testWidgets('performance and job history', (tester) async {
    await _launch(tester);
    await _tap(tester, find.byKey(const Key('menu-performance')));
    expect(find.text('★ 4.55'), findsOneWidget);
    expect(find.text('90%'), findsOneWidget);
    expect(find.textContaining('You cancel many jobs'), findsOneWidget);
    await tester.pageBack();
    await _settle(tester);
    await _tap(tester, find.byKey(const Key('menu-jobs')));
    expect(find.text('Merkato → Saris'), findsOneWidget);
    expect(find.text('807.50 ETB'), findsOneWidget);
  });
}
