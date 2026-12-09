import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'capture.dart';

/// Takes a photo with the camera and warns when it looks blurry; the driver
/// may retake or keep it. Null when cancelled.
Future<Uint8List?> capturePhoto(
  BuildContext context,
  WidgetRef ref, {
  bool selfie = false,
}) async {
  final source = ref.read(photoSourceProvider);
  final isBlurry = ref.read(blurCheckProvider);
  while (true) {
    final bytes = await source.take(selfie: selfie);
    if (bytes == null || !context.mounted) return null;
    if (!await isBlurry(bytes) || !context.mounted) return bytes;
    final l10n = AppLocalizations.of(context);
    final retake = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(l10n.blurryTitle),
        content: Text(l10n.blurryBody),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(l10n.useAnyway),
          ),
          FilledButton(
            key: const Key('retake'),
            onPressed: () => Navigator.pop(context, true),
            child: Text(l10n.retake),
          ),
        ],
      ),
    );
    if (retake != true) return bytes;
  }
}

/// Text for an API failure on the onboarding screens.
String onboardingErrorText(BuildContext context, Object error) {
  final l10n = AppLocalizations.of(context);
  if (error is! ApiException) return l10n.errorTryAgain;
  return switch (error.code) {
    ApiException.networkError => AuthLocalizations.of(context).errorOffline,
    'UNSUPPORTED_FILE_TYPE' || 'FILE_REJECTED' => l10n.fileRejected,
    'FILE_TOO_LARGE' => l10n.fileTooLarge,
    'APPLICATION_LOCKED' => l10n.applicationLocked,
    'PLATE_ALREADY_REGISTERED' => l10n.plateTaken,
    'VEHICLE_ALREADY_REGISTERED' => l10n.vehicleAlreadyRegistered,
    'APPLICATION_INCOMPLETE' => l10n.applicationIncomplete,
    'RATE_LIMITED' => l10n.tooManyUploads,
    _ => l10n.errorTryAgain,
  };
}

/// Field errors of a 422 answer, by field name.
Map<String, String> fieldErrors(BuildContext context, Object error) {
  final l10n = AppLocalizations.of(context);
  if (error is! ApiException) return const {};
  return {
    for (final p in error.errors)
      p.field.split('.').last: switch (p.code) {
        'expired' => l10n.documentExpired,
        'required' => l10n.fieldRequired,
        'above_category_maximum' => p.message ?? l10n.aboveMaximum,
        'invalid_plate' => l10n.plateInvalid,
        'file_not_usable' => l10n.fileRejected,
        'not_available' => l10n.categoryUnavailable,
        _ => p.message ?? l10n.fieldInvalid,
      },
  };
}

/// Plain-language text for a review reason code (DOC-15 §4).
String reasonText(AppLocalizations l10n, String? code) => switch (code) {
  'BLURRY_IMAGE' => l10n.reasonBlurry,
  'EXPIRED' => l10n.reasonExpired,
  'MISMATCH' => l10n.reasonMismatch,
  'INVALID_CATEGORY' => l10n.reasonInvalidCategory,
  'SUSPECTED_FRAUD' => l10n.reasonFraud,
  _ => l10n.reasonOther,
};

String itemStatusText(AppLocalizations l10n, String status) => switch (status) {
  'MISSING' => l10n.statusMissing,
  'PROVIDED' => l10n.statusProvided,
  'PENDING' => l10n.statusPending,
  'APPROVED' => l10n.statusApproved,
  'REJECTED' => l10n.statusRejected,
  'EXPIRED' => l10n.statusExpired,
  _ => status,
};

/// Status icon and colour of a checklist line.
class StatusIcon extends StatelessWidget {
  const StatusIcon(this.status, {super.key});

  final String status;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final (icon, color) = switch (status) {
      'APPROVED' => (Icons.verified, TelalakiColors.success),
      'PENDING' || 'PROVIDED' => (Icons.check_circle_outline, scheme.primary),
      'REJECTED' || 'EXPIRED' => (Icons.error_outline, scheme.error),
      _ => (Icons.radio_button_unchecked, scheme.outline),
    };
    return Icon(icon, color: color, semanticLabel: status);
  }
}

/// A capture slot: label, status, optional rejection note and a thumbnail of
/// the photo just taken.
class CaptureTile extends StatelessWidget {
  const CaptureTile({
    super.key,
    required this.label,
    required this.status,
    this.note,
    this.preview,
    this.busy = false,
    this.onTap,
  });

  final String label;
  final String status;
  final String? note;
  final Uint8List? preview;
  final bool busy;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Card(
      margin: const EdgeInsets.only(bottom: TelalakiSpacing.sm),
      child: ListTile(
        minVerticalPadding: TelalakiSpacing.sm,
        leading: StatusIcon(status),
        title: Text(label),
        subtitle: Text([itemStatusText(l10n, status), ?note].join(' · ')),
        trailing: busy
            ? const SizedBox.square(
                dimension: 24,
                child: CircularProgressIndicator(strokeWidth: 2),
              )
            : preview != null
            ? ClipRRect(
                borderRadius: BorderRadius.circular(TelalakiSpacing.sm),
                child: Image.memory(
                  preview!,
                  width: 48,
                  height: 48,
                  fit: BoxFit.cover,
                ),
              )
            : Icon(Icons.photo_camera_outlined, semanticLabel: l10n.takePhoto),
        onTap: busy ? null : onTap,
      ),
    );
  }
}
