import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';

int _m(Object? v) => ((v! as Json)['amount']! as num).toInt();
DateTime _t(Object? v) => DateTime.parse(v! as String);
double? _d(Object? v) => (v as num?)?.toDouble();

class TripEarning {
  TripEarning.fromJson(Json j)
    : reference = j['reference']! as String,
      completedAt = _t(j['completed_at']),
      paymentMethod = j['payment_method']! as String,
      fare = _m(j['fare']),
      commission = _m(j['commission']),
      promo = _m(j['promo_compensation']),
      adjustments = _m(j['adjustments']),
      net = _m(j['net']);

  final String reference, paymentMethod;
  final DateTime completedAt;
  final int fare, commission, promo, adjustments, net;
}

/// API-083 (FR-DRV-17).
class Earnings {
  Earnings.fromJson(Json j)
    : from = DateTime.parse(j['from_date']! as String),
      to = DateTime.parse(j['to_date']! as String),
      trips = (j['trips']! as num).toInt(),
      gross = _m(j['gross_fares']),
      commission = _m(j['commission']),
      promo = _m(j['promo_compensation']),
      adjustments = _m(j['adjustments']),
      net = _m(j['net']),
      cash = _m(j['cash_collected']),
      items = [
        for (final i in j['items']! as List) TripEarning.fromJson(i as Json),
      ];

  final DateTime from, to;
  final int trips, gross, commission, promo, adjustments, net, cash;
  final List<TripEarning> items;
}

/// API-084 (FR-DRV-18). Positive balance: Telalaki owes the driver.
class Wallet {
  Wallet.fromJson(Json j)
    : balance = _m(j['balance']),
      warningLimit = _m(j['warning_limit']),
      blockingLimit = _m(j['blocking_limit']),
      state = j['state']! as String;

  final int balance, warningLimit, blockingLimit;
  final String state;
}

class WalletEntry {
  WalletEntry.fromJson(Json j)
    : id = j['id']! as String,
      at = _t(j['created_at']),
      type = j['type']! as String,
      description = j['description']! as String,
      amount = _m(j['amount']);

  final String id, type, description;
  final DateTime at;
  final int amount;
}

class Page<T> {
  const Page(this.items, this.next);
  final List<T> items;
  final String? next;
}

class PayoutMethod {
  PayoutMethod.fromJson(Json j)
    : id = j['id']! as String,
      type = j['method_type']! as String,
      bankCode = j['bank_code'] as String?,
      accountName = j['account_name']! as String,
      last4 = j['account_last4']! as String,
      isDefault = j['is_default'] == true,
      usableFrom = _t(j['usable_from']);

  final String id, type, accountName, last4;
  final String? bankCode;
  final bool isDefault;
  final DateTime usableFrom;

  bool get cooling => usableFrom.isAfter(DateTime.now());
}

class Payout {
  Payout.fromJson(Json j)
    : id = j['id']! as String,
      amount = _m(j['amount']),
      status = j['status']! as String,
      method = PayoutMethod.fromJson(j['method']! as Json),
      reference = j['provider_reference'] as String?,
      failure = j['failure_reason'] as String?,
      at = _t(j['created_at']);

  final String id, status;
  final int amount;
  final PayoutMethod method;
  final String? reference, failure;
  final DateTime at;
}

/// API-090: what can be paid out now, and the latest payouts.
class Payouts {
  Payouts.fromJson(Json j)
    : balance = _m((j['payable']! as Json)['balance']),
      held = _m((j['payable']! as Json)['held']),
      payable = _m((j['payable']! as Json)['payable']),
      minimum = _m((j['payable']! as Json)['minimum']),
      canRequest = (j['payable']! as Json)['can_request'] == true,
      reason = (j['payable']! as Json)['reason'] as String?,
      items = [for (final p in j['items']! as List) Payout.fromJson(p as Json)];

  final int balance, held, payable, minimum;
  final bool canRequest;
  final String? reason;
  final List<Payout> items;
}

class JobSummary {
  JobSummary.fromJson(Json j)
    : tripId = j['trip_id']! as String,
      reference = j['reference']! as String,
      outcome = j['outcome']! as String,
      pickupArea = j['pickup_area']! as String,
      dropoffArea = j['dropoff_area']! as String,
      assignedAt = _t(j['assigned_at']),
      earning = j['earning'] == null ? null : _m(j['earning']);

  final String tripId, reference, outcome, pickupArea, dropoffArea;
  final DateTime assignedAt;
  final int? earning;
}

/// API-092 (FR-DRV-20); rates are 0-1.
class Performance {
  Performance.fromJson(Json j)
    : rating = _d(j['rating']),
      ratingCount = (j['rating_count']! as num).toInt(),
      ratingLast50 = _d(j['rating_last_50']),
      days = (j['period_days']! as num).toInt(),
      acceptance = _d(j['acceptance_rate']),
      completion = _d(j['completion_rate']),
      cancellation = _d(j['cancellation_rate']),
      completed = (j['trips_completed']! as num).toInt(),
      flags = [for (final f in j['flags']! as List) f as String];

  final double? rating, ratingLast50, acceptance, completion, cancellation;
  final int ratingCount, days, completed;
  final List<String> flags;
}

String _date(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

/// Driver money and history calls (API-078, API-083…092).
class MoneyApi {
  MoneyApi(this._controller);

  final AuthController _controller;

  Future<Json> _get(String path, [Map<String, String>? query]) async =>
      (await _controller.authorized<Json?>(
        (api, b) => api.get(path, bearer: b, query: query),
      ))!;

  Future<Earnings> earnings(
    String period, {
    DateTime? from,
    DateTime? to,
  }) async => Earnings.fromJson(
    await _get('/v1/driver/earnings', {
      'period': period,
      if (from != null) 'from': _date(from),
      if (to != null) 'to': _date(to),
    }),
  );

  Future<Wallet> wallet() async =>
      Wallet.fromJson(await _get('/v1/driver/wallet'));

  Future<Page<WalletEntry>> entries({String? cursor}) async {
    final j = await _get('/v1/driver/wallet/entries', {
      'limit': '20',
      'cursor': ?cursor,
    });
    return Page([
      for (final e in j['items']! as List) WalletEntry.fromJson(e as Json),
    ], j['next_cursor'] as String?);
  }

  Future<Page<JobSummary>> jobs({String? outcome, String? cursor}) async {
    final j = await _get('/v1/driver/trips', {
      'limit': '20',
      'outcome': ?outcome,
      'cursor': ?cursor,
    });
    return Page([
      for (final e in j['items']! as List) JobSummary.fromJson(e as Json),
    ], j['next_cursor'] as String?);
  }

  Future<Performance> performance() async =>
      Performance.fromJson(await _get('/v1/driver/performance'));

  Future<Payouts> payouts() async =>
      Payouts.fromJson(await _get('/v1/driver/payouts'));

  Future<List<PayoutMethod>> methods() async => [
    for (final m in (await _get('/v1/driver/payout-methods'))['items']! as List)
      PayoutMethod.fromJson(m as Json),
  ];

  /// Sends the code that confirms a new method; returns the challenge id.
  Future<String> methodCode() async =>
      (await _controller.authorized(
            (api, b) => api.post('/v1/driver/payout-methods/otp', bearer: b),
          ))!['challenge_id']!
          as String;

  Future<PayoutMethod> addMethod({
    required String challengeId,
    required String code,
    required String type,
    String? bankCode,
    required String accountName,
    required String accountNumber,
    bool makeDefault = false,
  }) async => PayoutMethod.fromJson(
    (await _controller.authorized(
      (api, b) => api.post(
        '/v1/driver/payout-methods',
        bearer: b,
        body: {
          'challenge_id': challengeId,
          'code': code,
          'method_type': type,
          'bank_code': ?bankCode,
          'account_name': accountName,
          'account_number': accountNumber,
          'make_default': makeDefault,
        },
      ),
    ))!,
  );

  Future<void> removeMethod(String id) => _controller.authorized(
    (api, b) => api.delete('/v1/driver/payout-methods/$id', bearer: b),
  );

  /// Requests the whole payable amount; [key] is the Idempotency-Key.
  Future<void> requestPayout(String key) => _controller.authorized(
    (api, b) => api.post(
      '/v1/driver/payouts',
      bearer: b,
      headers: {'Idempotency-Key': key},
      body: const <String, Object?>{},
    ),
  );
}

final moneyApiProvider = Provider<MoneyApi>(
  (ref) => MoneyApi(ref.watch(authControllerProvider)),
);
