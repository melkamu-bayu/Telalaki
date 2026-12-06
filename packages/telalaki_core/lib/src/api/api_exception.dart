import 'package:meta/meta.dart';

/// A field problem from an RFC 9457 response (`errors[]`, DOC-10 §5).
@immutable
class FieldProblem {
  const FieldProblem({required this.field, required this.code, this.message});

  final String field;
  final String code;
  final String? message;
}

/// An API failure. [code] is the stable machine code from the problem body
/// (`RATE_LIMITED`, `OTP_INVALID`, …) or [networkError] / [unexpected].
@immutable
class ApiException implements Exception {
  const ApiException({
    required this.status,
    required this.code,
    this.title,
    this.detail,
    this.errors = const [],
    this.extra = const {},
  });

  /// No response: offline, DNS, timeout or TLS failure.
  const ApiException.network()
    : this(status: 0, code: networkError, title: 'Network error');

  static const networkError = 'NETWORK_ERROR';
  static const unexpected = 'UNEXPECTED_RESPONSE';

  final int status;
  final String code;
  final String? title;
  final String? detail;
  final List<FieldProblem> errors;
  final Map<String, Object?> extra;

  bool get isNetwork => code == networkError;

  /// Seconds to wait, for `RATE_LIMITED` (body `retry_after`).
  int? get retryAfter => switch (extra['retry_after']) {
    final int s => s,
    _ => null,
  };

  /// Attempts left, for `OTP_INVALID`.
  int? get remainingAttempts => switch (extra['remaining_attempts']) {
    final int n => n,
    _ => null,
  };

  @override
  String toString() => 'ApiException($status $code)';
}
