// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'auth_localizations.dart';

// ignore_for_file: type=lint

/// The translations for English (`en`).
class AuthLocalizationsEn extends AuthLocalizations {
  AuthLocalizationsEn([String locale = 'en']) : super(locale);

  @override
  String get languageTitle => 'Choose your language';

  @override
  String get continueButton => 'Continue';

  @override
  String get phoneTitle => 'Enter your phone number';

  @override
  String get phoneLabel => 'Phone number';

  @override
  String get phoneHint => '9XX XXX XXX';

  @override
  String get phoneInvalid =>
      'Enter an Ethiopian mobile number starting with 9 or 7.';

  @override
  String get phoneSmsNotice => 'We will send you a 6-digit code by SMS.';

  @override
  String get codeTitle => 'Enter the 6-digit code';

  @override
  String codeSentTo(String phone) {
    return 'We sent a code to $phone';
  }

  @override
  String get codeLabel => 'SMS code';

  @override
  String codeResendIn(int seconds) {
    return 'Resend code in $seconds s';
  }

  @override
  String get codeResend => 'Resend code';

  @override
  String get codeChangeNumber => 'Change number';

  @override
  String codeInvalid(int remaining) {
    String _temp0 = intl.Intl.pluralLogic(
      remaining,
      locale: localeName,
      other: 'Wrong code. $remaining attempts left.',
      one: 'Wrong code. 1 attempt left.',
      zero: 'Wrong code. Request a new code.',
    );
    return '$_temp0';
  }

  @override
  String get codeExpired => 'This code has expired. Request a new one.';

  @override
  String get codeSentAgain => 'A new code has been sent.';

  @override
  String errorRateLimited(String time) {
    return 'Too many attempts. Try again in $time.';
  }

  @override
  String get errorOffline => 'No internet connection.';

  @override
  String get errorGeneric => 'Something went wrong. Please try again.';

  @override
  String get errorSmsUnavailable =>
      'We couldn\'t send the SMS. Please try again.';

  @override
  String get retry => 'Try again';

  @override
  String get startErrorTitle => 'Can\'t connect to Telalaki';

  @override
  String get updateTitle => 'Update required';

  @override
  String get updateBody =>
      'This version of the app is no longer supported. Please update it from the store.';

  @override
  String get suspendedTitle => 'Account suspended';

  @override
  String get suspendedBody =>
      'Your account is suspended. Please contact Telalaki support.';

  @override
  String get deletionTitle => 'Account deletion requested';

  @override
  String get deletionBody =>
      'Your account is being deleted. Contact Telalaki support if this is a mistake.';

  @override
  String supportPhone(String phone) {
    return 'Support: $phone';
  }

  @override
  String get logout => 'Log out';
}
