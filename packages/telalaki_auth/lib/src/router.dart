import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import 'auth_controller.dart';
import 'screens/code_screen.dart';
import 'screens/phone_screen.dart';
import 'screens/start_screens.dart';

/// Route paths of the sign-in flow.
abstract final class AuthRoutes {
  static const splash = '/splash';
  static const language = '/language';
  static const phone = '/phone';
  static const code = '/code';
  static const profile = '/profile';
  static const blocked = '/blocked';
  static const home = '/';
}

/// Guarded routes (DOC-11 §9): every navigation is redirected to the screen
/// that matches [AuthController.stage], so signed-out users never reach app
/// screens and signed-in users never see the sign-in flow.
GoRouter buildAuthRouter({
  required AuthController controller,
  required String appName,
  required WidgetBuilder profile,
  required WidgetBuilder home,
}) {
  String target() => switch (controller.stage) {
    AuthStage.starting || AuthStage.startFailed => AuthRoutes.splash,
    AuthStage.updateRequired || AuthStage.blocked => AuthRoutes.blocked,
    AuthStage.chooseLanguage => AuthRoutes.language,
    AuthStage.signedOut =>
      controller.challenge == null ? AuthRoutes.phone : AuthRoutes.code,
    AuthStage.needsProfile => AuthRoutes.profile,
    AuthStage.signedIn => AuthRoutes.home,
  };

  return GoRouter(
    initialLocation: AuthRoutes.splash,
    refreshListenable: controller,
    redirect: (context, state) {
      final wanted = target();
      // Signed-in users may move between app screens below home.
      if (wanted == AuthRoutes.home &&
          !_authOnly.contains(state.matchedLocation)) {
        return null;
      }
      return state.matchedLocation == wanted ? null : wanted;
    },
    routes: [
      GoRoute(
        path: AuthRoutes.splash,
        builder: (_, _) => SplashScreen(appName: appName),
      ),
      GoRoute(
        path: AuthRoutes.language,
        builder: (_, _) => const LanguageScreen(),
      ),
      GoRoute(
        path: AuthRoutes.phone,
        builder: (_, _) => PhoneScreen(initialPhone: controller.lastPhone),
      ),
      GoRoute(path: AuthRoutes.code, builder: (_, _) => const CodeScreen()),
      GoRoute(
        path: AuthRoutes.profile,
        builder: (context, _) => profile(context),
      ),
      GoRoute(
        path: AuthRoutes.blocked,
        builder: (_, _) => const BlockingScreen(),
      ),
      GoRoute(path: AuthRoutes.home, builder: (context, _) => home(context)),
    ],
  );
}

const _authOnly = {
  AuthRoutes.splash,
  AuthRoutes.language,
  AuthRoutes.phone,
  AuthRoutes.code,
  AuthRoutes.profile,
  AuthRoutes.blocked,
};
