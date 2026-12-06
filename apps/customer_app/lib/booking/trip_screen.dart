import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'booking_api.dart';
import 'common.dart';
import 'models.dart';

/// How often an open trip is refreshed. DOC-11 §9: REST polling every 10 s
/// when the WebSocket is not used (the live map and WebSocket need the Maps key).
const tripPollInterval = Duration(seconds: 10);

/// CS-12, CS-13, CS-14, CS-15 and CS-17 without a map: status, driver and
/// vehicle, delivery code, cancellation and rating.
class TripScreen extends ConsumerStatefulWidget {
  const TripScreen({super.key, required this.tripId});

  final String tripId;

  @override
  ConsumerState<TripScreen> createState() => _TripScreenState();
}

class _TripScreenState extends ConsumerState<TripScreen> {
  Trip? _trip;
  String? _error;
  DateTime? _updatedAt;
  Timer? _timer;

  @override
  void initState() {
    super.initState();
    _load();
    _timer = Timer.periodic(tripPollInterval, (_) {
      if (_trip == null || !_trip!.isFinished) _load();
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    super.dispose();
  }

  Future<void> _load() async {
    try {
      final t = await ref.read(bookingApiProvider).trip(widget.tripId);
      if (mounted) {
        setState(() {
          _trip = t;
          _error = null;
          _updatedAt = DateTime.now();
        });
      }
    } on Object catch (e) {
      if (mounted) setState(() => _error = bookingErrorText(context, e));
    }
  }

  Future<void> _cancel() async {
    final api = ref.read(bookingApiProvider);
    final l10n = AppLocalizations.of(context);
    CancellationPreview preview;
    try {
      preview = await api.cancellationPreview(widget.tripId);
    } on Object catch (e) {
      if (mounted) setState(() => _error = bookingErrorText(context, e));
      return;
    }
    if (!mounted) return;
    if (!preview.allowed) {
      setState(() => _error = l10n.cancelNotAllowed);
      return;
    }
    final reason = await showModalBottomSheet<String>(
      context: context,
      builder: (_) => _CancelSheet(feeSantim: preview.feeSantim),
    );
    if (reason == null || !mounted) return;
    final key = newIdempotencyKey();
    try {
      final t = await api.cancel(
        widget.tripId,
        reason: reason,
        acceptedFeeSantim: preview.feeSantim,
        idempotencyKey: key,
      );
      if (mounted) setState(() => _trip = t);
    } on Object catch (e) {
      if (mounted) setState(() => _error = bookingErrorText(context, e));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final lang = appLanguage(context);
    final t = _trip;
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: Text(t?.reference ?? l10n.tripTitle)),
      body: t == null
          ? (_error == null
                ? const Center(child: CircularProgressIndicator())
                : Center(
                    child: ErrorRetry(message: _error!, onRetry: _load),
                  ))
          : RefreshIndicator(
              onRefresh: _load,
              child: ListView(
                padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
                children: [
                  Text(
                    statusLabel(l10n, t.status),
                    key: const Key('trip-status'),
                    style: text.headlineSmall,
                  ),
                  if (t.status == 'SEARCHING') ...[
                    const SizedBox(height: TelalakiSpacing.md),
                    const LinearProgressIndicator(),
                    const SizedBox(height: TelalakiSpacing.sm),
                    Text(l10n.searchingBody),
                  ],
                  if (t.status == 'NO_DRIVER_FOUND') Text(l10n.noDriverBody),
                  if (_updatedAt != null && !t.isFinished)
                    Text(
                      l10n.updatedAt(
                        TimeOfDay.fromDateTime(_updatedAt!).format(context),
                      ),
                      style: text.bodySmall,
                    ),
                  if (_error != null) ErrorMessage(_error),
                  if (t.driver != null && t.vehicle != null) ...[
                    const SizedBox(height: TelalakiSpacing.lg),
                    Card(
                      child: Padding(
                        padding: const EdgeInsets.all(TelalakiSpacing.lg),
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(
                              t.driver!.rating == null
                                  ? t.driver!.firstName
                                  : '${t.driver!.firstName} · ★ ${t.driver!.rating!.toStringAsFixed(1)}',
                              style: text.titleMedium,
                            ),
                            Text(
                              '${t.vehicle!.colour} ${t.vehicle!.make} ${t.vehicle!.model}',
                            ),
                            const SizedBox(height: TelalakiSpacing.sm),
                            Text(
                              t.vehicle!.plate,
                              key: const Key('plate'),
                              style: text.headlineMedium,
                            ),
                            if (t.allowedActions.contains('CALL_DRIVER'))
                              SelectableText(
                                l10n.driverPhone(
                                  displayEtPhone(t.driver!.phone),
                                ),
                              ),
                          ],
                        ),
                      ),
                    ),
                  ],
                  if (t.deliveryCode != null) ...[
                    const SizedBox(height: TelalakiSpacing.lg),
                    Card(
                      color: TelalakiColors.primaryContainer,
                      child: ListTile(
                        title: Text(l10n.deliveryCode),
                        subtitle: Text(l10n.deliveryCodeNote),
                        trailing: Row(
                          mainAxisSize: MainAxisSize.min,
                          children: [
                            Text(
                              t.deliveryCode!,
                              key: const Key('delivery-code'),
                              style: text.headlineMedium,
                            ),
                            IconButton(
                              tooltip: l10n.copy,
                              icon: const Icon(Icons.copy),
                              onPressed: () => Clipboard.setData(
                                ClipboardData(text: t.deliveryCode!),
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ],
                  const SizedBox(height: TelalakiSpacing.lg),
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.trip_origin),
                    title: Text(t.pickup.addressText),
                  ),
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.place),
                    title: Text(t.dropoff.addressText),
                  ),
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.local_shipping_outlined),
                    title: Text(localName(lang, t.vehicleEn, t.vehicleAm)),
                    subtitle: t.orderReference == null
                        ? null
                        : Text(l10n.orderReferenceValue(t.orderReference!)),
                  ),
                  ListTile(
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.payments_outlined),
                    title: Text(
                      formatEtb(t.finalTotalSantim ?? t.quotedTotalSantim),
                    ),
                    subtitle: Text(
                      t.finalTotalSantim == null
                          ? l10n.estimatedTotal
                          : l10n.finalTotal,
                    ),
                  ),
                  if (t.canRate) _Rate(tripId: t.id, onDone: _load),
                  if (t.myRating != null) Text(l10n.youRated(t.myRating!)),
                  if (t.canCancel) ...[
                    const SizedBox(height: TelalakiSpacing.lg),
                    OutlinedButton(
                      key: const Key('cancel-trip'),
                      style: OutlinedButton.styleFrom(
                        foregroundColor: TelalakiColors.error,
                      ),
                      onPressed: _cancel,
                      child: Text(l10n.cancelTrip),
                    ),
                  ],
                ],
              ),
            ),
    );
  }
}

class _CancelSheet extends StatefulWidget {
  const _CancelSheet({required this.feeSantim});

  final int feeSantim;

  @override
  State<_CancelSheet> createState() => _CancelSheetState();
}

class _CancelSheetState extends State<_CancelSheet> {
  String? _reason;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final reasons = {
      'CHANGED_MIND': l10n.reasonChangedMind,
      'DRIVER_TOO_FAR': l10n.reasonDriverFar,
      'FOUND_ANOTHER': l10n.reasonFoundAnother,
      'WRONG_DETAILS': l10n.reasonWrongDetails,
      'OTHER': l10n.reasonOther,
    };
    return SafeArea(
      child: ListView(
        shrinkWrap: true,
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        children: [
          Text(l10n.cancelTitle, style: Theme.of(context).textTheme.titleLarge),
          Text(
            widget.feeSantim == 0
                ? l10n.cancelFree
                : l10n.cancelFee(formatEtb(widget.feeSantim)),
          ),
          RadioGroup<String>(
            groupValue: _reason,
            onChanged: (v) => setState(() => _reason = v),
            child: Column(
              children: [
                for (final e in reasons.entries)
                  RadioListTile<String>(value: e.key, title: Text(e.value)),
              ],
            ),
          ),
          PrimaryButton(
            key: const Key('confirm-cancel'),
            label: l10n.cancelConfirm,
            onPressed: _reason == null
                ? null
                : () => Navigator.of(context).pop(_reason),
          ),
        ],
      ),
    );
  }
}

/// CS-17: stars, optional tags and comment, once per trip.
class _Rate extends ConsumerStatefulWidget {
  const _Rate({required this.tripId, required this.onDone});

  final String tripId;
  final Future<void> Function() onDone;

  @override
  ConsumerState<_Rate> createState() => _RateState();
}

class _RateState extends ConsumerState<_Rate> {
  int _stars = 0;
  final _tags = <String>{};
  final _comment = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _comment.dispose();
    super.dispose();
  }

  Future<void> _send() async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref
          .read(bookingApiProvider)
          .rate(widget.tripId, _stars, _tags.toList(), _comment.text);
      await widget.onDone();
    } on Object catch (e) {
      if (mounted) setState(() => _error = bookingErrorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final tags = {
      'ON_TIME': l10n.tagOnTime,
      'CAREFUL_WITH_GOODS': l10n.tagCareful,
      'POLITE': l10n.tagPolite,
      'LATE': l10n.tagLate,
      'RUDE': l10n.tagRude,
      'DAMAGED_GOODS': l10n.tagDamaged,
      'OVERCHARGED': l10n.tagOvercharged,
    };
    return Card(
      child: Padding(
        padding: const EdgeInsets.all(TelalakiSpacing.lg),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(
              l10n.rateTitle,
              style: Theme.of(context).textTheme.titleMedium,
            ),
            Row(
              children: [
                for (var s = 1; s <= 5; s++)
                  IconButton(
                    key: Key('star-$s'),
                    tooltip: l10n.stars(s),
                    icon: Icon(
                      s <= _stars ? Icons.star : Icons.star_border,
                      color: TelalakiColors.accent,
                    ),
                    onPressed: () => setState(() => _stars = s),
                  ),
              ],
            ),
            Wrap(
              spacing: TelalakiSpacing.sm,
              children: [
                for (final e in tags.entries)
                  FilterChip(
                    label: Text(e.value),
                    selected: _tags.contains(e.key),
                    onSelected: (v) => setState(
                      () => v ? _tags.add(e.key) : _tags.remove(e.key),
                    ),
                  ),
              ],
            ),
            TextField(
              controller: _comment,
              maxLength: 500,
              decoration: InputDecoration(labelText: l10n.commentOptional),
            ),
            ErrorMessage(_error),
            PrimaryButton(
              key: const Key('send-rating'),
              label: l10n.sendRating,
              busy: _busy,
              onPressed: _stars == 0 ? null : _send,
            ),
          ],
        ),
      ),
    );
  }
}
