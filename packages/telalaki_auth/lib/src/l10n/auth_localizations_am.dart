// ignore: unused_import
import 'package:intl/intl.dart' as intl;

import 'auth_localizations.dart';

// ignore_for_file: type=lint

/// The translations for Amharic (`am`).
class AuthLocalizationsAm extends AuthLocalizations {
  AuthLocalizationsAm([String locale = 'am']) : super(locale);

  @override
  String get languageTitle => 'ቋንቋ ይምረጡ';

  @override
  String get continueButton => 'ቀጥል';

  @override
  String get phoneTitle => 'ስልክ ቁጥርዎን ያስገቡ';

  @override
  String get phoneLabel => 'ስልክ ቁጥር';

  @override
  String get phoneHint => '9XX XXX XXX';

  @override
  String get phoneInvalid => 'በ9 ወይም በ7 የሚጀምር የኢትዮጵያ ሞባይል ቁጥር ያስገቡ።';

  @override
  String get phoneSmsNotice => 'ባለ 6 አሃዝ ኮድ በኤስኤምኤስ እንልክልዎታለን።';

  @override
  String get codeTitle => 'ባለ 6 አሃዝ ኮዱን ያስገቡ';

  @override
  String codeSentTo(String phone) {
    return 'ኮዱን ወደ $phone ልከናል';
  }

  @override
  String get codeLabel => 'የኤስኤምኤስ ኮድ';

  @override
  String codeResendIn(int seconds) {
    return 'በ$seconds ሰከንድ ውስጥ እንደገና መላክ ይቻላል';
  }

  @override
  String get codeResend => 'ኮዱን እንደገና ላክ';

  @override
  String get codeChangeNumber => 'ቁጥር ቀይር';

  @override
  String codeInvalid(int remaining) {
    String _temp0 = intl.Intl.pluralLogic(
      remaining,
      locale: localeName,
      other: 'የተሳሳተ ኮድ። $remaining ሙከራዎች ቀርተዋል።',
      one: 'የተሳሳተ ኮድ። 1 ሙከራ ቀርቷል።',
      zero: 'የተሳሳተ ኮድ። አዲስ ኮድ ይጠይቁ።',
    );
    return '$_temp0';
  }

  @override
  String get codeExpired => 'ኮዱ ጊዜው አልፎበታል። አዲስ ይጠይቁ።';

  @override
  String get codeSentAgain => 'አዲስ ኮድ ተልኳል።';

  @override
  String errorRateLimited(String time) {
    return 'በጣም ብዙ ሙከራዎች። ከ$time በኋላ እንደገና ይሞክሩ።';
  }

  @override
  String get errorOffline => 'የበይነመረብ ግንኙነት የለም።';

  @override
  String get errorGeneric => 'የሆነ ችግር ተፈጥሯል። እባክዎ እንደገና ይሞክሩ።';

  @override
  String get errorSmsUnavailable => 'ኤስኤምኤስ መላክ አልተቻለም። እባክዎ እንደገና ይሞክሩ።';

  @override
  String get retry => 'እንደገና ሞክር';

  @override
  String get startErrorTitle => 'ከተላላኪ ጋር መገናኘት አልተቻለም';

  @override
  String get updateTitle => 'ማዘመን ያስፈልጋል';

  @override
  String get updateBody => 'ይህ የመተግበሪያው ስሪት ከአሁን በኋላ አይደገፍም። እባክዎ ከመደብሩ ያዘምኑ።';

  @override
  String get suspendedTitle => 'መለያው ታግዷል';

  @override
  String get suspendedBody => 'መለያዎ ታግዷል። እባክዎ የተላላኪ ድጋፍን ያግኙ።';

  @override
  String get deletionTitle => 'መለያ እንዲሰረዝ ተጠይቋል';

  @override
  String get deletionBody => 'መለያዎ በመሰረዝ ላይ ነው። ስህተት ከሆነ የተላላኪ ድጋፍን ያግኙ።';

  @override
  String supportPhone(String phone) {
    return 'ድጋፍ፦ $phone';
  }

  @override
  String get logout => 'ውጣ';
}
