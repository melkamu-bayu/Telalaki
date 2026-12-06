import 'package:telalaki_core/telalaki_core.dart';
import 'package:test/test.dart';

void main() {
  test('dev flavor defaults to the emulator host', () {
    final c = AppConfig.parse(flavor: 'dev');
    expect(c.flavor, Flavor.dev);
    expect(c.apiBaseUrl.toString(), 'http://10.0.2.2:8000');
    expect(c.isProduction, isFalse);
  });

  test('prod flavor requires TLS', () {
    expect(
      () => AppConfig.parse(
        flavor: 'prod',
        apiBaseUrl: 'http://api.example.et',
        wsUrl: 'ws://rt.example.et',
      ),
      throwsArgumentError,
    );
    final c = AppConfig.parse(
      flavor: 'prod',
      apiBaseUrl: 'https://api.example.et',
      wsUrl: 'wss://rt.example.et',
    );
    expect(c.isProduction, isTrue);
  });

  test('staging flavor requires URLs', () {
    expect(() => AppConfig.parse(flavor: 'staging'), throwsArgumentError);
  });

  test('unknown flavor rejected', () {
    expect(() => AppConfig.parse(flavor: 'production'), throwsArgumentError);
  });
}
