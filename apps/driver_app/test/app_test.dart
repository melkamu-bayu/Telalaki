import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_driver/main.dart';
import 'package:telalaki_core/telalaki_core.dart';

void main() {
  final config = AppConfig.parse(flavor: 'dev');

  testWidgets('shows the English home screen', (tester) async {
    await tester.pumpWidget(
      DriverApp(config: config, locale: const Locale('en')),
    );
    await tester.pumpAndSettle();
    expect(find.text('Telalaki Driver'), findsOneWidget);
    expect(find.text('Deliver goods and earn'), findsOneWidget);
  });

  testWidgets('supports Amharic', (tester) async {
    await tester.pumpWidget(
      DriverApp(config: config, locale: const Locale('am')),
    );
    await tester.pumpAndSettle();
    expect(
      find.text('Telalaki Driver'),
      findsOneWidget,
    ); // English fallback until translated
  });
}
