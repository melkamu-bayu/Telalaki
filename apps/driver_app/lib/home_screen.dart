import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import 'l10n/app_localizations.dart';

/// Signed-in placeholder until onboarding (DS-05…) and going online arrive.
class HomeScreen extends ConsumerWidget {
  const HomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final controller = ref.watch(authControllerProvider);
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final name = controller.account?.user.fullName;
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.appTitle),
        actions: [
          IconButton(
            tooltip: AuthLocalizations.of(context).logout,
            icon: const Icon(Icons.logout),
            onPressed: controller.logout,
          ),
        ],
      ),
      body: Padding(
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (name != null)
              Text(l10n.homeGreeting(name), style: text.titleMedium),
            const SizedBox(height: TelalakiSpacing.sm),
            Text(l10n.homeHeading, style: text.headlineSmall),
            const SizedBox(height: TelalakiSpacing.lg),
            Text(l10n.registrationReceived, style: text.bodyLarge),
            const SizedBox(height: TelalakiSpacing.lg),
            Text(l10n.foundationNotice, style: text.bodyMedium),
          ],
        ),
      ),
    );
  }
}
