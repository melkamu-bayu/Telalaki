// LIVE check of the driver app's API layer against a running local backend
// (Docker stack with the dispatch scheduler). Skipped unless TELALAKI_LIVE
// names a JSON file with a driver's and a customer's tokens:
//   {"driver": {"access_token", "refresh_token", "expires_in"}, "customer": {...}}
// The driver must be ACTIVE with an approved PICKUP vehicle in Addis Ababa.
//   TELALAKI_LIVE=/path/live.json flutter test test/live_job_test.dart

import 'dart:convert';
import 'dart:io';

import 'package:flutter_test/flutter_test.dart';
import 'package:image/image.dart' as img;
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_driver/money/money_api.dart';
import 'package:telalaki_driver/work/work_api.dart';

final _live = Platform.environment['TELALAKI_LIVE'];
final _base = Uri.parse(
  Platform.environment['TELALAKI_API'] ?? 'http://127.0.0.1:8000',
);
const _pickup = (9.0108, 38.7613);
const _dropoff = (8.9806, 38.7578);

Future<AuthController> _controller(Json tokens, TelalakiApp app) async {
  final store = TokenStore(MemoryKeyValueStore(), app);
  await store.writeLanguage('en');
  await store.writeTokens(
    StoredTokens(
      accessToken: tokens['access_token']! as String,
      refreshToken: tokens['refresh_token']! as String,
      accessExpiresAt: DateTime.now().add(const Duration(minutes: 10)),
    ),
  );
  final controller = AuthController(
    auth: AuthService(
      api: ApiClient(baseUrl: _base, appVersion: '1.0.0'),
      store: store,
      app: app,
    ),
    store: store,
    appVersion: '1.0.0',
    platform: 'ANDROID',
  );
  await controller.start();
  return controller;
}

Fix _at((double, double) p) =>
    Fix(lat: p.$1, lng: p.$2, at: DateTime.now(), accuracyM: 8);

final _jpeg = img.encodeJpg(
  img.Image(width: 64, height: 48)..clear(img.ColorRgb8(40, 120, 90)),
);

void main() {
  test(
    'a real job from offer to cash and rating',
    () async {
      final setup = jsonDecode(File(_live!).readAsStringSync()) as Json;
      final driver = await _controller(
        setup['driver']! as Json,
        TelalakiApp.driver,
      );
      final customer = await _controller(
        setup['customer']! as Json,
        TelalakiApp.customer,
      );
      final api = WorkApi(driver, FileUploader(authorized: driver.authorized));

      expect(await api.setOnline(true), isTrue);
      await api.sendLocations([_at(_pickup)]);
      expect(await api.activeJob(), isNull);

      // The customer books documents for a pickup truck near the driver.
      final cats = (await customer.authorized(
        (a, b) => a.get('/v1/catalog/cargo-categories', bearer: b),
      ))!;
      final docs = (cats['items']! as List).cast<Json>().firstWhere(
        (c) => c['code'] == 'DOCUMENTS',
      )['id'];
      final quote = (await customer.authorized(
        (a, b) => a.post(
          '/v1/quotes',
          bearer: b,
          body: {
            'pickup': {
              'lat': _pickup.$1,
              'lng': _pickup.$2,
              'address_text': 'Merkato',
            },
            'dropoff': {
              'lat': _dropoff.$1,
              'lng': _dropoff.$2,
              'address_text': 'Saris',
            },
            'service_type': 'EXPRESS',
            'items': [
              {
                'cargo_category_id': docs,
                'description': 'Contract papers',
                'quantity': 1,
                'weight_per_piece_g': 400,
                'size_preset': 'ENVELOPE',
              },
            ],
            'helpers_count': 0,
            'floors': {'pickup': 0, 'dropoff': 0},
          },
        ),
      ))!;
      final option = (quote['options']! as List).cast<Json>().firstWhere(
        (o) => (o['vehicle_category']! as Json)['code'] == 'PICKUP',
      );
      expect(option['suitable'], isTrue);
      final trip = (await customer.authorized(
        (a, b) => a.post(
          '/v1/trips',
          bearer: b,
          headers: {'Idempotency-Key': newUuid()},
          body: {
            'quote_id': option['quote_id'],
            'payment_method': 'CASH',
            'receiver': {'name': 'Mulu Alemu', 'phone': '0922000111'},
            'cargo': {'prohibited_goods_declared': true},
          },
        ),
      ))!;
      final tripId = trip['id']! as String;

      // The scheduler offers the job (keep the heartbeat going meanwhile).
      Offer? offer;
      for (var i = 0; i < 45 && offer == null; i++) {
        await Future<void>.delayed(const Duration(seconds: 2));
        await api.sendLocations([_at(_pickup)]);
        offer = await api.currentOffer();
      }
      expect(offer, isNotNull, reason: 'no offer within 90 s');
      expect(offer!.earningSantim, greaterThan(0));
      expect(offer.pickupArea, isNotEmpty);

      final key = newUuid();
      var job = await api.accept(offer.id, key);
      expect(job.id, tripId);
      expect(job.status, 'DRIVER_ASSIGNED');
      expect(job.allowedEvents, contains('ARRIVED_AT_PICKUP'));
      expect((await api.activeJob())!.id, tripId);

      // Far from the stop with a good fix: refused by the geofence.
      try {
        await api.event(
          tripId,
          eventId: newUuid(),
          type: 'ARRIVED_AT_PICKUP',
          clientTime: DateTime.now(),
          location: _at(_dropoff).toEventLocation(),
        );
        fail('arrived 3 km away');
      } on ApiException catch (e) {
        expect(e.code, 'GEOFENCE_VIOLATION');
        expect(e.extra['limit_m'], 300);
      }

      // The same event id twice is applied once (offline replay).
      final arrival = newUuid();
      job = await api.event(
        tripId,
        eventId: arrival,
        type: 'ARRIVED_AT_PICKUP',
        clientTime: DateTime.now(),
        location: _at(_pickup).toEventLocation(),
      );
      expect(job.status, 'ARRIVED_AT_PICKUP');
      job = await api.event(
        tripId,
        eventId: arrival,
        type: 'ARRIVED_AT_PICKUP',
        clientTime: DateTime.now(),
        location: _at(_pickup).toEventLocation(),
      );
      expect(job.status, 'ARRIVED_AT_PICKUP');

      job = await api.event(
        tripId,
        eventId: newUuid(),
        type: 'START_LOADING',
        clientTime: DateTime.now(),
        location: _at(_pickup).toEventLocation(),
      );
      expect(job.status, 'LOADING');

      try {
        await api.event(
          tripId,
          eventId: newUuid(),
          type: 'PICKED_UP',
          clientTime: DateTime.now(),
          location: _at(_pickup).toEventLocation(),
        );
        fail('picked up without photos');
      } on ApiException catch (e) {
        expect(e.code, 'PHOTO_REQUIRED');
      }
      final pickupPhoto = await api.upload('PICKUP_PHOTO', _jpeg);
      job = await api.event(
        tripId,
        eventId: newUuid(),
        type: 'PICKED_UP',
        clientTime: DateTime.now(),
        location: _at(_pickup).toEventLocation(),
        payload: {
          'photo_file_ids': [pickupPhoto],
        },
      );
      expect(job.status, 'IN_TRANSIT');
      await api.sendLocations([_at(_dropoff)]);

      job = await api.event(
        tripId,
        eventId: newUuid(),
        type: 'ARRIVED_AT_DROPOFF',
        clientTime: DateTime.now(),
        location: _at(_dropoff).toEventLocation(),
      );
      expect(job.status, 'ARRIVED_AT_DROPOFF');

      // The receiver's code, as the customer app shows it.
      final seen = (await customer.authorized(
        (a, b) => a.get('/v1/trips/$tripId', bearer: b),
      ))!;
      final code = seen['delivery_code']! as String;
      final deliveryPhoto = await api.upload('DELIVERY_PHOTO', _jpeg);
      final wrong = code == '0000' ? '1111' : '0000';
      try {
        await api.event(
          tripId,
          eventId: newUuid(),
          type: 'DELIVERED',
          clientTime: DateTime.now(),
          location: _at(_dropoff).toEventLocation(),
          payload: {
            'delivery_code': wrong,
            'receiver_name': 'Mulu Alemu',
            'photo_file_ids': [deliveryPhoto],
          },
        );
        fail('wrong code accepted');
      } on ApiException catch (e) {
        expect(e.code, 'DELIVERY_CODE_INVALID');
        expect(e.extra['attempts_left'], 4);
      }
      job = await api.event(
        tripId,
        eventId: newUuid(),
        type: 'DELIVERED',
        clientTime: DateTime.now(),
        location: _at(_dropoff).toEventLocation(),
        payload: {
          'delivery_code': code,
          'receiver_name': 'Mulu Alemu',
          'photo_file_ids': [deliveryPhoto],
        },
      );
      expect(job.status, 'DELIVERED');
      expect(job.cashSantim, (option['total']! as Json)['amount']);

      final done = await api.confirmCash(
        tripId,
        job.cashSantim!,
        null,
        newUuid(),
      );
      expect(done, isNotNull);
      expect(done!.status, 'COMPLETED');
      expect(done.canRate, isTrue);
      await api.rate(tripId, 5, ['READY_ON_TIME']);
      expect((await api.job(tripId)).myStars, 5);
      expect(await api.activeJob(), isNull);
      expect(await api.setOnline(false), isFalse);

      // Money screens read the real ledger after the completed cash trip.
      final money = MoneyApi(driver);
      final today = await money.earnings('today');
      final mine = today.items.where((e) => e.reference == job.reference);
      expect(mine, hasLength(1));
      final e = mine.single;
      expect(e.paymentMethod, 'CASH');
      // The fare is before rounding; the customer pays the rounded total.
      final total = (option['total']! as Json)['amount']! as int;
      expect(e.fare, inInclusiveRange(total - 100, total));
      expect(e.net, e.fare - e.commission + e.promo + e.adjustments);
      expect(today.cash, greaterThanOrEqualTo(e.fare));
      final week = await money.earnings('week');
      expect(week.trips, greaterThanOrEqualTo(today.trips));
      final wallet = await money.wallet();
      // Cash kept by the driver: the commission is owed to Telalaki.
      expect(wallet.balance, lessThan(0));
      final entries = await money.entries();
      expect(entries.items, isNotEmpty);
      final payouts = await money.payouts();
      expect(payouts.canRequest, isFalse);
      expect(payouts.reason, 'PAYOUT_METHOD_REQUIRED');
      expect(await money.methods(), isEmpty);
      final jobs = await money.jobs(outcome: 'completed');
      expect(jobs.items.first.reference, job.reference);
      final perf = await money.performance();
      expect(perf.completed, greaterThanOrEqualTo(1));
    },
    skip: _live == null
        ? 'set TELALAKI_LIVE to run against a local backend'
        : false,
    timeout: const Timeout(Duration(minutes: 4)),
  );
}
