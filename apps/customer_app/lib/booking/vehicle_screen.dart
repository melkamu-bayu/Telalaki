import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'booking_api.dart';
import 'common.dart';
import 'details_screen.dart';
import 'draft.dart';
import 'models.dart';

/// CS-09: one quote per vehicle category; unsuitable ones are shown with the
/// reason. Helpers and floors re-quote after a short pause.
class VehicleScreen extends ConsumerStatefulWidget {
  const VehicleScreen({super.key, required this.draft});

  final BookingDraft draft;

  @override
  ConsumerState<VehicleScreen> createState() => _VehicleScreenState();
}

class _VehicleScreenState extends ConsumerState<VehicleScreen> {
  Quotes? _quotes;
  String? _selected;
  bool _loading = true;
  String? _error;
  Timer? _debounce;

  BookingDraft get d => widget.draft;

  @override
  void initState() {
    super.initState();
    if (d.service.offersHelpers &&
        d.items.any((i) => i.twoPersonLift || i.category.suggestsHelpers) &&
        d.helpers == 0) {
      d.helpers = 1;
    }
    _quote();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    super.dispose();
  }

  Future<void> _quote() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final q = await ref
          .read(bookingApiProvider)
          .quote(
            pickup: d.pickup!,
            dropoff: d.dropoff!,
            serviceType: d.service.code,
            items: d.items,
            helpers: d.helpers,
            floorsPickup: d.floorsPickup,
            floorsDropoff: d.floorsDropoff,
          );
      if (!mounted) return;
      setState(() {
        _quotes = q;
        final keep = q.options.where(
          (o) => o.suitable && o.categoryCode == _selected,
        );
        _selected = keep.isNotEmpty
            ? _selected
            : (q.options
                          .where((o) => o.suitable && o.recommended)
                          .firstOrNull ??
                      q.options.where((o) => o.suitable).firstOrNull)
                  ?.categoryCode;
      });
    } on Object catch (e) {
      if (mounted) setState(() => _error = bookingErrorText(context, e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  void _changed(void Function() change) {
    setState(change);
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 500), _quote);
  }

  String _reason(AppLocalizations l10n, String code) => switch (code) {
    'CATEGORY_NOT_ALLOWED' => l10n.reasonCategory,
    'WEIGHT_EXCEEDED' => l10n.reasonWeight,
    'ITEM_TOO_HEAVY' => l10n.reasonItemHeavy,
    'ITEM_TOO_LARGE' => l10n.reasonItemLarge,
    'VOLUME_EXCEEDED' => l10n.reasonVolume,
    'TOO_MANY_PIECES' => l10n.reasonPieces,
    'HANDLING_NOT_SUPPORTED' => l10n.reasonHandling,
    'HELPERS_EXCEED_MAX' => l10n.reasonHelpers,
    'NOT_PRICED' => l10n.reasonUnavailable,
    _ => code,
  };

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final lang = appLanguage(context);
    final q = _quotes;
    final chosen = q?.options
        .where((o) => o.categoryCode == _selected)
        .firstOrNull;
    final noneSuitable = q != null && !q.options.any((o) => o.suitable);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.vehicleTitle)),
      body: ListView(
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        children: [
          if (q != null && q.placeholderPrices)
            Container(
              padding: const EdgeInsets.all(TelalakiSpacing.md),
              color: TelalakiColors.surfaceVariant,
              child: Text(
                l10n.placeholderPrices,
                style: const TextStyle(color: TelalakiColors.warning),
              ),
            ),
          if (q != null)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: TelalakiSpacing.sm),
              child: Text(
                q.estimatedDistance
                    ? l10n.distanceEstimated(
                        (q.distanceM / 1000).toStringAsFixed(1),
                      )
                    : l10n.distance((q.distanceM / 1000).toStringAsFixed(1)),
              ),
            ),
          if (_error != null) ErrorRetry(message: _error!, onRetry: _quote),
          if (noneSuitable)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: TelalakiSpacing.md),
              child: Text(l10n.vehicleNoneSuitable),
            ),
          if (q != null)
            RadioGroup<String>(
              groupValue: _selected,
              onChanged: (v) => setState(() => _selected = v),
              child: Column(
                children: [
                  for (final o in q.options)
                    Card(
                      child: RadioListTile<String>(
                        key: Key('vehicle-${o.categoryCode}'),
                        value: o.categoryCode,
                        enabled: o.suitable && !_loading,
                        title: Row(
                          children: [
                            Expanded(child: Text(o.name(lang))),
                            if (o.recommended && o.suitable)
                              Chip(
                                label: Text(l10n.recommended),
                                visualDensity: VisualDensity.compact,
                              ),
                          ],
                        ),
                        subtitle: Text(
                          o.suitable
                              ? [
                                  if (o.totalSantim != null)
                                    formatEtb(o.totalSantim!),
                                  if (o.pickupEtaS != null)
                                    l10n.etaMinutes(
                                      (o.pickupEtaS! / 60).ceil(),
                                    ),
                                ].join(' · ')
                              : o.unsuitableReasons
                                    .map((r) => _reason(l10n, r))
                                    .join(' · '),
                        ),
                      ),
                    ),
                ],
              ),
            ),
          if (chosen != null && chosen.breakdown.isNotEmpty)
            ExpansionTile(
              title: Text(l10n.priceDetails),
              children: [
                for (final (label, amount) in chosen.breakdown)
                  ListTile(
                    dense: true,
                    title: Text(label),
                    trailing: Text(formatEtb(amount)),
                  ),
              ],
            ),
          const Divider(height: TelalakiSpacing.xl),
          if (d.service.offersHelpers)
            CountStepper(
              label: l10n.helpers,
              value: d.helpers,
              min: 0,
              // The largest category's limit; categories that take fewer are
              // shown as unsuitable (HELPERS_EXCEED_MAX).
              max: 6,
              onChanged: (v) => _changed(() => d.helpers = v),
            ),
          CountStepper(
            label: l10n.floorsPickup,
            value: d.floorsPickup,
            min: 0,
            max: 50,
            onChanged: (v) => _changed(() => d.floorsPickup = v),
          ),
          CountStepper(
            label: l10n.floorsDropoff,
            value: d.floorsDropoff,
            min: 0,
            max: 50,
            onChanged: (v) => _changed(() => d.floorsDropoff = v),
          ),
          const SizedBox(height: TelalakiSpacing.lg),
          PrimaryButton(
            key: const Key('vehicle-continue'),
            label: l10n.continueButton,
            busy: _loading,
            onPressed: chosen != null && chosen.quoteId != null
                ? () {
                    d
                      ..option = chosen
                      ..placeholderPrices = q!.placeholderPrices;
                    Navigator.of(context).push(
                      MaterialPageRoute<void>(
                        builder: (_) => DetailsScreen(draft: d),
                      ),
                    );
                  }
                : null,
          ),
        ],
      ),
    );
  }
}
