import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import '../onboarding/capture.dart';
import 'outbox.dart';
import 'work_api.dart';
import 'work_screen.dart';

/// A fix worse than this may arrive outside the geofence with a reason
/// (DOC-15 §3; the backend decides).
const poorFixM = 100.0;

/// How often an open job is refreshed (the customer may cancel).
const jobRefresh = Duration(seconds: 15);

String jobStatusLabel(AppLocalizations l10n, String status) => switch (status) {
  'DRIVER_ASSIGNED' => l10n.jobGoToPickup,
  'ARRIVED_AT_PICKUP' => l10n.jobAtPickup,
  'LOADING' => l10n.jobLoading,
  'IN_TRANSIT' => l10n.jobInTransit,
  'ARRIVED_AT_DROPOFF' => l10n.jobAtDropoff,
  'DELIVERED' => l10n.jobDelivered,
  'COMPLETED' => l10n.jobCompleted,
  'DELIVERY_FAILED' => l10n.jobDeliveryFailed,
  'CANCELLED' => l10n.jobCancelled,
  _ => l10n.jobReleased,
};

/// DS-16…DS-22: one accepted job from pickup to cash and rating.
class JobScreen extends ConsumerStatefulWidget {
  const JobScreen({super.key, required this.job});

  final Job job;

  @override
  ConsumerState<JobScreen> createState() => _JobScreenState();
}

class _JobScreenState extends ConsumerState<JobScreen> {
  late Job _job = widget.job;
  bool _busy = false;
  String? _error;
  String? _notice;

  /// When the driver opened the dialler (sent with a no-show, FR-DRV-13).
  final _calls = <DateTime>[];

  /// One event id per action, kept until the server accepts it, so a retry
  /// after a lost answer is applied once (FR-DRV-16).
  final _eventIds = <String, String>{};

  /// The arrival refused for distance with a poor fix: may be sent with a reason.
  String? _overrideFor;
  final _overrideReason = TextEditingController();
  Timer? _timer;

  WorkApi get _api => ref.read(workApiProvider);

  @override
  void initState() {
    super.initState();
    _timer = Timer.periodic(jobRefresh, (_) => _sync());
    // Steps saved before a restart are sent as soon as the job is open.
    WidgetsBinding.instance.addPostFrameCallback((_) => _sync());
  }

  @override
  void dispose() {
    _timer?.cancel();
    _overrideReason.dispose();
    super.dispose();
  }

  Future<void> _reload({bool quiet = false}) async {
    if (_busy) return;
    try {
      final job = await _api.job(_job.id);
      if (mounted) setState(() => _job = job);
    } on Object catch (e) {
      if (!quiet && mounted) setState(() => _error = workErrorText(context, e));
    }
  }

  /// Steps saved on the device and not yet accepted, oldest first.
  List<PendingStep> get _queued => ref.read(outboxProvider).stepsFor(_job.id);

  /// The status the driver has reached, counting steps still queued. Steps go in
  /// order, so after a refused one nothing later can apply: the server's status
  /// stands (the A54 showed "Delivered" while the trip was in transit).
  String get _status {
    final q = _queued;
    if (q.isEmpty || q.any((s) => s.failed)) return _job.status;
    return stepTarget[q.last.type]!;
  }

  Set<String> get _allowed {
    final q = _queued;
    if (q.any((s) => s.failed)) return const {};
    if (q.isEmpty) return _job.allowedEvents.toSet();
    return offlineNext(_status).toSet();
  }

  Future<void> _sync() async {
    await ref.read(outboxProvider).sync();
    if (mounted) await _reload(quiet: true);
  }

  /// Takes one step; returns an error text, or null when applied or saved.
  Future<String?> _send(
    String type, [
    Json payload = const {},
    List<Uint8List> photos = const [],
    String? purpose,
  ]) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    Fix? fix;
    try {
      fix = await ref.read(fixSourceProvider).current();
      if (offlineSteps.contains(type)) {
        final result = await ref
            .read(outboxProvider)
            .take(
              tripId: _job.id,
              type: type,
              fix: fix,
              payload: payload,
              photos: [for (final b in photos) (purpose!, b)],
            );
        switch (result) {
          case StepApplied(:final job):
            if (mounted) {
              setState(() {
                _job = job;
                _overrideFor = null;
                _overrideReason.clear();
              });
            }
            return null;
          case StepQueued():
            if (mounted) {
              setState(() {
                _overrideFor = null;
                _overrideReason.clear();
              });
            }
            return null;
          case StepRejected(:final error):
            throw error;
        }
      }
      // Cancellations and no-shows are decided online only.
      final id = _eventIds.putIfAbsent(type, newUuid);
      final job = await _api.event(
        _job.id,
        eventId: id,
        type: type,
        clientTime: DateTime.now(),
        location: fix.toEventLocation(),
        payload: payload,
      );
      _eventIds.remove(type);
      if (!mounted) return null;
      setState(() => _job = job);
      return null;
    } on Object catch (e) {
      if (!mounted) return null;
      final poor = fix != null && (fix.accuracyM ?? poorFixM + 1) > poorFixM;
      final text = workErrorText(context, e);
      setState(() {
        if (e is ApiException && e.code == 'GEOFENCE_VIOLATION' && poor) {
          _overrideFor = type;
        }
        if (e is ApiException && e.code == 'INVALID_STATE_TRANSITION') {
          _eventIds.remove(type);
          unawaited(_reload(quiet: true));
        }
      });
      return text;
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _simple(String type, [Json payload = const {}]) async {
    final error = await _send(type, payload);
    if (error != null && mounted) setState(() => _error = error);
  }

  Future<void> _call(String phone) async {
    final opened = await ref.read(dialerProvider).call(phone);
    if (opened) {
      _calls.add(DateTime.now());
    } else if (mounted) {
      await Clipboard.setData(ClipboardData(text: phone));
      if (mounted) {
        setState(() => _notice = AppLocalizations.of(context).phoneCopied);
      }
    }
  }

  Future<void> _sheet(Widget sheet) => showModalBottomSheet<void>(
    context: context,
    isScrollControlled: true,
    builder: (_) => Padding(
      padding: EdgeInsets.only(
        bottom: MediaQuery.of(context).viewInsets.bottom,
      ),
      child: sheet,
    ),
  );

  Future<void> _pickedUp() {
    final l10n = AppLocalizations.of(context);
    return _sheet(
      ProofSheet(
        title: l10n.pickedUpTitle,
        purpose: 'PICKUP_PHOTO',
        askMismatch: true,
        confirmLabel: l10n.confirmPickedUp,
        onSubmit: (p, photos) => _send('PICKED_UP', p, photos, 'PICKUP_PHOTO'),
      ),
    );
  }

  Future<void> _deliver() {
    final l10n = AppLocalizations.of(context);
    return _sheet(
      ProofSheet(
        title: l10n.deliverTitle,
        purpose: 'DELIVERY_PHOTO',
        askCode: true,
        receiverName: _job.receiverName,
        confirmLabel: l10n.confirmDelivered,
        onSubmit: (p, photos) =>
            _send('DELIVERED', p, photos, 'DELIVERY_PHOTO'),
      ),
    );
  }

  Future<void> _cannotDeliver() {
    final l10n = AppLocalizations.of(context);
    return _sheet(
      ProofSheet(
        title: l10n.cannotDeliverTitle,
        purpose: 'DELIVERY_PHOTO',
        reasons: {
          'RECEIVER_ABSENT': l10n.reasonReceiverAbsent,
          'RECEIVER_REFUSED': l10n.reasonReceiverRefused,
          'ADDRESS_UNREACHABLE': l10n.reasonAddressUnreachable,
          'CARGO_DAMAGED': l10n.reasonCargoDamaged,
          'VEHICLE_BREAKDOWN': l10n.reasonBreakdown,
          'OTHER': l10n.reasonOther,
        },
        confirmLabel: l10n.confirmCannotDeliver,
        onSubmit: (p, photos) =>
            _send('CANNOT_DELIVER', p, photos, 'DELIVERY_PHOTO'),
      ),
    );
  }

  Future<void> _cancel() {
    final l10n = AppLocalizations.of(context);
    return _sheet(
      ProofSheet(
        title: l10n.cancelJobTitle,
        purpose: null,
        reasons: {
          'VEHICLE_BREAKDOWN': l10n.reasonBreakdown,
          'CARGO_MISMATCH': l10n.reasonCargoMismatch,
          'PROHIBITED_GOODS': l10n.reasonProhibited,
          'VEHICLE_UNSUITABLE': l10n.reasonVehicleUnsuitable,
          'EMERGENCY': l10n.reasonEmergency,
          'OTHER': l10n.reasonOther,
        },
        warning: l10n.cancelJobWarning,
        confirmLabel: l10n.confirmCancelJob,
        onSubmit: (p, _) => _send('DRIVER_CANCEL', p),
      ),
    );
  }

  Future<void> _noShow() async {
    final l10n = AppLocalizations.of(context);
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: Text(l10n.noShowTitle),
        content: Text(l10n.noShowBody(_calls.length)),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(l10n.back),
          ),
          TextButton(
            key: const Key('confirm-no-show'),
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(l10n.confirmNoShow),
          ),
        ],
      ),
    );
    if (ok != true) return;
    await _simple('CUSTOMER_NO_SHOW', {
      'call_attempts': [for (final c in _calls) c.toUtc().toIso8601String()],
    });
  }

  Widget _place(String label, JobPlace p, int floors) {
    final l10n = AppLocalizations.of(context);
    return ListTile(
      contentPadding: EdgeInsets.zero,
      leading: const Icon(Icons.place),
      title: Text(p.address),
      subtitle: Text(
        [
          label,
          if (p.landmark != null && p.landmark!.isNotEmpty) p.landmark!,
          if (floors > 0) l10n.floorsCount(floors),
          '${p.lat.toStringAsFixed(5)}, ${p.lng.toStringAsFixed(5)}',
        ].join(' · '),
      ),
    );
  }

  List<Widget> _actions(AppLocalizations l10n) {
    final e = _allowed;
    final online = _queued.isEmpty;
    final ready = !_busy;
    return [
      if (e.contains('ARRIVED_AT_PICKUP'))
        PrimaryButton(
          key: const Key('event-ARRIVED_AT_PICKUP'),
          label: l10n.arrivedPickup,
          busy: _busy,
          onPressed: () => _simple('ARRIVED_AT_PICKUP'),
        ),
      if (e.contains('START_LOADING'))
        PrimaryButton(
          key: const Key('event-START_LOADING'),
          label: l10n.startLoading,
          busy: _busy,
          onPressed: () => _simple('START_LOADING'),
        ),
      if (e.contains('PICKED_UP'))
        PrimaryButton(
          key: const Key('event-PICKED_UP'),
          label: l10n.pickedUp,
          busy: _busy,
          onPressed: _pickedUp,
        ),
      if (e.contains('ARRIVED_AT_DROPOFF'))
        PrimaryButton(
          key: const Key('event-ARRIVED_AT_DROPOFF'),
          label: l10n.arrivedDropoff,
          busy: _busy,
          onPressed: () => _simple('ARRIVED_AT_DROPOFF'),
        ),
      if (e.contains('DELIVERED'))
        PrimaryButton(
          key: const Key('event-DELIVERED'),
          label: l10n.deliver,
          busy: _busy,
          onPressed: _deliver,
        ),
      if (_overrideFor != null) ...[
        const SizedBox(height: TelalakiSpacing.md),
        Text(l10n.poorGpsHelp),
        TextField(
          key: const Key('override-reason'),
          controller: _overrideReason,
          maxLength: 300,
          onChanged: (_) => setState(() {}),
          decoration: InputDecoration(labelText: l10n.overrideReason),
        ),
        OutlinedButton(
          key: const Key('arrive-anyway'),
          onPressed: ready && _overrideReason.text.trim().length >= 10
              ? () => _simple(_overrideFor!, {
                  'geofence_override_reason': _overrideReason.text.trim(),
                })
              : null,
          child: Text(l10n.arriveAnyway),
        ),
      ],
      const SizedBox(height: TelalakiSpacing.sm),
      if (online && e.contains('CUSTOMER_NO_SHOW'))
        OutlinedButton(
          key: const Key('event-CUSTOMER_NO_SHOW'),
          onPressed: ready ? _noShow : null,
          child: Text(l10n.customerNoShow),
        ),
      if (e.contains('CANNOT_DELIVER'))
        OutlinedButton(
          key: const Key('event-CANNOT_DELIVER'),
          onPressed: ready ? _cannotDeliver : null,
          child: Text(l10n.cannotDeliver),
        ),
      if (online && e.contains('DRIVER_CANCEL'))
        TextButton(
          key: const Key('event-DRIVER_CANCEL'),
          onPressed: ready ? _cancel : null,
          child: Text(l10n.cancelJob),
        ),
    ];
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    ref.watch(outboxProvider);
    final queued = _queued;
    final j = _job;
    final toPickup = j.beforePickup;
    final finished =
        queued.isEmpty &&
        j.allowedEvents.isEmpty &&
        j.cashSantim == null &&
        !(j.canRate && j.myStars == null);
    return Scaffold(
      appBar: AppBar(title: Text(j.reference)),
      body: RefreshIndicator(
        onRefresh: _reload,
        child: ListView(
          padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
          children: [
            Text(
              jobStatusLabel(l10n, _status),
              key: const Key('job-status'),
              style: text.headlineSmall,
            ),
            Text(l10n.youEarn(formatEtb(j.earningSantim))),
            const SizedBox(height: TelalakiSpacing.md),
            _place(l10n.pickupLabel, j.pickup, j.floorsPickup),
            _place(l10n.dropoffLabel, j.dropoff, j.floorsDropoff),
            Card(
              child: ListTile(
                leading: const Icon(Icons.person),
                title: Text(toPickup ? j.customerName : j.receiverName),
                subtitle: Text(toPickup ? j.customerPhone : j.receiverPhone),
                trailing: IconButton(
                  key: const Key('call'),
                  tooltip: l10n.callTooltip,
                  icon: const Icon(Icons.call),
                  onPressed: () =>
                      _call(toPickup ? j.customerPhone : j.receiverPhone),
                ),
              ),
            ),
            if (_notice != null) Text(_notice!),
            const SizedBox(height: TelalakiSpacing.md),
            Text(l10n.goodsTitle, style: text.titleSmall),
            for (final i in j.items)
              Text(
                [
                  '${i.quantity} × ${i.description}',
                  '${(i.weightG / 1000).toStringAsFixed(1)} kg',
                  if (i.dimensionsCm != null)
                    '${i.dimensionsCm!.join(' × ')} cm',
                  ...i.handling.map((h) => handlingLabel(l10n, h)),
                ].join(' · '),
              ),
            if (j.cargoNote != null) Text(j.cargoNote!),
            Text(
              [
                if (j.helpers > 0) l10n.helpersCount(j.helpers),
                if (j.orderReference != null) l10n.orderRef(j.orderReference!),
                j.paymentMethod == 'CASH'
                    ? l10n.collectCashOnDelivery(formatEtb(j.quotedSantim))
                    : l10n.payDigital,
              ].join(' · '),
            ),
            const SizedBox(height: TelalakiSpacing.lg),
            for (final s in queued)
              if (s.failed)
                _FailedStep(
                  step: s,
                  supportPhone: ref
                      .watch(authControllerProvider)
                      .config
                      ?.supportPhone,
                  onCall: _call,
                  onDismiss: () async {
                    await ref.read(outboxProvider).dismiss(s);
                    await _reload();
                  },
                )
              else
                ListTile(
                  key: Key('queued-${s.type}'),
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.cloud_upload_outlined),
                  title: Text(jobStepLabel(l10n, s.type)),
                  subtitle: Text(l10n.savedWaitingForNetwork),
                ),
            if (_error != null) ErrorMessage(_error!),
            ..._actions(l10n),
            if (j.cashSantim != null)
              CashCard(
                key: const Key('cash'),
                expectedSantim: j.cashSantim!,
                onConfirm: (santim, note) async {
                  final job = await _api.confirmCash(
                    j.id,
                    santim,
                    note,
                    newUuid(),
                  );
                  if (!mounted) return;
                  if (job == null) {
                    setState(() => _notice = l10n.cashToSupport);
                    await _reload();
                  } else {
                    setState(() => _job = job);
                  }
                },
              ),
            if (j.canRate && j.myStars == null)
              RateCustomer(
                onSend: (stars, tags) async {
                  await _api.rate(j.id, stars, tags);
                  await _reload();
                },
              ),
            if (j.myStars != null) Text(l10n.youRatedCustomer(j.myStars!)),
            if (finished) ...[
              const SizedBox(height: TelalakiSpacing.lg),
              PrimaryButton(
                key: const Key('back-to-work'),
                label: l10n.backToWork,
                onPressed: () => Navigator.of(context).pop(),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// Photos (1-5, camera only) with the inputs an event needs: a reason, the
/// delivery code and receiver, or a cargo-mismatch flag.
class ProofSheet extends ConsumerStatefulWidget {
  const ProofSheet({
    super.key,
    required this.title,
    required this.purpose,
    required this.confirmLabel,
    required this.onSubmit,
    this.reasons,
    this.askCode = false,
    this.askMismatch = false,
    this.receiverName,
    this.warning,
  });

  final String title, confirmLabel;

  /// Upload purpose for the photos; null when the event takes none.
  final String? purpose;
  final Map<String, String>? reasons;
  final bool askCode, askMismatch;
  final String? receiverName, warning;

  /// The inputs and the photos taken (sent with the step, offline too).
  final Future<String?> Function(Json payload, List<Uint8List> photos) onSubmit;

  @override
  ConsumerState<ProofSheet> createState() => _ProofSheetState();
}

class _ProofSheetState extends ConsumerState<ProofSheet> {
  final _photos = <Uint8List>[];
  final _code = TextEditingController();
  late final _receiver = TextEditingController(text: widget.receiverName);
  final _note = TextEditingController();
  String? _reason;
  bool _mismatch = false;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _code.dispose();
    _receiver.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _photo() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final bytes = await ref.read(photoSourceProvider).take(selfie: false);
      if (bytes == null) return;
      setState(() => _photos.add(bytes));
    } on Object catch (e) {
      if (mounted) setState(() => _error = workErrorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  bool get _ready =>
      !_busy &&
      (widget.purpose == null || _photos.isNotEmpty) &&
      (widget.reasons == null || _reason != null) &&
      (!widget.askCode ||
          (RegExp(r'^\d{4}$').hasMatch(_code.text.trim()) &&
              _receiver.text.trim().length >= 2));

  Future<void> _submit() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    final note = _note.text.trim();
    final error = await widget.onSubmit({
      if (widget.reasons != null) 'reason_code': _reason,
      if (widget.askCode) 'delivery_code': _code.text.trim(),
      if (widget.askCode) 'receiver_name': _receiver.text.trim(),
      if (widget.askMismatch) 'cargo_mismatch': _mismatch,
      if (note.isNotEmpty) 'note': note,
    }, _photos);
    if (!mounted) return;
    if (error == null) {
      Navigator.of(context).pop();
    } else {
      setState(() {
        _busy = false;
        _error = error;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return SafeArea(
      child: ListView(
        shrinkWrap: true,
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        children: [
          Text(widget.title, style: Theme.of(context).textTheme.titleLarge),
          if (widget.warning != null) Text(widget.warning!),
          if (widget.reasons != null)
            RadioGroup<String>(
              groupValue: _reason,
              onChanged: (v) => setState(() => _reason = v),
              child: Column(
                children: [
                  for (final r in widget.reasons!.entries)
                    RadioListTile<String>(
                      key: Key('reason-${r.key}'),
                      value: r.key,
                      title: Text(r.value),
                    ),
                ],
              ),
            ),
          if (widget.askCode) ...[
            TextField(
              key: const Key('delivery-code'),
              controller: _code,
              keyboardType: TextInputType.number,
              maxLength: 4,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                labelText: l10n.deliveryCode,
                helperText: l10n.deliveryCodeHelp,
              ),
            ),
            TextField(
              key: const Key('receiver-name'),
              controller: _receiver,
              maxLength: 100,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(labelText: l10n.receivedBy),
            ),
          ],
          if (widget.askMismatch)
            SwitchListTile(
              key: const Key('mismatch'),
              contentPadding: EdgeInsets.zero,
              value: _mismatch,
              onChanged: (v) => setState(() => _mismatch = v),
              title: Text(l10n.goodsDiffer),
            ),
          if (widget.purpose != null) ...[
            Text(l10n.photosTaken(_photos.length)),
            OutlinedButton.icon(
              key: const Key('take-photo'),
              onPressed: _busy || _photos.length >= 5 ? null : _photo,
              icon: const Icon(Icons.photo_camera),
              label: Text(l10n.takePhoto),
            ),
          ],
          TextField(
            key: const Key('note'),
            controller: _note,
            maxLength: 500,
            decoration: InputDecoration(labelText: l10n.noteOptional),
          ),
          if (_error != null) ErrorMessage(_error!),
          PrimaryButton(
            key: const Key('submit-proof'),
            label: widget.confirmLabel,
            busy: _busy,
            onPressed: _ready ? _submit : null,
          ),
        ],
      ),
    );
  }
}

/// DS-21: the cash received from the customer.
class CashCard extends StatefulWidget {
  const CashCard({
    super.key,
    required this.expectedSantim,
    required this.onConfirm,
  });

  final int expectedSantim;
  final Future<void> Function(int santim, String? note) onConfirm;

  @override
  State<CashCard> createState() => _CashCardState();
}

class _CashCardState extends State<CashCard> {
  late final _amount = TextEditingController(
    text: (widget.expectedSantim / 100).toStringAsFixed(2),
  );
  final _note = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _amount.dispose();
    _note.dispose();
    super.dispose();
  }

  int? get _santim {
    final v = double.tryParse(_amount.text.trim().replaceAll(',', ''));
    return v == null || v <= 0 ? null : (v * 100).round();
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final santim = _santim;
    final differs = santim != null && santim != widget.expectedSantim;
    final ready =
        !_busy && santim != null && (!differs || _note.text.trim().length >= 3);
    return Card(
      color: TelalakiColors.primaryContainer,
      child: Padding(
        padding: const EdgeInsets.all(TelalakiSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l10n.collectCash(formatEtb(widget.expectedSantim)),
              style: Theme.of(context).textTheme.titleMedium,
            ),
            TextField(
              key: const Key('cash-amount'),
              controller: _amount,
              keyboardType: const TextInputType.numberWithOptions(
                decimal: true,
              ),
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(labelText: l10n.cashReceived),
            ),
            if (differs)
              TextField(
                key: const Key('cash-note'),
                controller: _note,
                maxLength: 300,
                onChanged: (_) => setState(() {}),
                decoration: InputDecoration(labelText: l10n.cashDiffers),
              ),
            if (_error != null) ErrorMessage(_error!),
            PrimaryButton(
              key: const Key('confirm-cash'),
              label: l10n.confirmCash,
              busy: _busy,
              onPressed: ready
                  ? () async {
                      setState(() {
                        _busy = true;
                        _error = null;
                      });
                      try {
                        await widget.onConfirm(
                          santim,
                          differs ? _note.text.trim() : null,
                        );
                      } on Object catch (e) {
                        if (mounted) {
                          setState(() => _error = workErrorText(context, e));
                        }
                      } finally {
                        if (mounted) setState(() => _busy = false);
                      }
                    }
                  : null,
            ),
          ],
        ),
      ),
    );
  }
}

/// DS-22 / FR-DRV-20: the driver rates the customer.
class RateCustomer extends StatefulWidget {
  const RateCustomer({super.key, required this.onSend});

  final Future<void> Function(int stars, List<String> tags) onSend;

  @override
  State<RateCustomer> createState() => _RateCustomerState();
}

class _RateCustomerState extends State<RateCustomer> {
  int _stars = 0;
  final _tags = <String>{};
  bool _busy = false;
  String? _error;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final tags = {
      'READY_ON_TIME': l10n.tagReadyOnTime,
      'GOODS_AS_DESCRIBED': l10n.tagGoodsAsDescribed,
      'POLITE': l10n.tagPolite,
      'KEPT_WAITING': l10n.tagKeptWaiting,
      'GOODS_NOT_AS_DESCRIBED': l10n.tagGoodsNotAsDescribed,
      'RUDE': l10n.tagRude,
    };
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const SizedBox(height: TelalakiSpacing.md),
        Text(l10n.rateCustomer, style: Theme.of(context).textTheme.titleSmall),
        Row(
          children: [
            for (var s = 1; s <= 5; s++)
              IconButton(
                key: Key('star-$s'),
                onPressed: () => setState(() => _stars = s),
                icon: Icon(s <= _stars ? Icons.star : Icons.star_border),
              ),
          ],
        ),
        Wrap(
          spacing: TelalakiSpacing.sm,
          children: [
            for (final t in tags.entries)
              FilterChip(
                label: Text(t.value),
                selected: _tags.contains(t.key),
                onSelected: (on) =>
                    setState(() => on ? _tags.add(t.key) : _tags.remove(t.key)),
              ),
          ],
        ),
        if (_error != null) ErrorMessage(_error!),
        PrimaryButton(
          key: const Key('send-rating'),
          label: l10n.sendRating,
          busy: _busy,
          onPressed: _stars == 0 || _busy
              ? null
              : () async {
                  setState(() => _busy = true);
                  try {
                    await widget.onSend(_stars, _tags.toList());
                  } on Object catch (e) {
                    if (mounted) {
                      setState(() => _error = workErrorText(context, e));
                    }
                  } finally {
                    if (mounted) setState(() => _busy = false);
                  }
                },
        ),
      ],
    );
  }
}

String jobStepLabel(AppLocalizations l10n, String type) => switch (type) {
  'ARRIVED_AT_PICKUP' => l10n.arrivedPickup,
  'START_LOADING' => l10n.startLoading,
  'PICKED_UP' => l10n.pickedUp,
  'ARRIVED_AT_DROPOFF' => l10n.arrivedDropoff,
  'DELIVERED' => l10n.deliver,
  'CANNOT_DELIVER' => l10n.cannotDeliver,
  _ => type,
};

/// DOC-12 §8: a saved step the server refused, with a support action.
class _FailedStep extends StatelessWidget {
  const _FailedStep({
    required this.step,
    required this.supportPhone,
    required this.onCall,
    required this.onDismiss,
  });

  final PendingStep step;
  final String? supportPhone;
  final void Function(String phone) onCall;
  final VoidCallback onDismiss;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Card(
      key: Key('failed-${step.type}'),
      color: TelalakiColors.error.withValues(alpha: 0.08),
      child: Padding(
        padding: const EdgeInsets.all(TelalakiSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l10n.stepRefused(jobStepLabel(l10n, step.type)),
              style: Theme.of(context).textTheme.titleSmall,
            ),
            Text(l10n.stepRefusedHelp),
            Wrap(
              spacing: TelalakiSpacing.sm,
              children: [
                if (supportPhone != null)
                  OutlinedButton.icon(
                    key: const Key('call-support'),
                    onPressed: () => onCall(supportPhone!),
                    icon: const Icon(Icons.support_agent),
                    label: Text(l10n.callSupport),
                  ),
                TextButton(
                  key: const Key('dismiss-failed'),
                  onPressed: onDismiss,
                  child: Text(l10n.stepResolved),
                ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}
