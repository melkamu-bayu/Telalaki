import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'booking_api.dart';
import 'common.dart';
import 'draft.dart';
import 'items_screen.dart';
import 'models.dart';

/// CS-07 without a map: the point comes from the phone's location or a saved
/// place, and the customer describes the address and a landmark. Address
/// search and the map pin need the Google Maps key, which is not configured.
class PlaceScreen extends ConsumerStatefulWidget {
  const PlaceScreen({super.key, required this.draft, required this.pickup});

  final BookingDraft draft;
  final bool pickup;

  @override
  ConsumerState<PlaceScreen> createState() => _PlaceScreenState();
}

class _PlaceScreenState extends ConsumerState<PlaceScreen> {
  final _address = TextEditingController();
  final _landmark = TextEditingController();
  (double, double)? _point;
  String? _source;
  bool _busy = false;
  String? _error;
  late final Future<List<SavedPlace>> _saved = ref
      .read(bookingApiProvider)
      .savedPlaces();

  @override
  void initState() {
    super.initState();
    final existing = widget.pickup ? widget.draft.pickup : widget.draft.dropoff;
    if (existing != null) {
      _point = (existing.lat, existing.lng);
      _address.text = existing.addressText;
      _landmark.text = existing.landmarkNote ?? '';
    }
  }

  @override
  void dispose() {
    _address.dispose();
    _landmark.dispose();
    super.dispose();
  }

  Future<void> _useLocation() async {
    final l10n = AppLocalizations.of(context);
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final p = await ref.read(locationSourceProvider).current();
      setState(() {
        _point = p;
        _source = l10n.placeFromLocation;
      });
    } on LocationException catch (e) {
      setState(
        () => _error = switch (e.failure) {
          LocationFailure.serviceOff => l10n.locationOff,
          LocationFailure.denied ||
          LocationFailure.deniedForever => l10n.locationDenied,
          LocationFailure.unavailable => l10n.locationUnavailable,
        },
      );
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  void _useSaved(SavedPlace s) => setState(() {
    _point = (s.place.lat, s.place.lng);
    _address.text = s.place.addressText;
    _landmark.text = s.place.landmarkNote ?? '';
    _source = s.label;
    _error = null;
  });

  Future<void> _continue() async {
    final l10n = AppLocalizations.of(context);
    final point = _point;
    final address = _address.text.trim();
    if (point == null || address.isEmpty) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final city = await ref
          .read(bookingApiProvider)
          .serviceAreaCity(point.$1, point.$2);
      if (city == null) {
        setState(() => _error = l10n.placeOutside);
        return;
      }
      final place = Place(
        lat: point.$1,
        lng: point.$2,
        addressText: address,
        landmarkNote: _landmark.text.trim(),
      );
      if (widget.pickup) {
        widget.draft.pickup = place;
      } else {
        widget.draft.dropoff = place;
      }
      if (!mounted) return;
      await Navigator.of(context).push(
        MaterialPageRoute<void>(
          builder: (_) => widget.pickup
              ? PlaceScreen(draft: widget.draft, pickup: false)
              : ItemsScreen(draft: widget.draft),
        ),
      );
    } on Object catch (e) {
      if (mounted) setState(() => _error = bookingErrorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final ready = _point != null && _address.text.trim().isNotEmpty;
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.pickup ? l10n.pickupTitle : l10n.dropoffTitle),
      ),
      body: ListView(
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        children: [
          Text(l10n.placeNoMap, style: Theme.of(context).textTheme.bodySmall),
          const SizedBox(height: TelalakiSpacing.md),
          OutlinedButton.icon(
            key: const Key('use-location'),
            onPressed: _busy ? null : _useLocation,
            icon: const Icon(Icons.my_location),
            label: Text(l10n.useMyLocation),
          ),
          FutureBuilder<List<SavedPlace>>(
            future: _saved,
            builder: (context, snap) {
              final places = snap.data ?? const <SavedPlace>[];
              if (places.isEmpty) return const SizedBox.shrink();
              return Padding(
                padding: const EdgeInsets.only(top: TelalakiSpacing.md),
                child: Wrap(
                  spacing: TelalakiSpacing.sm,
                  runSpacing: TelalakiSpacing.sm,
                  children: [
                    for (final s in places)
                      ActionChip(
                        avatar: const Icon(Icons.bookmark_outline, size: 18),
                        label: Text(s.label),
                        onPressed: () => _useSaved(s),
                      ),
                  ],
                ),
              );
            },
          ),
          if (_point != null) ...[
            const SizedBox(height: TelalakiSpacing.md),
            Card(
              child: ListTile(
                leading: const Icon(Icons.place, color: TelalakiColors.primary),
                title: Text(_source ?? l10n.placeFromLocation),
                subtitle: Text(
                  '${_point!.$1.toStringAsFixed(5)}, ${_point!.$2.toStringAsFixed(5)}',
                ),
              ),
            ),
          ],
          const SizedBox(height: TelalakiSpacing.lg),
          TextField(
            key: const Key('address'),
            controller: _address,
            maxLength: 300,
            onChanged: (_) => setState(() {}),
            decoration: InputDecoration(
              labelText: l10n.addressLabel,
              helperText: l10n.addressHelp,
            ),
          ),
          TextField(
            key: const Key('landmark'),
            controller: _landmark,
            maxLength: 200,
            decoration: InputDecoration(
              labelText: l10n.landmarkLabel,
              hintText: l10n.landmarkHint,
            ),
          ),
          if (_error != null) ErrorMessage(_error!),
          const SizedBox(height: TelalakiSpacing.lg),
          PrimaryButton(
            key: const Key('place-continue'),
            label: l10n.continueButton,
            busy: _busy,
            onPressed: ready ? _continue : null,
          ),
        ],
      ),
    );
  }
}
