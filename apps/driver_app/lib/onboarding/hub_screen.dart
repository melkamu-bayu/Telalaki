import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import '../money/money_screens.dart';
import '../work/outbox.dart';
import '../work/work_api.dart';
import '../work/work_screen.dart';
import 'identity_screen.dart';
import 'models.dart';
import 'onboarding_api.dart';
import 'selfie_screen.dart';
import 'vehicle_files_screen.dart';
import 'vehicle_screen.dart';
import 'widgets.dart';

/// Signed-in driver home until approval: the onboarding checklist (DS-05),
/// review and submit (DS-11) and the application status (DS-12).
class OnboardingHubScreen extends ConsumerStatefulWidget {
  const OnboardingHubScreen({super.key});

  @override
  ConsumerState<OnboardingHubScreen> createState() => _HubState();
}

class _HubState extends ConsumerState<OnboardingHubScreen> {
  Checklist? _checklist;
  Object? _loadError;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loadError = null);
    try {
      final checklist = await ref.read(onboardingApiProvider).checklist();
      if (mounted) setState(() => _checklist = checklist);
    } on SessionEndedException {
      // The router returns to phone entry.
    } on Object catch (e) {
      if (mounted) setState(() => _loadError = e);
    }
  }

  /// One tap used to sign out at once, even offline mid-job (A54, 2026-12-09).
  Future<void> _logout() async {
    final outbox = ref.read(outboxProvider);
    await outbox.load();
    // A refused step is not sent again after signing in; it needs support.
    final refused = outbox.all.any((s) => s.failed);
    final unsent = outbox.all.where((s) => !s.failed).length;
    final openJob = await ref.read(workApiProvider).hasOpenJob();
    if (!mounted) return;
    final l10n = AppLocalizations.of(context);
    final warn = openJob || unsent > 0 || refused;
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        key: const Key('logout-dialog'),
        title: Text(l10n.logoutTitle),
        content: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (openJob) ...[
                Text(l10n.logoutOpenJob, key: const Key('logout-open-job')),
                const SizedBox(height: 12),
              ],
              if (refused) ...[
                Text(l10n.logoutRefusedSteps, key: const Key('logout-refused')),
                const SizedBox(height: 12),
              ],
              if (unsent > 0) ...[
                Text(
                  l10n.logoutUnsentSteps(unsent),
                  key: const Key('logout-unsent'),
                ),
                const SizedBox(height: 12),
              ],
              Text(l10n.logoutBody),
            ],
          ),
        ),
        actions: [
          // With work at stake, staying is the prominent choice.
          if (warn)
            TextButton(
              key: const Key('logout-confirm'),
              onPressed: () => Navigator.pop(context, true),
              child: Text(l10n.logoutConfirm),
            )
          else
            TextButton(
              key: const Key('logout-stay'),
              onPressed: () => Navigator.pop(context, false),
              child: Text(l10n.stayLoggedIn),
            ),
          if (warn)
            FilledButton(
              key: const Key('logout-stay'),
              onPressed: () => Navigator.pop(context, false),
              child: Text(l10n.stayLoggedIn),
            )
          else
            FilledButton(
              key: const Key('logout-confirm'),
              onPressed: () => Navigator.pop(context, true),
              child: Text(l10n.logoutConfirm),
            ),
        ],
      ),
    );
    if (ok ?? false) await ref.read(authControllerProvider).logout();
  }

  Future<void> _open(OnboardingStep step) async {
    final screen = switch (step) {
      OnboardingStep.selfie => const SelfieScreen(),
      OnboardingStep.identity => IdentityScreen(checklist: _checklist!),
      OnboardingStep.vehicle => const VehicleScreen(),
      OnboardingStep.vehicleFiles => const VehicleFilesScreen(),
    };
    await Navigator.of(context)
        .push(MaterialPageRoute<void>(builder: (_) => screen));
    await _load();
  }

  Future<void> _review() async {
    final submitted = await Navigator.of(context).push(
      MaterialPageRoute<bool>(
        builder: (_) => ReviewScreen(checklist: _checklist!),
      ),
    );
    if (submitted ?? false) await _load();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final checklist = _checklist;
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.appTitle),
        actions: [
          IconButton(
            tooltip: AuthLocalizations.of(context).logout,
            icon: const Icon(Icons.logout),
            onPressed: _logout,
          ),
        ],
      ),
      body: SafeArea(
        child: checklist == null
            ? _loadError == null
                  ? const Center(child: CircularProgressIndicator())
                  : _Retry(
                      message: onboardingErrorText(context, _loadError!),
                      onRetry: _load,
                    )
            : RefreshIndicator(
                onRefresh: _load,
                child: ListView(
                  padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
                  children: [
                    _StatusBanner(checklist: checklist),
                    const SizedBox(height: TelalakiSpacing.lg),
                    if (checklist.status == 'ACTIVE')
                      const _Welcome()
                    else ...[
                      for (final step in OnboardingStep.values)
                        _StepCard(
                          step: step,
                          checklist: checklist,
                          onTap: checklist.editable ? () => _open(step) : null,
                        ),
                      if (checklist.editable) ...[
                        const SizedBox(height: TelalakiSpacing.lg),
                        PrimaryButton(
                          key: const Key('review-submit'),
                          label: l10n.reviewAndSubmit,
                          onPressed: checklist.canSubmit ? _review : null,
                        ),
                        if (!checklist.canSubmit)
                          Padding(
                            padding: const EdgeInsets.only(
                              top: TelalakiSpacing.sm,
                            ),
                            child: Text(l10n.completeStepsFirst),
                          ),
                      ],
                    ],
                  ],
                ),
              ),
      ),
    );
  }
}

class _Retry extends StatelessWidget {
  const _Retry({required this.message, required this.onRetry});

  final String message;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => Center(
    child: Padding(
      padding: const EdgeInsets.all(TelalakiSpacing.xl),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(message, textAlign: TextAlign.center),
          const SizedBox(height: TelalakiSpacing.lg),
          OutlinedButton(
            onPressed: onRetry,
            child: Text(AppLocalizations.of(context).retry),
          ),
        ],
      ),
    ),
  );
}

/// DS-12: what happens next, by driver status.
class _StatusBanner extends ConsumerWidget {
  const _StatusBanner({required this.checklist});

  final Checklist checklist;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final support = ref.watch(authControllerProvider).config?.supportPhone;
    final (title, body) = switch (checklist.status) {
      'REGISTERED' => (l10n.statusRegisteredTitle, l10n.statusRegisteredBody),
      'PENDING_REVIEW' => (l10n.statusPendingTitle, l10n.statusPendingBody),
      'CHANGES_REQUESTED' => (l10n.statusChangesTitle, l10n.statusChangesBody),
      'ACTIVE' => (l10n.statusActiveTitle, l10n.statusActiveBody),
      'REJECTED' => (l10n.statusRejectedTitle, l10n.statusRejectedBody),
      'SUSPENDED' => (l10n.statusSuspendedTitle, l10n.statusSuspendedBody),
      _ => (l10n.statusDeactivatedTitle, l10n.statusDeactivatedBody),
    };
    final (code, note) = _split(checklist.statusReason);
    return Card(
      key: Key('status-${checklist.status}'),
      color: Theme.of(context).colorScheme.primaryContainer,
      child: Padding(
        padding: const EdgeInsets.all(TelalakiSpacing.lg),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: text.titleLarge),
            const SizedBox(height: TelalakiSpacing.sm),
            Text(body),
            if (checklist.status == 'REJECTED' && code != null) ...[
              const SizedBox(height: TelalakiSpacing.sm),
              Text(reasonText(l10n, code), style: text.titleSmall),
            ],
            if (note != null && checklist.status != 'ACTIVE') ...[
              const SizedBox(height: TelalakiSpacing.sm),
              Text(note),
            ],
            if (support != null &&
                const {
                  'REJECTED',
                  'SUSPENDED',
                  'DEACTIVATED',
                }.contains(checklist.status)) ...[
              const SizedBox(height: TelalakiSpacing.sm),
              Text(l10n.supportContact(support)),
            ],
          ],
        ),
      ),
    );
  }

  /// Driver `status_reason`: `CODE`, `CODE: note` or a free note.
  static (String?, String?) _split(String? reason) {
    if (reason == null) return (null, null);
    final match = RegExp(r'^([A-Z_]+)(?:: (.*))?$').firstMatch(reason);
    if (match == null) return (null, reason);
    return (match.group(1), match.group(2));
  }
}

class _StepCard extends StatelessWidget {
  const _StepCard({required this.step, required this.checklist, this.onTap});

  final OnboardingStep step;
  final Checklist checklist;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final items = checklist.step(step);
    final title = switch (step) {
      OnboardingStep.selfie => l10n.stepSelfie,
      OnboardingStep.identity => l10n.stepIdentity,
      OnboardingStep.vehicle => l10n.stepVehicle,
      OnboardingStep.vehicleFiles => l10n.stepVehicleFiles,
    };
    final required = [
      for (final i in items)
        if (i.required) i,
    ];
    final status = required.isEmpty
        ? 'MISSING'
        : required.any((i) => i.needsFix)
        ? 'REJECTED'
        : required.every((i) => i.status == 'APPROVED')
        ? 'APPROVED'
        : required.every((i) => i.done)
        ? 'PENDING'
        : 'MISSING';
    final fixes = [
      for (final i in required)
        if (i.needsFix) i,
    ];
    final subtitle = step == OnboardingStep.vehicleFiles && required.isEmpty
        ? l10n.addVehicleFirst
        : itemStatusText(l10n, status == 'PENDING' ? 'PROVIDED' : status);
    return Card(
      margin: const EdgeInsets.only(bottom: TelalakiSpacing.sm),
      child: ListTile(
        key: Key('step-${step.name}'),
        leading: StatusIcon(status),
        title: Text(title),
        subtitle: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(subtitle),
            for (final item in fixes)
              Text(
                '${reasonText(l10n, item.rejectionCode)}'
                '${item.rejectionNote == null ? '' : ' — ${item.rejectionNote}'}',
                style: TextStyle(color: Theme.of(context).colorScheme.error),
              ),
          ],
        ),
        trailing: onTap == null ? null : const Icon(Icons.chevron_right),
        onTap: onTap,
      ),
    );
  }
}

/// DS-12 approved: welcome and the training checklist.
class _Welcome extends StatelessWidget {
  const _Welcome();

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(l10n.trainingTitle, style: text.titleMedium),
        const SizedBox(height: TelalakiSpacing.sm),
        for (final line in [
          l10n.trainingGoodsOnly,
          l10n.trainingSafety,
          l10n.trainingDeliveryCode,
          l10n.trainingCash,
        ])
          ListTile(
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.check),
            title: Text(line),
          ),
        const SizedBox(height: TelalakiSpacing.lg),
        PrimaryButton(
          key: const Key('go-to-work'),
          label: l10n.goToWork,
          onPressed: () => Navigator.of(
            context,
          ).push(MaterialPageRoute<void>(builder: (_) => const WorkScreen())),
        ),
        const SizedBox(height: TelalakiSpacing.md),
        const AccountMenu(),
      ],
    );
  }
}

/// DS-11 review & submit.
class ReviewScreen extends ConsumerStatefulWidget {
  const ReviewScreen({super.key, required this.checklist});

  final Checklist checklist;

  @override
  ConsumerState<ReviewScreen> createState() => _ReviewState();
}

class _ReviewState extends ConsumerState<ReviewScreen> {
  bool _truthful = false;
  bool _goodsOnly = false;
  bool _busy = false;
  String? _error;

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(onboardingApiProvider).submit();
      if (mounted) Navigator.of(context).pop(true);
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
    return Scaffold(
      appBar: AppBar(title: Text(l10n.reviewTitle)),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
          children: [
            for (final item in widget.checklist.items)
              if (item.required)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: StatusIcon(item.status),
                  title: Text(itemLabel(l10n, item.key)),
                  subtitle: Text(itemStatusText(l10n, item.status)),
                ),
            const Divider(),
            CheckboxListTile(
              key: const Key('truthful-checkbox'),
              value: _truthful,
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              title: Text(l10n.consentTruthful),
              onChanged: (v) => setState(() => _truthful = v ?? false),
            ),
            CheckboxListTile(
              key: const Key('goods-checkbox'),
              value: _goodsOnly,
              contentPadding: EdgeInsets.zero,
              controlAffinity: ListTileControlAffinity.leading,
              title: Text(l10n.consentGoodsOnly),
              onChanged: (v) => setState(() => _goodsOnly = v ?? false),
            ),
            Padding(
              padding: const EdgeInsets.symmetric(vertical: TelalakiSpacing.sm),
              child: Text(l10n.commissionTermsLater),
            ),
            ErrorMessage(_error),
            const SizedBox(height: TelalakiSpacing.lg),
            PrimaryButton(
              key: const Key('submit-application'),
              label: l10n.submitApplication,
              busy: _busy,
              onPressed: _truthful && _goodsOnly ? _submit : null,
            ),
          ],
        ),
      ),
    );
  }
}

/// Name of a checklist line.
String itemLabel(AppLocalizations l10n, String key) {
  final (kind, detail) = switch (key.split(':')) {
    [final k, final d] => (k, d),
    [final k] => (k, ''),
    _ => (key, ''),
  };
  return switch (kind) {
    'SELFIE' => l10n.itemSelfie,
    'IDENTITY' => l10n.itemIdentity,
    'DRIVING_LICENCE' => l10n.itemLicence,
    'VEHICLE' => l10n.itemVehicle,
    'VEHICLE_DOCUMENT' => documentLabel(l10n, detail),
    'VEHICLE_PHOTO' => photoLabel(l10n, detail),
    'TIN_CERTIFICATE' => l10n.itemTin,
    'POLICE_CLEARANCE' => l10n.itemPolice,
    _ => key,
  };
}

String documentLabel(AppLocalizations l10n, String type) => switch (type) {
  'LIBRE' => l10n.docLibre,
  'INSURANCE' => l10n.docInsurance,
  'INSPECTION' => l10n.docInspection,
  'OWNER_AUTHORISATION' => l10n.docOwnerAuthorisation,
  _ => type,
};

String photoLabel(AppLocalizations l10n, String angle) => switch (angle) {
  'FRONT' => l10n.photoFront,
  'BACK' => l10n.photoBack,
  'LEFT' => l10n.photoLeft,
  'RIGHT' => l10n.photoRight,
  'CARGO_AREA' => l10n.photoCargoArea,
  'CARRIER_BOX' => l10n.photoCarrierBox,
  'TRUNK' => l10n.photoTrunk,
  'INTERIOR_SEATS_FOLDED' => l10n.photoSeatsFolded,
  _ => angle,
};
