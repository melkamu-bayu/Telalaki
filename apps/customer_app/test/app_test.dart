import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_customer/main.dart';
import 'package:telalaki_core/telalaki_core.dart';

void main() {
  final config = AppConfig.parse(flavor: 'dev');

  testWidgets('shows the English home screen', (tester) async {
    await tester.pumpWidget(
      CustomerApp(config: config, locale: const Locale('en')),
    );
    await tester.pumpAndSettle();
    expect(find.text('Telalaki'), findsOneWidget);
    expect(find.text('Send goods with the right vehicle'), findsOneWidget);
  });

  testWidgets('supports Amharic', (tester) async {
    await tester.pumpWidget(
      CustomerApp(config: config, locale: const Locale('am')),
    );
    await tester.pumpAndSettle();
    expect(find.text('ተላላኪ'), findsOneWidget);
  });
}
