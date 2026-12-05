import 'package:flutter_test/flutter_test.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

void main() {
  test('light theme uses the Telalaki primary colour', () {
    final theme = TelalakiTheme.light();
    expect(theme.colorScheme.primary, TelalakiColors.primary);
    expect(theme.colorScheme.error, TelalakiColors.error);
  });

  test('dark theme uses the night primary colour', () {
    final theme = TelalakiTheme.dark();
    expect(theme.colorScheme.primary, TelalakiColors.darkPrimary);
    expect(theme.colorScheme.surface, TelalakiColors.darkSurface);
  });

  test('body text keeps line height >= 1.5 for Amharic', () {
    final t = TelalakiTheme.light().textTheme;
    expect(t.bodyLarge!.height, greaterThanOrEqualTo(1.5));
    expect(t.bodyMedium!.height, greaterThanOrEqualTo(1.5));
  });
}
