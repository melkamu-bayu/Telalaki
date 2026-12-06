import 'dart:async';

import 'package:cupertino_ui/cupertino_ui.dart'
    show GlobalCupertinoLocalizations;
import 'package:flutter_localizations/flutter_localizations.dart'
    show GlobalWidgetsLocalizations;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import 'l10n/app_localizations.dart';
import 'onboarding/hub_screen.dart';
import 'profile_screen.dart';
import 'work/outbox.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  final config = AppConfig.fromEnvironment();
  final controller = await createAuthController(
    config: config,
    app: TelalakiApp.driver,
  );
  unawaited(controller.start());
  // Job steps saved offline survive restarts (DOC-12 §8).
  final outbox = await FileOutboxStore.open();
  runApp(
    DriverApp(
      config: config,
      controller: controller,
      overrides: [outboxStoreProvider.overrideWithValue(outbox)],
    ),
  );
}

class DriverApp extends StatefulWidget {
  const DriverApp({
    super.key,
    required this.config,
    required this.controller,
    this.locale,
    this.overrides = const [],
  });

  final AppConfig config;
  final AuthController controller;

  /// Overrides the chosen or device language (tests).
  final Locale? locale;

  /// Provider overrides (tests: camera, storage).
  final List<Override> overrides;

  @override
  State<DriverApp> createState() => _DriverAppState();
}

class _DriverAppState extends State<DriverApp> {
  late final GoRouter _router = buildAuthRouter(
    controller: widget.controller,
    appName: 'ተላላኪ ሹፌር · Telalaki Driver',
    profile: (_) => const DriverProfileScreen(),
    home: (_) => const OnboardingHubScreen(),
  );

  @override
  void dispose() {
    _router.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return ProviderScope(
      overrides: [
        authControllerProvider.overrideWithValue(widget.controller),
        ...widget.overrides,
      ],
      child: ListenableBuilder(
        listenable: widget.controller,
        builder: (context, _) {
          final chosen = widget.controller.language;
          return MaterialApp.router(
            onGenerateTitle: (context) => AppLocalizations.of(context).appTitle,
            theme: TelalakiTheme.light(),
            darkTheme: TelalakiTheme.dark(),
            locale: widget.locale ?? (chosen == null ? null : Locale(chosen)),
            supportedLocales: AppLocalizations.supportedLocales,
            localizationsDelegates: const [
              AppLocalizations.delegate,
              AuthLocalizations.delegate,
              GlobalMaterialLocalizations.delegate,
              GlobalWidgetsLocalizations.delegate,
              GlobalCupertinoLocalizations.delegate,
            ],
            debugShowCheckedModeBanner: !widget.config.isProduction,
            routerConfig: _router,
          );
        },
      ),
    );
  }
}
