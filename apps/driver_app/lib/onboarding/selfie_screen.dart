import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'onboarding_api.dart';
import 'widgets.dart';

/// DS-06 live selfie: front camera only, retake allowed (API-062).
class SelfieScreen extends ConsumerStatefulWidget {
  const SelfieScreen({super.key});

  @override
  ConsumerState<SelfieScreen> createState() => _SelfieState();
}

class _SelfieState extends ConsumerState<SelfieScreen> {
  Uint8List? _photo;
  bool _busy = false;
  String? _error;

  Future<void> _take() async {
    final bytes = await capturePhoto(context, ref, selfie: true);
    if (bytes != null) setState(() => _photo = bytes);
  }

  Future<void> _save() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final api = ref.read(onboardingApiProvider);
      final id = await api.upload('DRIVER_SELFIE', _photo!);
      await api.setSelfie(id);
      if (mounted) Navigator.of(context).pop();
    } on SessionEndedException {
      // The router returns to phone entry.
    } on Object catch (e) {
      if (mounted) setState(() => _error = onboardingErrorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final scheme = Theme.of(context).colorScheme;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.stepSelfie)),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
          children: [
            Text(l10n.selfieGuide),
            const SizedBox(height: TelalakiSpacing.lg),
            Center(
              child: Container(
                width: 220,
                height: 280,
                decoration: BoxDecoration(
                  // Face framing guide.
                  borderRadius: const BorderRadius.all(
                    Radius.elliptical(110, 140),
                  ),
                  border: Border.all(color: scheme.primary, width: 3),
                ),
                clipBehavior: Clip.antiAlias,
                child: _photo == null
                    ? Icon(Icons.face, size: 96, color: scheme.outline)
                    : Image.memory(_photo!, fit: BoxFit.cover),
              ),
            ),
            const SizedBox(height: TelalakiSpacing.lg),
            OutlinedButton.icon(
              key: const Key('take-selfie'),
              onPressed: _busy ? null : _take,
              icon: const Icon(Icons.photo_camera_front),
              label: Text(_photo == null ? l10n.takeSelfie : l10n.retake),
            ),
            ErrorMessage(_error),
            const SizedBox(height: TelalakiSpacing.lg),
            PrimaryButton(
              key: const Key('save-selfie'),
              label: l10n.save,
              busy: _busy,
              onPressed: _photo == null ? null : _save,
            ),
          ],
        ),
      ),
    );
  }
}
