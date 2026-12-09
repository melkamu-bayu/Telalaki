import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'booking_api.dart';
import 'common.dart';
import 'draft.dart';
import 'models.dart';
import 'trip_screen.dart';

/// CS-10 and CS-11: receiver, payment, order reference, then review and book.
class DetailsScreen extends ConsumerStatefulWidget {
  const DetailsScreen({super.key, required this.draft});

  final BookingDraft draft;

  @override
  ConsumerState<DetailsScreen> createState() => _DetailsScreenState();
}

class _DetailsScreenState extends ConsumerState<DetailsScreen> {
  bool _me = true;
  final _name = TextEditingController();
  final _phone = TextEditingController();
  final _reference = TextEditingController();
  bool _busy = false;
  String? _error;

  BookingDraft get d => widget.draft;

  @override
  void dispose() {
    for (final c in [_name, _phone, _reference]) {
      c.dispose();
    }
    super.dispose();
  }

  (String, String)? _receiver() {
    final user = ref.read(authControllerProvider).account?.user;
    if (_me) {
      final name = user?.fullName;
      return user == null || name == null ? null : (name, user.phone);
    }
    final name = cleanPersonName(_name.text);
    final phone = normalizeEtMobile(_phone.text);
    return name == null || phone == null ? null : (name, phone);
  }

  Future<void> _book() async {
    final receiver = _receiver();
    final option = d.option;
    if (receiver == null || option?.quoteId == null) return;
    d.idempotencyKey ??= newIdempotencyKey();
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final trip = await ref
          .read(bookingApiProvider)
          .book(
            quoteId: option!.quoteId!,
            receiverName: receiver.$1,
            receiverPhone: receiver.$2,
            orderReference: _reference.text.trim(),
            description: d.description,
            photoIds: d.photoIds,
            idempotencyKey: d.idempotencyKey!,
          );
      if (!mounted) return;
      final nav = Navigator.of(context);
      nav.popUntil((r) => r.isFirst);
      await nav.push(
        MaterialPageRoute<void>(builder: (_) => TripScreen(tripId: trip.id)),
      );
    } on ApiException catch (e) {
      // A quote that expired needs a new one: a new booking attempt, new key.
      if (e.code == 'QUOTE_EXPIRED') d.idempotencyKey = null;
      if (mounted) setState(() => _error = bookingErrorText(context, e));
    } on Object catch (e) {
      if (mounted) setState(() => _error = bookingErrorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final lang = appLanguage(context);
    final option = d.option!;
    final receiver = _receiver();
    final text = Theme.of(context).textTheme;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.reviewTitle)),
      body: ListView(
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        children: [
          Text(l10n.receiverTitle, style: text.titleMedium),
          SwitchListTile(
            key: const Key('receiver-me'),
            contentPadding: EdgeInsets.zero,
            value: _me,
            title: Text(l10n.receiverMe),
            onChanged: (v) => setState(() => _me = v),
          ),
          if (!_me) ...[
            TextField(
              key: const Key('receiver-name'),
              controller: _name,
              maxLength: 100,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(labelText: l10n.receiverName),
            ),
            TextField(
              key: const Key('receiver-phone'),
              controller: _phone,
              keyboardType: TextInputType.phone,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                labelText: l10n.receiverPhone,
                hintText: '09XX XXX XXX',
                errorText:
                    _phone.text.isNotEmpty &&
                        normalizeEtMobile(_phone.text) == null
                    ? l10n.phoneInvalid
                    : null,
              ),
            ),
            Text(l10n.receiverSms, style: text.bodySmall),
          ],
          const Divider(height: TelalakiSpacing.xl),
          Text(l10n.paymentTitle, style: text.titleMedium),
          RadioGroup<String>(
            groupValue: 'CASH',
            onChanged: (_) {},
            child: Column(
              children: [
                RadioListTile<String>(
                  contentPadding: EdgeInsets.zero,
                  value: 'CASH',
                  title: Text(l10n.payCash),
                  subtitle: Text(l10n.payAfterDelivery),
                ),
                RadioListTile<String>(
                  contentPadding: EdgeInsets.zero,
                  value: 'DIGITAL',
                  enabled: false,
                  title: Text(l10n.payDigital),
                  subtitle: Text(l10n.payDigitalUnavailable),
                ),
              ],
            ),
          ),
          TextField(
            key: const Key('order-reference'),
            controller: _reference,
            maxLength: 64,
            decoration: InputDecoration(
              labelText: l10n.orderReference,
              helperText: l10n.orderReferenceHelp,
            ),
          ),
          const Divider(height: TelalakiSpacing.xl),
          Text(l10n.summaryTitle, style: text.titleMedium),
          const SizedBox(height: TelalakiSpacing.sm),
          _Line(icon: Icons.trip_origin, text: _place(d.pickup!)),
          _Line(icon: Icons.place, text: _place(d.dropoff!)),
          _Line(
            icon: Icons.inventory_2_outlined,
            text: l10n.goodsTotals(
              d.pieces,
              (d.weightG / 1000).toStringAsFixed(1),
            ),
          ),
          _Line(
            icon: Icons.local_shipping_outlined,
            text: [
              option.name(lang),
              if (d.helpers > 0) l10n.helpersN(d.helpers),
            ].join(' · '),
          ),
          const SizedBox(height: TelalakiSpacing.md),
          Row(
            children: [
              Expanded(child: Text(l10n.total, style: text.titleMedium)),
              Text(formatEtb(option.totalSantim ?? 0), style: text.titleLarge),
            ],
          ),
          if (d.placeholderPrices)
            Text(
              l10n.placeholderPrices,
              style: const TextStyle(color: TelalakiColors.warning),
            ),
          Text(l10n.cancelPolicy, style: text.bodySmall),
          ErrorMessage(_error),
          const SizedBox(height: TelalakiSpacing.lg),
          PrimaryButton(
            key: const Key('book-now'),
            label: l10n.bookNow,
            busy: _busy,
            onPressed: receiver != null ? _book : null,
          ),
        ],
      ),
    );
  }

  String _place(Place p) => p.landmarkNote == null || p.landmarkNote!.isEmpty
      ? p.addressText
      : '${p.addressText} (${p.landmarkNote})';
}

class _Line extends StatelessWidget {
  const _Line({required this.icon, required this.text});

  final IconData icon;
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: TelalakiSpacing.xs),
    child: Row(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Icon(icon, size: 20, color: TelalakiColors.textSecondary),
        const SizedBox(width: TelalakiSpacing.sm),
        Expanded(child: Text(text)),
      ],
    ),
  );
}
