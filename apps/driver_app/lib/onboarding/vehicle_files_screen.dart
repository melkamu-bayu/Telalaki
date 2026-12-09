import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'hub_screen.dart' show documentLabel, photoLabel;
import 'models.dart';
import 'onboarding_api.dart';
import 'widgets.dart';

/// DS-09 vehicle documents and photos required for the vehicle's class
/// (API-069, API-070).
class VehicleFilesScreen extends ConsumerStatefulWidget {
  const VehicleFilesScreen({super.key, this.today});

  /// Fixed date for tests; defaults to now.
  final DateTime? today;

  @override
  ConsumerState<VehicleFilesScreen> createState() => _VehicleFilesState();
}

class _VehicleFilesState extends ConsumerState<VehicleFilesScreen> {
  Vehicle? _vehicle;
  bool _loaded = false;
  Object? _loadError;
  final _busy = <String>{};
  final _previews = <String, Uint8List>{};
  final _errors = <String, String>{};

  DateTime get _today {
    final now = widget.today ?? DateTime.now();
    return DateTime(now.year, now.month, now.day);
  }

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() => _loadError = null);
    try {
      final vehicle = await ref.read(onboardingApiProvider).vehicle();
      if (mounted) {
        setState(() {
          _vehicle = vehicle;
          _loaded = true;
        });
      }
    } on SessionEndedException {
      // The router returns to phone entry.
    } on Object catch (e) {
      if (mounted) setState(() => _loadError = e);
    }
  }

  Future<DateTime?> _askExpiry(String label) => showDatePicker(
    context: context,
    helpText: label,
    initialDate: _today.add(const Duration(days: 365)),
    firstDate: _today.add(const Duration(days: 1)),
    lastDate: DateTime(_today.year + 10),
  );

  Future<void> _run(
    String slot,
    Future<Vehicle> Function(Uint8List) send,
  ) async {
    final bytes = await capturePhoto(context, ref);
    if (bytes == null || !mounted) return;
    setState(() {
      _busy.add(slot);
      _errors.remove(slot);
    });
    try {
      final vehicle = await send(bytes);
      if (mounted) {
        setState(() {
          _vehicle = vehicle;
          _previews[slot] = bytes;
        });
      }
    } on SessionEndedException {
      // The router returns to phone entry.
    } on Object catch (e) {
      if (mounted) {
        final fields = fieldErrors(context, e);
        setState(
          () => _errors[slot] =
              fields.values.firstOrNull ?? onboardingErrorText(context, e),
        );
      }
    } finally {
      if (mounted) setState(() => _busy.remove(slot));
    }
  }

  Future<void> _document(String type) async {
    final l10n = AppLocalizations.of(context);
    DateTime? expiry;
    if (expiryRequired.contains(type)) {
      expiry = await _askExpiry(l10n.expiryOf(documentLabel(l10n, type)));
      if (expiry == null) return;
    }
    final api = ref.read(onboardingApiProvider);
    final vehicle = _vehicle!;
    await _run('DOC:$type', (bytes) async {
      final id = await api.upload('VEHICLE_DOCUMENT', bytes);
      return api.addVehicleDocument(vehicle.id, {
        'doc_type': type,
        'file_id': id,
        if (expiry != null)
          'expires_on': DateFormat('yyyy-MM-dd').format(expiry),
      });
    });
  }

  Future<void> _photo(String angle) async {
    final api = ref.read(onboardingApiProvider);
    final vehicle = _vehicle!;
    await _run('PHOTO:$angle', (bytes) async {
      final id = await api.upload('VEHICLE_PHOTO', bytes);
      return api.putPhoto(vehicle.id, angle, id);
    });
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final language = Localizations.localeOf(context).languageCode;
    final vehicle = _vehicle;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.stepVehicleFiles)),
      body: SafeArea(
        child: !_loaded
            ? Center(
                child: _loadError == null
                    ? const CircularProgressIndicator()
                    : TextButton(
                        onPressed: _load,
                        child: Text(onboardingErrorText(context, _loadError!)),
                      ),
              )
            : vehicle == null
            ? Center(child: Text(l10n.addVehicleFirst))
            : ListView(
                padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
                children: [
                  Text(l10n.vehicleDocuments, style: text.titleMedium),
                  const SizedBox(height: TelalakiSpacing.sm),
                  for (final type in vehicle.requiredDocuments)
                    Builder(
                      builder: (context) {
                        final doc = vehicle.document(type);
                        final slot = 'DOC:$type';
                        final note =
                            _errors[slot] ??
                            (doc?.status == 'REJECTED'
                                ? [
                                    reasonText(l10n, doc!.rejectionCode),
                                    ?doc.rejectionNote,
                                  ].join(' — ')
                                : doc?.expiresOn == null
                                ? null
                                : l10n.expiresOn(
                                    DateFormat.yMMMd(language)
                                        .format(doc!.expiresOn!),
                                  ));
                        return CaptureTile(
                          key: Key('doc-$type'),
                          label: documentLabel(l10n, type),
                          status: doc?.status ?? 'MISSING',
                          note: note,
                          preview: _previews[slot],
                          busy: _busy.contains(slot),
                          onTap: () => _document(type),
                        );
                      },
                    ),
                  const SizedBox(height: TelalakiSpacing.lg),
                  Text(l10n.vehiclePhotos, style: text.titleMedium),
                  const SizedBox(height: TelalakiSpacing.sm),
                  Text(l10n.photoGuide, style: text.bodySmall),
                  const SizedBox(height: TelalakiSpacing.sm),
                  for (final angle in vehicle.requiredPhotos)
                    CaptureTile(
                      key: Key('photo-$angle'),
                      label: photoLabel(l10n, angle),
                      status: vehicle.photoAngles.contains(angle)
                          ? 'PROVIDED'
                          : 'MISSING',
                      note: _errors['PHOTO:$angle'],
                      preview: _previews['PHOTO:$angle'],
                      busy: _busy.contains('PHOTO:$angle'),
                      onTap: vehicle.editable ? () => _photo(angle) : null,
                    ),
                ],
              ),
      ),
    );
  }
}
