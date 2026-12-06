// TEST ONLY: an in-memory stand-in for the driver earnings, wallet and payout
// API (API-078, API-083…092) following the real contracts. App code never
// uses it.

import 'dart:convert';

import 'package:http/http.dart' as http;
import 'package:telalaki_auth/testing.dart';

class MoneyFake {
  MoneyFake(this.backend) {
    final previous = backend.extra;
    backend.extra = (r) async => await _handle(r) ?? await previous?.call(r);
  }

  final FakeBackend backend;
  int balance = 120000;
  String walletState = 'OK';
  final methods = <Map<String, Object?>>[];
  final payouts = <Map<String, Object?>>[];
  final payoutKeys = <String>[];
  final earningsQueries = <Map<String, String>>[];
  String? challenge;
  int _ids = 0;

  static Map<String, Object?> _money(int a) => {'amount': a, 'currency': 'ETB'};

  http.Response _json(Object? body, [int status = 200]) => http.Response(
    body == null ? '' : jsonEncode(body),
    status,
    headers: {'content-type': 'application/json; charset=utf-8'},
  );

  http.Response _problem(int status, String code) =>
      _json({'status': status, 'title': code, 'code': code}, status);

  bool get _methodReady => methods.any(
    (m) => DateTime.parse(m['usable_from']! as String).isBefore(DateTime.now()),
  );

  Map<String, Object?> get _payable {
    final pending = payouts.any((p) => p['status'] == 'PENDING');
    final reason = methods.isEmpty
        ? 'PAYOUT_METHOD_REQUIRED'
        : !_methodReady
        ? 'PAYOUT_METHOD_COOLING'
        : pending
        ? 'PAYOUT_LIMIT_REACHED'
        : balance < 50000
        ? 'BELOW_MINIMUM'
        : null;
    return {
      'balance': _money(balance),
      'held': _money(0),
      'payable': _money(balance > 0 ? balance : 0),
      'minimum': _money(50000),
      'can_request': reason == null,
      'reason': reason,
    };
  }

  Future<http.Response?> _handle(http.Request r) async {
    final q = r.url.queryParameters;
    final body = r.body.isEmpty
        ? const <String, Object?>{}
        : jsonDecode(r.body) as Map<String, Object?>;
    switch ('${r.method} ${r.url.path}') {
      case 'GET /v1/driver/earnings':
        earningsQueries.add(q);
        final week = q['period'] != 'today';
        return _json({
          'period': q['period'],
          'from_date': '2026-12-06',
          'to_date': '2026-12-06',
          'trips': week ? 2 : 1,
          'gross_fares': _money(week ? 140000 : 95000),
          'commission': _money(week ? 21000 : 14250),
          'promo_compensation': _money(0),
          'adjustments': _money(0),
          'net': _money(week ? 119000 : 80750),
          'cash_collected': _money(95000),
          'items': [
            {
              'trip_id': 't1',
              'reference': 'TL-24-000123',
              'completed_at': '2026-12-06T11:00:00Z',
              'payment_method': 'CASH',
              'fare': _money(95000),
              'commission': _money(14250),
              'promo_compensation': _money(0),
              'adjustments': _money(0),
              'net': _money(80750),
            },
          ],
        });
      case 'GET /v1/driver/wallet':
        return _json({
          'balance': _money(balance),
          'warning_limit': _money(-100000),
          'blocking_limit': _money(-200000),
          'state': walletState,
        });
      case 'GET /v1/driver/wallet/entries':
        return _json({
          'items': [
            {
              'id': 'e1',
              'created_at': '2026-12-06T11:00:00Z',
              'type': 'TRIP_EARNING',
              'description': 'Commission TL-24-000123',
              'trip_id': 't1',
              'amount': _money(-14250),
            },
          ],
          'next_cursor': null,
        });
      case 'GET /v1/driver/payouts':
        return _json({'payable': _payable, 'items': payouts});
      case 'GET /v1/driver/payout-methods':
        return _json({'items': methods});
      case 'POST /v1/driver/payout-methods/otp':
        challenge = '0193a6f0-0000-7000-8000-0000000c0001';
        return _json({
          'challenge_id': challenge,
          'expires_in': 300,
          'resend_after': 60,
        }, 202);
      case 'POST /v1/driver/payout-methods':
        if (body['challenge_id'] != challenge || body['code'] != '123456') {
          return _problem(401, 'OTP_INVALID');
        }
        final number = body['account_number']! as String;
        final m = {
          'id': 'm${++_ids}',
          'method_type': body['method_type'],
          'bank_code': body['bank_code'],
          'account_name': body['account_name'],
          'account_last4': number.substring(number.length - 4),
          'is_default': body['make_default'],
          // Tests may age it to skip the cooling period.
          'usable_from': DateTime.now()
              .add(const Duration(hours: 24))
              .toUtc()
              .toIso8601String(),
          'created_at': DateTime.now().toUtc().toIso8601String(),
        };
        methods.add(m);
        return _json(m, 201);
      case 'POST /v1/driver/payouts':
        if (_payable['can_request'] != true) {
          return _problem(409, _payable['reason']! as String);
        }
        payoutKeys.add(r.headers['Idempotency-Key']!);
        payouts.insert(0, {
          'id': 'p${++_ids}',
          'amount': _money(balance),
          'status': 'PENDING',
          'requested_by': 'DRIVER',
          'method': methods.first,
          'batch_id': null,
          'provider_reference': null,
          'failure_reason': null,
          'processed_at': null,
          'created_at': DateTime.now().toUtc().toIso8601String(),
        });
        return _json(payouts.first, 201);
      case 'GET /v1/driver/trips':
        return _json({
          'items': [
            {
              'trip_id': 't1',
              'reference': 'TL-24-000123',
              'outcome': 'COMPLETED',
              'trip_status': null,
              'pickup_area': 'Merkato',
              'dropoff_area': 'Saris',
              'assigned_at': '2026-12-06T10:00:00Z',
              'ended_at': '2026-12-06T11:00:00Z',
              'earning': _money(80750),
            },
          ],
          'next_cursor': null,
        });
      case 'GET /v1/driver/performance':
        return _json({
          'rating': 4.6,
          'rating_count': 60,
          'rating_last_50': 4.55,
          'period_days': 30,
          'offers': 40,
          'acceptance_rate': 0.9,
          'trips_assigned': 30,
          'trips_completed': 28,
          'completion_rate': 0.93,
          'driver_cancellations': 2,
          'cancellation_rate': 0.07,
          'flags': ['CANCELLATION_WARNING'],
        });
    }
    return null;
  }
}
