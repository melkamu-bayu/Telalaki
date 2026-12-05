import 'package:cupertino_ui/cupertino_ui.dart'
    show GlobalCupertinoLocalizations;
import 'package:flutter_localizations/flutter_localizations.dart'
    show GlobalWidgetsLocalizations;
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import 'l10n/app_localizations.dart';

void main() {
  runApp(DriverApp(config: AppConfig.fromEnvironment()));
}

class DriverApp extends StatelessWidget {
  const DriverApp({super.key, required this.config, this.locale});

  final AppConfig config;

  /// Overrides the device locale (tests, later the in-app language setting FR-SYS-12).
  final Locale? locale;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
      theme: TelalakiTheme.light(),
      darkTheme: TelalakiTheme.dark(),
      locale: locale,
      supportedLocales: AppLocalizations.supportedLocales,
      localizationsDelegates: const [
        AppLocalizations.delegate,
        GlobalMaterialLocalizations.delegate,
        GlobalWidgetsLocalizations.delegate,
        GlobalCupertinoLocalizations.delegate,
      ],
      debugShowCheckedModeBanner: !config.isProduction,
      home: const HomePlaceholder(),
    );
  }
}

/// Milestone 1 placeholder. Real screens start in Milestone 4.
class HomePlaceholder extends StatelessWidget {
  const HomePlaceholder({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.appTitle)),
      body: Padding(
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(l10n.homeHeading, style: text.headlineSmall),
            const SizedBox(height: TelalakiSpacing.lg),
            Text(l10n.foundationNotice, style: text.bodyLarge),
          ],
        ),
      ),
    );
  }
}
