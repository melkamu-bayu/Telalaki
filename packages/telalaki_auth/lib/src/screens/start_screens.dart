import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../auth_controller.dart';
import '../l10n/auth_localizations.dart';
import '../widgets.dart';

/// CS-01 / DS-01: splash while app-config and the session load; retry on failure.
class SplashScreen extends ConsumerWidget {
  const SplashScreen({super.key, required this.appName});

  final String appName;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final controller = ref.watch(authControllerProvider);
    return ListenableBuilder(
      listenable: controller,
      builder: (context, _) {
        final failed = controller.stage == AuthStage.startFailed;
        final l10n = AuthLocalizations.of(context);
        return Scaffold(
          body: SafeArea(
            child: Center(
              child: Padding(
                padding: const EdgeInsets.all(TelalakiSpacing.xl),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(
                      appName,
                      style: Theme.of(context).textTheme.displaySmall,
                    ),
                    const SizedBox(height: TelalakiSpacing.xxl),
                    if (!failed)
                      const CircularProgressIndicator()
                    else ...[
                      Text(
                        l10n.startErrorTitle,
                        style: Theme.of(context).textTheme.titleMedium,
                      ),
                      const SizedBox(height: TelalakiSpacing.sm),
                      Text(l10n.errorOffline, textAlign: TextAlign.center),
                      const SizedBox(height: TelalakiSpacing.xl),
                      PrimaryButton(
                        label: l10n.retry,
                        onPressed: controller.start,
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        );
      },
    );
  }
}

/// CS-02 / DS-02: Amharic or English. Applied immediately.
class LanguageScreen extends ConsumerWidget {
  const LanguageScreen({super.key});

  static const options = [('am', 'አማርኛ'), ('en', 'English')];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final controller = ref.watch(authControllerProvider);
    final l10n = AuthLocalizations.of(context);
    final current = Localizations.localeOf(context).languageCode;
    return AuthScaffold(
      title: l10n.languageTitle,
      children: [
        RadioGroup<String>(
          groupValue: current,
          onChanged: (code) {
            if (code != null) controller.selectLanguage(code);
          },
          child: Column(
            children: [
              for (final (code, name) in options)
                RadioListTile<String>(
                  value: code,
                  title: Text(
                    name,
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                ),
            ],
          ),
        ),
        const SizedBox(height: TelalakiSpacing.xl),
        PrimaryButton(
          label: l10n.continueButton,
          onPressed: () => controller.chooseLanguage(current),
        ),
      ],
    );
  }
}

/// Force update (TC-CUS-038) and blocked accounts (FR-AUTH-10, CS-29 / DS-31).
class BlockingScreen extends ConsumerWidget {
  const BlockingScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final controller = ref.watch(authControllerProvider);
    final l10n = AuthLocalizations.of(context);
    final (title, body) = switch (controller.stage) {
      AuthStage.updateRequired => (l10n.updateTitle, l10n.updateBody),
      _ when controller.account?.user.status == 'DELETION_REQUESTED' => (
        l10n.deletionTitle,
        l10n.deletionBody,
      ),
      _ => (l10n.suspendedTitle, l10n.suspendedBody),
    };
    final phone = controller.config?.supportPhone;
    return AuthScaffold(
      title: title,
      children: [
        Text(body, style: Theme.of(context).textTheme.bodyLarge),
        if (phone != null) ...[
          const SizedBox(height: TelalakiSpacing.lg),
          Text(l10n.supportPhone(displayEtPhone(phone))),
        ],
        if (controller.account != null) ...[
          const SizedBox(height: TelalakiSpacing.xxl),
          OutlinedButton(
            onPressed: controller.logout,
            child: Text(l10n.logout),
          ),
        ],
      ],
    );
  }
}
