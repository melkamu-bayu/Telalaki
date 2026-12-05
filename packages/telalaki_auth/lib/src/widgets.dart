import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import 'auth_controller.dart';
import 'l10n/auth_localizations.dart';

/// The app's [AuthController]; overridden in each app's `main`.
final authControllerProvider = Provider<AuthController>(
  (ref) => throw UnimplementedError('override authControllerProvider in main'),
);

/// mm:ss for a wait in seconds.
String formatWait(int seconds) {
  final m = (seconds ~/ 60).toString().padLeft(2, '0');
  final s = (seconds % 60).toString().padLeft(2, '0');
  return '$m:$s';
}

/// User-facing text for an API failure on the sign-in screens.
String authErrorText(AuthLocalizations l10n, Object error) {
  if (error is! ApiException) return l10n.errorGeneric;
  return switch (error.code) {
    ApiException.networkError => l10n.errorOffline,
    'RATE_LIMITED' => l10n.errorRateLimited(formatWait(error.retryAfter ?? 60)),
    'OTP_INVALID' => l10n.codeInvalid(error.remainingAttempts ?? 0),
    'OTP_EXPIRED' => l10n.codeExpired,
    'PROVIDER_UNAVAILABLE' => l10n.errorSmsUnavailable,
    'VALIDATION_ERROR' when error.errors.any((e) => e.field == 'phone') =>
      l10n.phoneInvalid,
    _ => l10n.errorGeneric,
  };
}

/// Standard padded body for the auth screens.
class AuthScaffold extends StatelessWidget {
  const AuthScaffold({
    super.key,
    required this.children,
    this.title,
    this.onBack,
  });

  final String? title;
  final VoidCallback? onBack;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: title == null ? null : Text(title!),
        automaticallyImplyLeading: false,
        leading: onBack == null ? null : BackButton(onPressed: onBack),
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: children,
          ),
        ),
      ),
    );
  }
}

/// Error line under a field or button, announced to screen readers.
class ErrorMessage extends StatelessWidget {
  const ErrorMessage(this.message, {super.key});

  final String? message;

  @override
  Widget build(BuildContext context) {
    if (message == null) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(top: TelalakiSpacing.sm),
      child: Semantics(
        liveRegion: true,
        child: Text(
          message!,
          style: TextStyle(color: Theme.of(context).colorScheme.error),
        ),
      ),
    );
  }
}

/// Full-width primary button with a busy state.
class PrimaryButton extends StatelessWidget {
  const PrimaryButton({
    super.key,
    required this.label,
    this.onPressed,
    this.busy = false,
  });

  final String label;
  final VoidCallback? onPressed;
  final bool busy;

  @override
  Widget build(BuildContext context) {
    return FilledButton(
      onPressed: busy ? null : onPressed,
      style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
      child: busy
          ? const SizedBox.square(
              dimension: 20,
              child: CircularProgressIndicator(strokeWidth: 2),
            )
          : Text(label),
    );
  }
}
