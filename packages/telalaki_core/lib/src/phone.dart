/// Ethiopian mobile numbers (DOC-11 CS-03). Mirrors the backend rule in
/// `telalaki.core.phone`: `^\+251[79]\d{8}$` after normalisation.
library;

final _etMobile = RegExp(r'^\+251[79]\d{8}$');

/// Returns the E.164 form (`+2519XXXXXXXX`) or null when the input is not an
/// Ethiopian mobile number. Accepts `9XXXXXXXX`, `09XXXXXXXX`, `2519…` and
/// `+2519…`, with spaces or dashes.
String? normalizeEtMobile(String input) {
  final digits = input.replaceAll(RegExp(r'[\s\-()]'), '');
  String candidate;
  if (digits.startsWith('+251')) {
    candidate = digits;
  } else if (digits.startsWith('251')) {
    candidate = '+$digits';
  } else if (digits.startsWith('0')) {
    candidate = '+251${digits.substring(1)}';
  } else {
    candidate = '+251$digits';
  }
  return _etMobile.hasMatch(candidate) ? candidate : null;
}

/// Formats the local part as typed: `9XX XXX XXX` (at most 9 digits after +251).
String formatEtLocal(String input) {
  var digits = input.replaceAll(RegExp(r'\D'), '');
  if (digits.startsWith('251')) digits = digits.substring(3);
  if (digits.startsWith('0')) digits = digits.substring(1);
  if (digits.length > 9) digits = digits.substring(0, 9);
  final parts = <String>[];
  for (var i = 0; i < digits.length; i += 3) {
    parts.add(
      digits.substring(i, i + 3 > digits.length ? digits.length : i + 3),
    );
  }
  return parts.join(' ');
}

/// Display form of an E.164 number: `+251 911 234 567`.
String displayEtPhone(String e164) =>
    e164.startsWith('+251') ? '+251 ${formatEtLocal(e164.substring(4))}' : e164;

final _personName = RegExp(r"^[A-Za-zÀ-ɏሀ-፿][A-Za-zÀ-ɏሀ-፿ '\-.]{1,99}$");

/// Same rule as the backend `clean_person_name`: 2–100 Latin or Ethiopic
/// letters, spaces, apostrophes, hyphens or dots. Returns the collapsed name
/// or null when invalid.
String? cleanPersonName(String input) {
  final collapsed = input.trim().split(RegExp(r'\s+')).join(' ');
  return _personName.hasMatch(collapsed) ? collapsed : null;
}
