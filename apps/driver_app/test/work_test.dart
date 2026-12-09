import 'package:flutter_test/flutter_test.dart';
import 'package:http/testing.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_driver/main.dart';
import 'package:telalaki_driver/onboarding/capture.dart';
import 'package:telalaki_driver/onboarding/onboarding_api.dart';
import 'package:telalaki_driver/work/job_screen.dart' show jobRefresh;
import 'package:telalaki_driver/work/location.dart';
import 'package:telalaki_driver/work/outbox.dart';
import 'package:telalaki_driver/work/work_api.dart';
import 'package:telalaki_driver/work/work_screen.dart';

import 'onboarding_fake.dart';
import 'work_fake.dart';

final _config = AppConfig.parse(flavor: 'dev');

class _Env {
  _Env(this.onboarding, this.work, this.gps, this.dialer, this.camera);
  final OnboardingFake onboarding;
  final WorkFake work;
  final outbox = MemoryOutboxStore();
  final tracker = FakeTracker();
  final notifications = FakeNotificationPermission();
  var now = DateTime(2026, 12, 6, 9);
  late FakeBackend backend;
  final FakeGps gps;
  final FakeDialer dialer;
  final FakeCamera camera;
}

/// An approved driver on the work screen.
Future<_Env> _launch(WidgetTester tester, {bool consented = true}) async {
  tester.view.physicalSize = const Size(1080, 2400);
  addTearDown(tester.view.resetPhysicalSize);
  final backend = FakeBackend(profileStatus: 'DRIVER_REGISTERED');
  final onboarding = OnboardingFake(backend)..status = 'ACTIVE';
  final env = _Env(
    onboarding,
    WorkFake(backend),
    FakeGps(),
    FakeDialer(),
    FakeCamera(),
  );
  env.backend = backend;
  final store = TokenStore(backend.kv, TelalakiApp.driver);
  await store.writeLanguage('en');
  if (consented) await store.writeSetting('location_consent', 'v1');
  await store.writeTokens(
    StoredTokens(
      accessToken: 'access',
      refreshToken: 'refresh-token-value-000000',
      accessExpiresAt: DateTime.now().add(const Duration(minutes: 10)),
    ),
  );
  await _start(tester, env);
  return env;
}

/// Starts the app (again, after a restart: same server, same device storage).
Future<void> _start(
  WidgetTester tester,
  _Env env, {
  bool openWork = true,
}) async {
  final controller = env.backend.controller(TelalakiApp.driver);
  final onboarding = env.onboarding;
  await tester.pumpWidget(
    DriverApp(
      config: _config,
      controller: controller,
      overrides: [
        photoSourceProvider.overrideWithValue(env.camera),
        blurCheckProvider.overrideWithValue((_) async => false),
        uploaderProvider.overrideWithValue(
          (c) => FileUploader(
            authorized: c.authorized,
            storageClient: MockClient(onboarding.storage),
          ),
        ),
        fixSourceProvider.overrideWithValue(env.gps),
        dialerProvider.overrideWithValue(env.dialer),
        outboxStoreProvider.overrideWithValue(env.outbox),
        locationTrackerProvider.overrideWithValue(env.tracker),
        notificationPermissionProvider.overrideWithValue(env.notifications),
        clockProvider.overrideWithValue(() => env.now),
      ],
    ),
  );
  await tester.runAsync(controller.start);
  await _settle(tester);
  if (!openWork) return;
  await _tap(tester, find.byKey(const Key('go-to-work')));
  if (env.work.status == null) {
    expect(find.text('You are offline'), findsOneWidget);
  }
}

/// Ends the test with the screens (and their timers) disposed.
Future<void> _close(WidgetTester tester) async {
  await tester.pumpWidget(const SizedBox());
  await tester.pump(const Duration(seconds: 1));
}

Future<void> _settle(WidgetTester tester) async {
  for (var i = 0; i < 6; i++) {
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 20)),
    );
    await tester.pump(const Duration(milliseconds: 100));
  }
}

/// One heartbeat: the 10 s timer fires and its calls complete.
Future<void> _heartbeat(WidgetTester tester) async {
  await tester.pump(workTick);
  await _settle(tester);
}

Future<void> _reveal(WidgetTester tester, Finder finder) async {
  if (finder.evaluate().isNotEmpty) return;
  final list = find
      .descendant(
        of: find.byType(ListView).last,
        matching: find.byType(Scrollable),
      )
      .first;
  for (final delta in [300.0, -300.0]) {
    try {
      await tester.scrollUntilVisible(finder, delta, scrollable: list);
      return;
    } on StateError {
      continue;
    }
  }
}

Future<void> _tap(WidgetTester tester, Finder finder) async {
  await _reveal(tester, finder);
  final f = finder.last;
  await tester.ensureVisible(f);
  await tester.pump(const Duration(milliseconds: 500));
  await tester.tap(f);
  await _settle(tester);
}

Future<void> _enter(WidgetTester tester, Finder finder, String text) async {
  await _reveal(tester, finder);
  final f = finder.last;
  await tester.ensureVisible(f);
  await tester.pump(const Duration(milliseconds: 500));
  await tester.enterText(f, text);
  await _settle(tester);
}

bool _enabled(WidgetTester tester, Key key) =>
    tester
        .widget<FilledButton>(
          find.descendant(
            of: find.byKey(key).last,
            matching: find.byType(FilledButton),
          ),
        )
        .onPressed !=
    null;

Future<String?> _status(WidgetTester tester) async {
  await _reveal(tester, find.byKey(const Key('job-status')));
  return tester.widget<Text>(find.byKey(const Key('job-status'))).data;
}

Future<void> _online(WidgetTester tester, _Env env) async {
  await _tap(tester, find.byKey(const Key('online')));
  expect(env.work.online, isTrue);
  expect(find.text('You are online'), findsOneWidget);
}

Future<void> _acceptOffer(WidgetTester tester, _Env env) async {
  env.work.offered = true;
  await _heartbeat(tester);
  expect(find.byKey(const Key('offer')), findsOneWidget);
  await _tap(tester, find.byKey(const Key('accept')));
  expect(await _status(tester), 'Go to pickup');
}

void main() {
  testWidgets(
    'cash job: online, offer, geofence, pickup photos, code, cash, rating',
    (tester) async {
      final env = await _launch(tester);

      // Not eligible: the reasons are shown and the driver stays offline.
      env.work.ineligible = ['WALLET_BLOCKED'];
      await _tap(tester, find.byKey(const Key('online')));
      expect(env.work.online, isFalse);
      expect(
        find.text('Your wallet balance is blocked. Settle it with Telalaki.'),
        findsOneWidget,
      );
      env.work.ineligible = const [];

      // Online: the position is reported at once and on every heartbeat.
      await _online(tester, env);
      expect(env.work.pings, hasLength(1));
      expect(env.work.pings.single['heading_deg'], 90);
      expect(find.byKey(const Key('waiting')), findsOneWidget);
      await _heartbeat(tester);
      expect(env.work.pings, hasLength(2));

      // An offer: areas, earnings and goods, no address yet.
      env.work.offered = true;
      await _heartbeat(tester);
      expect(find.text('807.50 ETB'), findsOneWidget);
      expect(find.text('Pickup: Merkato (1.8 km away)'), findsOneWidget);
      expect(find.textContaining('180 × 85 × 80 cm'), findsOneWidget);
      expect(find.textContaining('Merkato, Anwar mosque'), findsNothing);
      await _tap(tester, find.byKey(const Key('accept')));
      expect(env.work.acceptKeys.single, matches(RegExp(r'^[0-9a-f-]{36}$')));
      expect(await _status(tester), 'Go to pickup');
      expect(find.text('Merkato, Anwar mosque'), findsOneWidget);

      // Calling the customer opens the dialler.
      await _tap(tester, find.byKey(const Key('call')));
      expect(env.dialer.called.single, '+251911234567');

      // Too far with a good fix: refused, no way around it.
      await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
      expect(find.textContaining('Arrive within 300 m.'), findsOneWidget);
      expect(find.byKey(const Key('override-reason')), findsNothing);
      // Poor fix: the driver may arrive by saying where they are.
      env.gps.accuracy = 250;
      await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
      await _enter(
        tester,
        find.byKey(const Key('override-reason')),
        'At the blue gate behind the mosque',
      );
      await _tap(tester, find.byKey(const Key('arrive-anyway')));
      expect(await _status(tester), 'At pickup');
      final arrival = env.work.events.single;
      expect(
        (arrival['payload']! as Map)['geofence_override_reason'],
        'At the blue gate behind the mosque',
      );

      await _tap(tester, find.byKey(const Key('event-START_LOADING')));
      expect(await _status(tester), 'Loading');

      // Pickup needs photos.
      env.gps
        ..at = pickupAt
        ..accuracy = 8;
      await _tap(tester, find.byKey(const Key('event-PICKED_UP')));
      expect(_enabled(tester, const Key('submit-proof')), isFalse);
      await _tap(tester, find.byKey(const Key('take-photo')));
      expect(find.text('1 photo'), findsOneWidget);
      await _tap(tester, find.byKey(const Key('submit-proof')));
      expect(await _status(tester), 'Delivering');
      final picked = env.work.events.last;
      expect((picked['payload']! as Map)['photo_file_ids'], hasLength(1));
      expect(env.onboarding.uploads.values, contains('PICKUP_PHOTO'));

      // Drop-off: now the receiver is the contact.
      env.gps.at = dropoffAt;
      expect(find.text('Mulu Alemu'), findsOneWidget);
      await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_DROPOFF')));
      expect(await _status(tester), 'At drop-off');

      // Delivery: a wrong code keeps the sheet open with the attempts left.
      await _tap(tester, find.byKey(const Key('event-DELIVERED')));
      await _tap(tester, find.byKey(const Key('take-photo')));
      await _enter(tester, find.byKey(const Key('delivery-code')), '1111');
      await _tap(tester, find.byKey(const Key('submit-proof')));
      expect(find.text('Wrong code. 4 attempts left.'), findsOneWidget);
      await _enter(tester, find.byKey(const Key('delivery-code')), '4821');
      await _tap(tester, find.byKey(const Key('submit-proof')));
      expect(await _status(tester), 'Delivered');
      final delivered = env.work.events.last['payload']! as Map;
      expect(delivered['receiver_name'], 'Mulu Alemu');
      expect(delivered['delivery_code'], '4821');

      // Cash: the full amount completes the trip.
      await _tap(tester, find.byKey(const Key('confirm-cash')));
      expect(env.work.cashReports.single['amount'], {
        'amount': 95000,
        'currency': 'ETB',
      });
      expect(env.work.cashReports.single['key'], isNotNull);
      expect(await _status(tester), 'Completed');

      // Rating the customer, then back to work.
      await _tap(tester, find.byKey(const Key('star-5')));
      await _tap(tester, find.text('Ready on time'));
      await _tap(tester, find.byKey(const Key('send-rating')));
      expect(env.work.rating!['stars'], 5);
      expect(env.work.rating!['tags'], ['READY_ON_TIME']);
      await _tap(tester, find.byKey(const Key('back-to-work')));
      expect(find.text('You are online'), findsOneWidget);

      // Leaving the work screen goes offline.
      await tester.pageBack();
      await _settle(tester);
      expect(env.work.online, isFalse);
      await _close(tester);
    },
  );

  testWidgets('decline with a reason; no-show needs two logged calls', (
    tester,
  ) async {
    final env = await _launch(tester);
    await _online(tester, env);

    env.work.offered = true;
    await _heartbeat(tester);
    await _tap(tester, find.byKey(const Key('decline')));
    await _tap(tester, find.byKey(const Key('decline-TOO_FAR')));
    expect(env.work.declines.single, 'TOO_FAR');
    expect(find.byKey(const Key('offer')), findsNothing);

    await _acceptOffer(tester, env);
    env.gps.at = pickupAt;
    await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
    expect(await _status(tester), 'At pickup');

    // One call is not enough.
    await _tap(tester, find.byKey(const Key('call')));
    await _tap(tester, find.byKey(const Key('event-CUSTOMER_NO_SHOW')));
    expect(find.textContaining('called the customer 1 times'), findsOneWidget);
    await _tap(tester, find.byKey(const Key('confirm-no-show')));
    expect(
      find.text('Call the customer at least twice from the app first.'),
      findsOneWidget,
    );
    await _tap(tester, find.byKey(const Key('call')));
    await _tap(tester, find.byKey(const Key('event-CUSTOMER_NO_SHOW')));
    await _tap(tester, find.byKey(const Key('confirm-no-show')));
    expect(await _status(tester), 'Cancelled');
    final calls = (env.work.events.last['payload']! as Map)['call_attempts'];
    expect(calls, hasLength(2));
    expect(find.byKey(const Key('back-to-work')), findsOneWidget);
    await _close(tester);
  });

  testWidgets('a different cash amount needs a note and goes to support', (
    tester,
  ) async {
    final env = await _launch(tester);
    await _online(tester, env);
    await _acceptOffer(tester, env);
    // Jump to an open cash confirmation.
    env.work
      ..status = 'DELIVERED'
      ..cashOpen = true
      ..canRate = true;
    await tester.drag(find.byType(ListView).last, const Offset(0, 400));
    await tester.pump(const Duration(seconds: 1));
    await _settle(tester);
    expect(find.text('Collect 950.00 ETB'), findsOneWidget);
    await _enter(tester, find.byKey(const Key('cash-amount')), '900');
    expect(_enabled(tester, const Key('confirm-cash')), isFalse);
    await _enter(
      tester,
      find.byKey(const Key('cash-note')),
      'Customer paid 900 only',
    );
    await _tap(tester, find.byKey(const Key('confirm-cash')));
    expect(env.work.cashReports.single['note'], 'Customer paid 900 only');
    await _reveal(
      tester,
      find.text('The different amount was sent to support for review.'),
    );
    expect(
      find.text('The different amount was sent to support for review.'),
      findsOneWidget,
    );
    await _close(tester);
  });

  testWidgets('location permission off: cannot go online', (tester) async {
    final env = await _launch(tester);
    env.gps.failure = FixFailure.denied;
    await _tap(tester, find.byKey(const Key('online')));
    expect(env.work.online, isFalse);
    expect(find.textContaining('Location permission is off'), findsOneWidget);
    await _close(tester);
  });

  // Samsung A54, 2026-12-09: waiting for a first fix before going online failed after
  // 15 s indoors with the screen off. Permission is required; a fix is not.
  testWidgets('no GPS fix yet: online anyway, and the problem is shown', (
    tester,
  ) async {
    final env = await _launch(tester);
    env.gps.failure = FixFailure.unavailable;
    await _online(tester, env);
    expect(
      find.text('Your location could not be found. Try again in the open.'),
      findsOneWidget,
    );
    expect(env.work.pings, isEmpty);
    // The first position arrives later and is sent; the message goes away.
    env.tracker.emit(9.0108, 38.7108);
    await _heartbeat(tester);
    expect(env.work.pings.last['lat'], 9.0108);
    expect(
      find.text('Your location could not be found. Try again in the open.'),
      findsNothing,
    );
    await _close(tester);
  });

  testWidgets('steps taken without network are kept, in order, and sent once', (
    tester,
  ) async {
    final env = await _launch(tester);
    await _online(tester, env);
    await _acceptOffer(tester, env);
    env.gps.at = pickupAt;

    // The network drops: the driver keeps working.
    env.work.down = true;
    await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
    expect(await _status(tester), 'At pickup');
    expect(find.text('Saved – waiting for network'), findsOneWidget);
    // Cancelling and no-show are decided online only.
    expect(find.byKey(const Key('event-DRIVER_CANCEL')), findsNothing);
    expect(find.byKey(const Key('event-CUSTOMER_NO_SHOW')), findsNothing);
    await _tap(tester, find.byKey(const Key('event-START_LOADING')));
    await _tap(tester, find.byKey(const Key('event-PICKED_UP')));
    await _tap(tester, find.byKey(const Key('take-photo')));
    await _tap(tester, find.byKey(const Key('submit-proof')));
    expect(await _status(tester), 'Delivering');
    expect(find.text('Saved – waiting for network'), findsNWidgets(3));
    expect(env.work.events, isEmpty);
    expect(env.outbox.saved, hasLength(3));
    expect(env.outbox.photos, hasLength(1));

    // Still down at the next sync: nothing is lost or reordered.
    await tester.pump(jobRefresh);
    await _settle(tester);
    expect(env.outbox.saved, hasLength(3));

    // Back online; the first answer is lost after the server applied it.
    env.work
      ..down = false
      ..loseNextReply = true;
    await tester.pump(jobRefresh);
    await _settle(tester);
    expect(env.work.events, hasLength(1));
    await tester.pump(jobRefresh);
    await _settle(tester);
    expect(
      [for (final e in env.work.events) e['type']],
      ['ARRIVED_AT_PICKUP', 'START_LOADING', 'PICKED_UP'],
    );
    expect(env.work.eventIds, hasLength(3));
    final picked = env.work.events.last['payload']! as Map;
    expect(picked['photo_file_ids'], hasLength(1));
    expect(env.onboarding.uploads.values, contains('PICKUP_PHOTO'));
    expect(env.outbox.saved, isEmpty);
    expect(env.outbox.photos, isEmpty);
    expect(find.text('Saved – waiting for network'), findsNothing);
    expect(await _status(tester), 'Delivering');
    await _close(tester);
  });

  testWidgets('saved steps survive the app being closed', (tester) async {
    final env = await _launch(tester);
    await _online(tester, env);
    await _acceptOffer(tester, env);
    env.gps.at = pickupAt;
    env.work.down = true;
    await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
    await _tap(tester, find.byKey(const Key('event-START_LOADING')));
    final saved = [for (final s in env.outbox.saved) s['event_id']];
    final takenAt = env.outbox.saved.first['client_time'];

    // The app is killed, and opened again later with the network back.
    await _close(tester);
    env.work.down = false;
    await _start(tester, env);
    // The open job comes back first, and its saved steps are sent.
    await _settle(tester);
    expect(
      [for (final e in env.work.events) e['event_id']],
      saved,
      reason: 'sent with the ids chosen when the steps were taken',
    );
    expect(env.work.events.first['client_time'], takenAt);
    expect(env.outbox.saved, isEmpty);
    expect(await _status(tester), 'Loading');
    await _close(tester);
  });

  // A54, 2026-12-09: reopened without a network, the app stopped at "Can't
  // connect to Telalaki" and the driver could not reach the open job.
  testWidgets(
    'reopened with no network: the open job and saved steps are there',
    (tester) async {
      final env = await _launch(tester);
      await _online(tester, env);
      await _acceptOffer(tester, env);
      env.gps.at = pickupAt;
      env.work.down = true;
      await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
      await _tap(tester, find.byKey(const Key('event-START_LOADING')));
      final saved = [for (final s in env.outbox.saved) s['event_id']];

      await _close(tester);
      env.backend.offline = true;
      await _start(tester, env);
      await _settle(tester);
      expect(find.text("Can't connect to Telalaki"), findsNothing);
      expect(await _status(tester), 'Loading');
      expect(env.outbox.saved, hasLength(saved.length));
      expect(env.work.events, isEmpty);

      // The network returns: the saved steps go once, with their own ids.
      env.backend.offline = false;
      env.work.down = false;
      await tester.pump(jobRefresh);
      await _settle(tester);
      expect([for (final e in env.work.events) e['event_id']], saved);
      expect(env.outbox.saved, isEmpty);
      expect(await _status(tester), 'Loading');
      await _close(tester);
    },
  );

  // A54, 2026-12-09: one tap on the home screen icon signed the driver out,
  // offline, in the middle of a job.
  Future<void> home(WidgetTester tester) async {
    await tester.pageBack();
    await _settle(tester);
    expect(find.byTooltip('Log out'), findsOneWidget);
  }

  testWidgets('log out asks first; staying keeps the session', (tester) async {
    final env = await _launch(tester);
    await home(tester);
    await _tap(tester, find.byTooltip('Log out'));
    expect(find.byKey(const Key('logout-dialog')), findsOneWidget);
    expect(find.byKey(const Key('logout-open-job')), findsNothing);
    expect(find.byKey(const Key('logout-unsent')), findsNothing);
    await _tap(tester, find.byKey(const Key('logout-stay')));
    expect(find.byTooltip('Log out'), findsOneWidget);
    final store = TokenStore(env.backend.kv, TelalakiApp.driver);
    expect(await tester.runAsync(store.readTokens), isNotNull);

    await _tap(tester, find.byTooltip('Log out'));
    await _tap(tester, find.byKey(const Key('logout-confirm')));
    expect(find.text('Enter your phone number'), findsOneWidget);
    expect(await tester.runAsync(store.readTokens), isNull);
    await _close(tester);
  });

  testWidgets('log out warns about an open job and unsent steps', (
    tester,
  ) async {
    final env = await _launch(tester);
    await _online(tester, env);
    await _acceptOffer(tester, env);
    env.gps.at = pickupAt;
    env.work.down = true;
    await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
    // As on the A54: the app reopened without a network, on the home screen.
    await _close(tester);
    env.backend.offline = true;
    await _start(tester, env, openWork: false);
    await _tap(tester, find.byTooltip('Log out'));
    expect(find.byKey(const Key('logout-open-job')), findsOneWidget);
    expect(find.textContaining('1 step taken offline'), findsOneWidget);
    await _tap(tester, find.byKey(const Key('logout-stay')));
    final store = TokenStore(env.backend.kv, TelalakiApp.driver);
    expect(await tester.runAsync(store.readTokens), isNotNull);
    expect(env.outbox.saved, hasLength(1));
    await _close(tester);
  });

  testWidgets('log out: a refused step is not counted as waiting', (
    tester,
  ) async {
    final env = await _launch(tester);
    await _online(tester, env);
    await _acceptOffer(tester, env);
    env.gps.at = pickupAt;
    env.work.down = true;
    await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
    await _tap(tester, find.byKey(const Key('event-START_LOADING')));
    env.work
      ..status = 'CANCELLED'
      ..down = false;
    await tester.pump(jobRefresh);
    await _settle(tester);
    await _close(tester);
    await _start(tester, env, openWork: false);
    await _tap(tester, find.byTooltip('Log out'));
    expect(find.byKey(const Key('logout-refused')), findsOneWidget);
    expect(find.textContaining('1 step taken offline has not'), findsOneWidget);
    await _tap(tester, find.byKey(const Key('logout-stay')));
    await _close(tester);
  });

  testWidgets('a saved step the server refuses is shown with support', (
    tester,
  ) async {
    final env = await _launch(tester);
    await _online(tester, env);
    await _acceptOffer(tester, env);
    env.gps.at = pickupAt;
    env.work.down = true;
    await _tap(tester, find.byKey(const Key('event-ARRIVED_AT_PICKUP')));
    await _tap(tester, find.byKey(const Key('event-START_LOADING')));
    expect(await _status(tester), 'Loading');

    // Meanwhile operations cancelled the trip.
    env.work
      ..status = 'CANCELLED'
      ..down = false;
    await tester.pump(jobRefresh);
    await _settle(tester);
    expect(find.byKey(const Key('failed-ARRIVED_AT_PICKUP')), findsOneWidget);
    expect(find.textContaining('Not accepted'), findsOneWidget);
    expect(env.outbox.saved.first['failed_code'], 'INVALID_STATE_TRANSITION');
    // A54, 2026-12-09: the title showed the step held behind the refused one
    // ("Delivered") instead of where the trip is.
    expect(await _status(tester), 'Cancelled');
    await _tap(tester, find.byKey(const Key('dismiss-failed')));
    expect(env.outbox.saved.where((s) => s['failed_code'] != null), isEmpty);
    await _close(tester);
  });

  testWidgets('location: consent first, then shared on and off a job', (
    tester,
  ) async {
    final env = await _launch(tester, consented: false);

    // Explained before the first time online; "not now" stays offline.
    await _tap(tester, find.byKey(const Key('online')));
    expect(find.text('Sharing your location'), findsOneWidget);
    await _tap(tester, find.text('Not now'));
    expect(env.work.online, isFalse);
    expect(env.tracker.notice, isNull);
    // Notifications refused: the driver is told, and can still work.
    env.notifications.grant = false;
    await _tap(tester, find.byKey(const Key('online')));
    await _tap(tester, find.byKey(const Key('location-consent')));
    expect(env.work.online, isTrue);
    expect(env.notifications.asked, 1);
    expect(find.byKey(const Key('work-notice')), findsOneWidget);
    expect(env.tracker.notice!.title, 'Telalaki: you are online');

    // Positions from the service are batched on each beat.
    final before = env.work.batches;
    env.tracker
      ..emit(9.0101, 38.7101)
      ..emit(9.0102, 38.7102)
      ..emit(9.0103, 38.7103);
    await _heartbeat(tester);
    expect(env.work.batches, before + 1);
    expect(env.work.pings.length, greaterThanOrEqualTo(3));

    // No network: kept and sent together later.
    env.work.down = true;
    env.tracker.emit(9.0104, 38.7104);
    await _heartbeat(tester);
    env.tracker.emit(9.0105, 38.7105);
    env.work.down = false;
    final sent = env.work.pings.length;
    await _heartbeat(tester);
    expect(env.work.pings.length, sent + 2);

    // On a job the position keeps being shared (customer tracking).
    await _acceptOffer(tester, env);
    final onJob = env.work.pings.length;
    env.tracker.emit(9.0106, 38.7106);
    await _heartbeat(tester);
    expect(env.work.pings.length, onJob + 1);

    // Closing the work screen stops the service.
    await _close(tester);
    await _settle(tester);
    expect(env.tracker.stops, greaterThanOrEqualTo(1));
    expect(env.tracker.controller, isNull);
  });

  testWidgets('30 minutes without moving: asked, then offline', (tester) async {
    final env = await _launch(tester);
    // Single fixes come from where the driver stands.
    env.gps.at = (9.04, 38.75);
    await _online(tester, env);

    // Moving keeps the driver online without a question.
    env.now = env.now.add(const Duration(minutes: 20));
    env.tracker.emit(9.03, 38.74);
    await _heartbeat(tester);
    env.now = env.now.add(const Duration(minutes: 20));
    env.tracker.emit(9.04, 38.75);
    await _heartbeat(tester);
    expect(find.byKey(const Key('idle-prompt')), findsNothing);

    // Standing still for 30 minutes: asked; answering keeps the driver online.
    env.now = env.now.add(const Duration(minutes: 31));
    await _heartbeat(tester);
    expect(find.byKey(const Key('idle-prompt')), findsOneWidget);
    await _tap(tester, find.byKey(const Key('still-here')));
    expect(find.byKey(const Key('idle-prompt')), findsNothing);

    // Asked again later, and no answer within 2 minutes: offline.
    env.now = env.now.add(const Duration(minutes: 31));
    await _heartbeat(tester);
    expect(find.byKey(const Key('idle-prompt')), findsOneWidget);
    env.now = env.now.add(const Duration(minutes: 3));
    await _heartbeat(tester);
    await _settle(tester);
    expect(env.work.online, isFalse);
    expect(find.text('You are offline'), findsOneWidget);
    expect(
      find.text('You went offline after 30 minutes without activity.'),
      findsOneWidget,
    );
    await _close(tester);
  });

  // Samsung A54, 2026-12-09: the location service was started only after the fix and the
  // server call, by which time the screen was off; Android 14+ refused it and tracking
  // silently stopped once the app was frozen.
  testWidgets(
    'location service starts before the server call; refused, it restarts '
    'when the app is back in front',
    (tester) async {
      final env = await _launch(tester);

      // Refused by the server: the service was started for the attempt and is stopped,
      // and no position is sent for a driver who is not online.
      env.work.ineligible = ['WALLET_BLOCKED'];
      await _tap(tester, find.byKey(const Key('online')));
      expect(env.work.online, isFalse);
      expect(env.tracker.starts, 1);
      expect(env.tracker.controller, isNull);
      expect(env.work.pings, isEmpty);
      env.work.ineligible = const [];

      await _online(tester, env);
      expect(env.tracker.starts, 2);

      // Back in front with a healthy stream: nothing restarts.
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.pump();
      expect(env.tracker.starts, 2);

      // Refused in the background; restarted once the app is in front again.
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.paused);
      env.tracker.refuse();
      await tester.pump();
      tester.binding.handleAppLifecycleStateChanged(AppLifecycleState.resumed);
      await tester.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 50)),
      );
      await tester.pump();
      expect(env.tracker.starts, 3);
      env.tracker.emit(9.0107, 38.7107);
      await _heartbeat(tester);
      expect(env.work.pings.last['lat'], 9.0107);
      await _close(tester);
    },
  );
}
