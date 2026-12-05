import 'package:telalaki_core/telalaki_core.dart';
import 'package:test/test.dart';

void main() {
  group('normalizeEtMobile (same rule as the backend)', () {
    for (final input in [
      '911234567',
      '0911234567',
      '0911 234 567',
      '+251911234567',
      '251911234567',
      '+251-911-234-567',
    ]) {
      test(input, () => expect(normalizeEtMobile(input), '+251911234567'));
    }
    test(
      '07 numbers',
      () => expect(normalizeEtMobile('0711234567'), '+251711234567'),
    );
    for (final input in [
      '',
      '0811234567',
      '091123456',
      '09112345678',
      '+254911234567',
      'abc',
    ]) {
      test('rejects "$input"', () => expect(normalizeEtMobile(input), isNull));
    }
  });

  test('formatting while typing', () {
    expect(formatEtLocal('0911234567'), '911 234 567');
    expect(formatEtLocal('9112'), '911 2');
    expect(formatEtLocal('91123456789'), '911 234 567');
    expect(displayEtPhone('+251911234567'), '+251 911 234 567');
  });

  test('person names (same rule as the backend)', () {
    expect(cleanPersonName('  Abebe   Kebede '), 'Abebe Kebede');
    expect(cleanPersonName('ሰላም ተስፋዬ'), 'ሰላም ተስፋዬ');
    expect(cleanPersonName("O'Neil-Smith Jr."), "O'Neil-Smith Jr.");
    expect(cleanPersonName('A'), isNull);
    expect(cleanPersonName('Abebe2'), isNull);
    expect(cleanPersonName('-Abebe'), isNull);
    expect(cleanPersonName('A' * 101), isNull);
  });

  test('version comparison', () {
    expect(compareVersions('1.0.0', '1.0.0'), 0);
    expect(compareVersions('1.9.3', '1.10.0'), -1);
    expect(compareVersions('2.0', '1.99.99'), 1);
    expect(compareVersions('1.2.0+7', '1.2.0'), 0);
  });

  test('remote config', () {
    final config = RemoteConfig.fromJson({
      'min_supported_version': {'customer': '1.2.0', 'driver': '1.0.0'},
      'support_phone': null,
      'languages': <Object?>[],
      'cities': [
        {'id': 'c1', 'name_en': 'Addis Ababa', 'name_am': 'አዲስ አበባ'},
      ],
      'legal': {'terms_version': 'draft-2026-12', 'privacy_version': null},
      'features': <String, Object?>{},
    });
    expect(config.requiresUpdate(TelalakiApp.customer, '1.1.9'), isTrue);
    expect(config.requiresUpdate(TelalakiApp.driver, '1.0.0'), isFalse);
    expect(config.cities.single.name('am'), 'አዲስ አበባ');
    expect(config.legalPublished, isFalse);
  });
}
