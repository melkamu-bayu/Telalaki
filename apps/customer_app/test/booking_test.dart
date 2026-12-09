import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/testing.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_customer/booking/booking_api.dart';
import 'package:telalaki_customer/main.dart';

import 'booking_fake.dart';

final _config = AppConfig.parse(flavor: 'dev');

class _Env {
  _Env(this.backend, this.booking, this.location, this.photos, this.uploader);
  final FakeBackend backend;
  final BookingFake booking;
  final FakeLocation location;
  final FakePhotos photos;
  final FakeUploader uploader;
}

Future<_Env> _launch(WidgetTester tester) async {
  tester.view.physicalSize = const Size(1080, 2400);
  addTearDown(tester.view.resetPhysicalSize);
  final backend = FakeBackend(profileStatus: 'COMPLETE')
    ..fullName = 'Abebe Kebede';
  final env = _Env(
    backend,
    BookingFake(backend),
    FakeLocation(),
    FakePhotos(),
    FakeUploader(),
  );
  final store = TokenStore(backend.kv, TelalakiApp.customer);
  await store.writeLanguage('en');
  await store.writeTokens(
    StoredTokens(
      accessToken: 'access',
      refreshToken: 'refresh-token-value-000000',
      accessExpiresAt: DateTime.now().add(const Duration(minutes: 10)),
    ),
  );
  final controller = backend.controller(TelalakiApp.customer);
  await tester.pumpWidget(
    CustomerApp(
      config: _config,
      controller: controller,
      overrides: [
        locationSourceProvider.overrideWithValue(env.location),
        photoPickerProvider.overrideWithValue(env.photos),
        uploaderProvider.overrideWithValue(env.uploader),
      ],
    ),
  );
  await tester.runAsync(controller.start);
  await _settle(tester);
  return env;
}

Future<void> _settle(WidgetTester tester) async {
  for (var i = 0; i < 5; i++) {
    await tester.runAsync(
      () => Future<void>.delayed(const Duration(milliseconds: 20)),
    );
    await tester.pump(const Duration(milliseconds: 100));
  }
}

/// Scrolls the top screen's list until [finder] is built (lists build lazily).
Future<void> _reveal(WidgetTester tester, Finder finder) async {
  if (finder.evaluate().isNotEmpty) return;
  final list = find
      .descendant(
        of: find.byType(ListView).last,
        matching: find.byType(Scrollable),
      )
      .first;
  // Above or below the visible part: look upwards first, then downwards.
  for (final delta in [-300.0, 300.0]) {
    try {
      await tester.scrollUntilVisible(
        finder,
        delta,
        scrollable: list,
        maxScrolls: 15,
      );
      return;
    } on StateError {
      continue;
    }
  }
}

/// Pushed screens stay in the tree under the top one: act on the last match.
Future<void> _tap(WidgetTester tester, Finder finder) async {
  await _reveal(tester, finder);
  final f = finder.last;
  await tester.ensureVisible(f);
  // Let scrolling and overscroll (pull to refresh) settle before tapping.
  await tester.pump(const Duration(milliseconds: 500));
  await tester.tap(f);
  await _settle(tester);
}

Future<void> _enter(WidgetTester tester, Finder finder, String text) async {
  await _reveal(tester, finder);
  final f = finder.last;
  await tester.ensureVisible(f);
  // Let scrolling and overscroll (pull to refresh) settle before tapping.
  await tester.pump(const Duration(milliseconds: 500));
  await tester.enterText(f, text);
  await _settle(tester);
}

Future<bool> _enabled(WidgetTester tester, Key key) async {
  await tester.scrollUntilVisible(
    find.byKey(key),
    300,
    scrollable: find
        .descendant(
          of: find.byType(ListView).last,
          matching: find.byType(Scrollable),
        )
        .first,
  );
  final button = tester.widget<FilledButton>(
    find.descendant(
      of: find.byKey(key).last,
      matching: find.byType(FilledButton),
    ),
  );
  return button.onPressed != null;
}

String? _status(WidgetTester tester) =>
    tester.widget<Text>(find.byKey(const Key('trip-status')).last).data;

void main() {
  testWidgets(
    'furniture booking: places, item, photo, helpers, review, book, track, cancel',
    (tester) async {
      final env = await _launch(tester);
      expect(find.text('What are you sending?'), findsOneWidget);
      expect(find.text('Hello, Abebe Kebede'), findsOneWidget);

      // Pickup from the phone's location; outside the service area first.
      await _tap(tester, find.byKey(const Key('service-FURNITURE')));
      expect(find.text('Where should we pick up?'), findsOneWidget);
      env.location.point = (11.6, 37.4);
      await _tap(tester, find.byKey(const Key('use-location')));
      await _enter(tester, find.byKey(const Key('address')), 'Bahir Dar');
      await _tap(tester, find.byKey(const Key('place-continue')));
      expect(find.text('Telalaki is not yet available here.'), findsOneWidget);
      env.location.point = (9.0108, 38.7613);
      await _tap(tester, find.byKey(const Key('use-location')));
      await _enter(
        tester,
        find.byKey(const Key('address')),
        'Merkato, Anwar mosque',
      );
      await _tap(tester, find.byKey(const Key('place-continue')));

      // Drop-off from a saved place.
      expect(find.text('Where should we deliver?'), findsOneWidget);
      await _tap(tester, find.text('Shop'));
      expect(
        find.widgetWithText(TextField, 'Saris, Abo church'),
        findsOneWidget,
      );
      await _tap(tester, find.byKey(const Key('place-continue')));

      // One sofa: size required for furniture, prohibited goods cannot be chosen.
      expect(find.text('Your goods'), findsOneWidget);
      await _tap(tester, find.byKey(const Key('add-item')));
      expect(
        tester
            .widget<ChoiceChip>(find.widgetWithText(ChoiceChip, 'Weapons'))
            .onSelected,
        isNull,
      );
      await _enter(
        tester,
        find.byKey(const Key('item-description')),
        '3-seat sofa',
      );
      await _enter(tester, find.byKey(const Key('item-kg')), '60');
      expect(
        find.text('Enter the size for this type of goods.'),
        findsOneWidget,
      );
      expect(await _enabled(tester, const Key('item-save')), isFalse);
      await _enter(tester, find.byKey(const Key('item-len')), '180');
      await _enter(tester, find.byKey(const Key('item-wid')), '85');
      await _enter(tester, find.byKey(const Key('item-hei')), '80');
      await _tap(tester, find.byKey(const Key('item-save')));
      expect(find.text('1 × 3-seat sofa'), findsOneWidget);

      // Furniture needs a photo and the declaration before prices.
      expect(await _enabled(tester, const Key('items-continue')), isFalse);
      await _tap(tester, find.byKey(const Key('declare')));
      expect(await _enabled(tester, const Key('items-continue')), isFalse);
      await _tap(tester, find.text('Take photo'));
      expect(env.uploader.uploaded.single, startsWith('CARGO_PHOTO:'));
      await _tap(tester, find.byKey(const Key('items-continue')));

      // Prices: the motorcycle is unsuitable, the pickup recommended; a helper is suggested? No: the sofa
      // was not marked two-person, so helpers start at 0. Adding one re-quotes.
      expect(find.text('Too large for this vehicle'), findsNothing);
      expect(find.text('An item is too large'), findsOneWidget);
      expect(
        find.text('Test prices: final prices are not approved yet.'),
        findsOneWidget,
      );
      expect(find.textContaining('750.00 ETB'), findsOneWidget);
      final sent = env.booking.quotes.single;
      expect((sent['items']! as List).single, containsPair('length_cm', 180));
      await _tap(tester, find.byTooltip('+').first);
      await tester.runAsync(
        () => Future<void>.delayed(const Duration(milliseconds: 600)),
      );
      await _settle(tester);
      expect(env.booking.quotes.last['helpers_count'], 1);
      expect(find.textContaining('950.00 ETB'), findsOneWidget);
      await _tap(tester, find.byKey(const Key('vehicle-continue')));

      // Review: cash only; a receiver with an invalid phone blocks booking.
      expect(find.text('Not available yet'), findsOneWidget);
      await _tap(tester, find.byKey(const Key('receiver-me')));
      await _enter(
        tester,
        find.byKey(const Key('receiver-name')),
        'Mulu Alemu',
      );
      await _enter(tester, find.byKey(const Key('receiver-phone')), '12345');
      expect(await _enabled(tester, const Key('book-now')), isFalse);
      await _enter(
        tester,
        find.byKey(const Key('receiver-phone')),
        '0922 000 111',
      );
      await _enter(tester, find.byKey(const Key('order-reference')), 'SHOP-77');
      await _tap(tester, find.byKey(const Key('book-now')));
      final booked = env.booking.booked!;
      expect(booked['quote_id'], startsWith('q-pickup-'));
      expect(booked['payment_method'], 'CASH');
      expect(booked['receiver'], {
        'name': 'Mulu Alemu',
        'phone': '+251922000111',
      });
      expect(booked['customer_order_reference'], 'SHOP-77');
      expect((booked['cargo']! as Map)['photo_file_ids'], hasLength(1));
      expect(
        env.booking.bookingKeys.single,
        matches(RegExp(r'^[0-9a-f-]{36}$')),
      );

      // Tracking: searching, then a driver with plate and delivery code.
      expect(_status(tester), 'Finding a driver');
      env.booking.setStatus('DRIVER_ASSIGNED');
      await tester.drag(find.byType(ListView).last, const Offset(0, 400));
      await tester.pump(const Duration(seconds: 1));
      await _settle(tester);
      expect(_status(tester), 'Driver on the way');
      expect(find.text('AA 3-B12345'), findsOneWidget);
      expect(find.text('4821'), findsOneWidget);

      // Cancel with a reason and an Idempotency-Key.
      await _tap(tester, find.byKey(const Key('cancel-trip')));
      expect(find.text('Cancelling now is free.'), findsOneWidget);
      await _tap(tester, find.text('I found another way'));
      await _tap(tester, find.byKey(const Key('confirm-cancel')));
      expect(env.booking.cancelKey, isNotNull);
      await _reveal(tester, find.byKey(const Key('trip-status')));
      expect(_status(tester), 'Cancelled');
      expect(find.byKey(const Key('cancel-trip')), findsNothing);
    },
  );

  testWidgets('completed trip: rating from the trips tab', (tester) async {
    final env = await _launch(tester);
    env.booking.setStatus('COMPLETED');
    await _tap(tester, find.text('Trips'));
    await _tap(tester, find.textContaining('Saris, Abo church · Completed'));
    expect(await _enabled(tester, const Key('send-rating')), isFalse);
    await _tap(tester, find.byKey(const Key('star-4')));
    await _tap(tester, find.text('On time'));
    await _tap(tester, find.byKey(const Key('send-rating')));
    expect(env.booking.rating, {
      'stars': 4,
      'tags': ['ON_TIME'],
    });
    expect(find.text('You rated this trip 4 stars.'), findsOneWidget);
  });

  testWidgets('location permission denied keeps saved places usable', (
    tester,
  ) async {
    final env = await _launch(tester);
    env.location.failure = LocationFailure.denied;
    await _tap(tester, find.byKey(const Key('service-EXPRESS')));
    await _tap(tester, find.byKey(const Key('use-location')));
    expect(find.textContaining('Location permission is off'), findsOneWidget);
    await _tap(tester, find.text('Shop'));
    await _tap(tester, find.byKey(const Key('place-continue')));
    expect(find.text('Where should we deliver?'), findsOneWidget);
  });
}
