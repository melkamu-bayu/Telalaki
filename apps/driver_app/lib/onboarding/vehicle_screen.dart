import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'models.dart';
import 'onboarding_api.dart';
import 'widgets.dart';

/// DS-08 vehicle details with the measured cargo space (API-066…068).
class VehicleScreen extends ConsumerStatefulWidget {
  const VehicleScreen({super.key});

  @override
  ConsumerState<VehicleScreen> createState() => _VehicleState();
}

class _VehicleState extends ConsumerState<VehicleScreen> {
  List<VehicleCategory>? _categories;
  Vehicle? _vehicle;
  Object? _loadError;

  String? _category;
  final _make = TextEditingController();
  final _model = TextEditingController();
  final _year = TextEditingController();
  final _colour = TextEditingController();
  final _region = TextEditingController(text: 'AA');
  final _code = TextEditingController();
  final _number = TextEditingController();
  bool _ownerIsDriver = true;
  final _owner = TextEditingController();
  final _capacity = TextEditingController();
  final _length = TextEditingController();
  final _width = TextEditingController();
  final _height = TextEditingController();
  bool _cover = false;

  bool _busy = false;
  String? _error;
  Map<String, String> _errors = {};

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    for (final c in [
      _make,
      _model,
      _year,
      _colour,
      _region,
      _code,
      _number,
      _owner,
      _capacity,
      _length,
      _width,
      _height,
    ]) {
      c.dispose();
    } // fmt: skip
    super.dispose();
  }

  Future<void> _load() async {
    setState(() => _loadError = null);
    try {
      final api = ref.read(onboardingApiProvider);
      final categories = await api.categories(await api.cityId());
      final vehicle = await api.vehicle();
      if (!mounted) return;
      setState(() {
        _categories = categories;
        _vehicle = vehicle;
        if (vehicle != null) _fill(vehicle);
      });
    } on SessionEndedException {
      // The router returns to phone entry.
    } on Object catch (e) {
      if (mounted) setState(() => _loadError = e);
    }
  }

  void _fill(Vehicle v) {
    _category = v.categoryCode;
    _make.text = v.make;
    _model.text = v.model;
    _year.text = v.year?.toString() ?? '';
    _colour.text = v.colour;
    _region.text = v.plateRegion;
    _code.text = v.plateCode;
    _number.text = v.plateNumber;
    _ownerIsDriver = v.ownerIsDriver;
    _owner.text = v.ownerIsDriver ? '' : v.ownerName;
    _capacity.text = '${v.capacityKg}';
    _length.text = '${v.cargoLengthCm}';
    _width.text = '${v.cargoWidthCm}';
    _height.text = '${v.cargoHeightCm}';
    _cover = v.hasWeatherCover;
  }

  VehicleCategory? get _selected {
    for (final c in _categories ?? const <VehicleCategory>[]) {
      if (c.code == _category) return c;
    }
    return null;
  }

  int? _int(TextEditingController c) => int.tryParse(c.text.trim());

  /// Same rules as the server (FR-DRV-03), so most mistakes show at once.
  Map<String, String> _validate(AppLocalizations l10n) {
    final category = _selected;
    final errors = <String, String>{};
    void need(String field, TextEditingController c) {
      if (c.text.trim().isEmpty) errors[field] = l10n.fieldRequired;
    }

    if (category == null) errors['category_code'] = l10n.chooseCategory;
    need('make', _make);
    need('model', _model);
    need('colour', _colour);
    // DS-08 asks for a region list; the official region codes are not in the
    // docs yet, so the region is typed (server checks the shape, the officer
    // checks it against the libre).
    if (!RegExp(r'^[A-Za-z]{2,4}$').hasMatch(_region.text.trim())) {
      errors['plate_region'] = l10n.plateInvalid;
    }
    if (!RegExp(r'^[0-9]{1,2}$').hasMatch(_code.text.trim())) {
      errors['plate_code'] = l10n.plateInvalid;
    }
    if (!RegExp(r'^[A-Za-z0-9]{3,8}$')
        .hasMatch(_number.text.replaceAll(RegExp(r'[\s-]'), ''))) {
      errors['plate_number'] = l10n.plateInvalid;
    }
    final year = _year.text.trim();
    if (year.isNotEmpty &&
        ((int.tryParse(year) ?? 0) < 1970 || int.parse(year) > 2100)) {
      errors['year'] = l10n.fieldInvalid;
    }
    if (!_ownerIsDriver) need('owner_name', _owner);
    for (final (field, controller, limit) in [
      ('capacity_kg', _capacity, category?.maxWeightKg),
      ('cargo_length_cm', _length, category?.maxLengthCm),
      ('cargo_width_cm', _width, category?.maxWidthCm),
      ('cargo_height_cm', _height, category?.heightLimitCm),
    ]) {
      final value = _int(controller);
      if (value == null || value <= 0) {
        errors[field] = l10n.fieldRequired;
      } else if (limit != null && value > limit) {
        errors[field] = l10n.atMost(limit);
      }
    }
    return errors;
  }

  Future<void> _save() async {
    final l10n = AppLocalizations.of(context);
    setState(() {
      _errors = _validate(l10n);
      _error = null;
    });
    if (_errors.isNotEmpty) return;
    setState(() => _busy = true);
    try {
      final saved = await ref.read(onboardingApiProvider).saveVehicle(
        _vehicle?.id,
        {
          'category_code': _category,
          'make': _make.text.trim(),
          'model': _model.text.trim(),
          'year': _int(_year),
          'colour': _colour.text.trim(),
          'plate_region': _region.text.trim().toUpperCase(),
          'plate_code': _code.text.trim(),
          'plate_number': _number.text.trim(),
          'owner_is_driver': _ownerIsDriver,
          if (!_ownerIsDriver) 'owner_name': _owner.text.trim(),
          'capacity_kg': _int(_capacity),
          'cargo_length_cm': _int(_length),
          'cargo_width_cm': _int(_width),
          'cargo_height_cm': _int(_height),
          'has_weather_cover': _cover,
        },
      );
      if (mounted) {
        setState(() => _vehicle = saved);
        Navigator.of(context).pop();
      }
    } on SessionEndedException {
      // The router returns to phone entry.
    } on Object catch (e) {
      if (mounted) {
        setState(() {
          _errors = fieldErrors(context, e);
          if (_errors.isEmpty) _error = onboardingErrorText(context, e);
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String _guide(AppLocalizations l10n, VehicleCategory c) =>
      switch (c.cargoSpaceType) {
        'CARRIER_BOX' => l10n.measureCarrierBox,
        'TRUNK_AND_SEAT' => l10n.measureTrunk,
        'ENCLOSED_CABIN' => l10n.measureCabin,
        'OPEN_BED' => l10n.measureOpenBed,
        _ => l10n.measureBox,
      };

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final language = Localizations.localeOf(context).languageCode;
    final categories = _categories;
    final locked = _vehicle != null && !_vehicle!.editable;
    const gap = SizedBox(height: TelalakiSpacing.md);
    InputDecoration deco(String label, String field, {String? suffix}) =>
        InputDecoration(
          labelText: label,
          errorText: _errors[field],
          suffixText: suffix,
          border: const OutlineInputBorder(),
        );
    Widget number(
      String key,
      TextEditingController c,
      String label,
      String field,
      String suffix,
    ) => TextField(
      key: Key(key),
      controller: c,
      enabled: !locked,
      keyboardType: TextInputType.number,
      inputFormatters: [FilteringTextInputFormatter.digitsOnly],
      decoration: deco(label, field, suffix: suffix),
    );
    return Scaffold(
      appBar: AppBar(title: Text(l10n.stepVehicle)),
      body: SafeArea(
        child: categories == null
            ? Center(
                child: _loadError == null
                    ? const CircularProgressIndicator()
                    : TextButton(
                        onPressed: _load,
                        child: Text(onboardingErrorText(context, _loadError!)),
                      ),
              )
            : ListView(
                padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
                children: [
                  Text(l10n.goodsOnlyNotice, style: text.bodyMedium),
                  if (locked) ...[
                    gap,
                    Text(l10n.vehicleLocked, style: text.bodyMedium),
                  ],
                  gap,
                  Text(l10n.chooseCategory, style: text.titleMedium),
                  for (final c in categories)
                    Card(
                      color: _category == c.code
                          ? Theme.of(context).colorScheme.primaryContainer
                          : null,
                      child: ListTile(
                        key: Key('category-${c.code}'),
                        title: Text(c.name(language)),
                        subtitle: Text(
                          l10n.categoryLimits(
                            c.maxWeightKg,
                            c.maxLengthCm,
                            c.maxWidthCm,
                            c.heightLimitCm,
                          ),
                        ),
                        trailing: _category == c.code
                            ? const Icon(Icons.check_circle)
                            : null,
                        onTap: locked
                            ? null
                            : () => setState(() => _category = c.code),
                      ),
                    ),
                  if (_errors['category_code'] != null)
                    ErrorMessage(_errors['category_code']),
                  gap,
                  TextField(
                    key: const Key('make'),
                    controller: _make,
                    enabled: !locked,
                    decoration: deco(l10n.make, 'make'),
                  ),
                  gap,
                  TextField(
                    key: const Key('model'),
                    controller: _model,
                    enabled: !locked,
                    decoration: deco(l10n.model, 'model'),
                  ),
                  gap,
                  number('year', _year, l10n.yearOptional, 'year', ''),
                  gap,
                  TextField(
                    key: const Key('colour'),
                    controller: _colour,
                    enabled: !locked,
                    decoration: deco(l10n.colour, 'colour'),
                  ),
                  gap,
                  Text(l10n.plate, style: text.titleMedium),
                  const SizedBox(height: TelalakiSpacing.sm),
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      SizedBox(
                        width: 96,
                        child: TextField(
                          key: const Key('plate-region'),
                          controller: _region,
                          enabled: !locked,
                          maxLength: 4,
                          textCapitalization: TextCapitalization.characters,
                          decoration: deco(l10n.plateRegion, 'plate_region'),
                        ),
                      ),
                      const SizedBox(width: TelalakiSpacing.sm),
                      SizedBox(
                        width: 80,
                        child: number(
                          'plate-code',
                          _code,
                          l10n.plateCode,
                          'plate_code',
                          '',
                        ),
                      ),
                      const SizedBox(width: TelalakiSpacing.sm),
                      Expanded(
                        child: TextField(
                          key: const Key('plate-number'),
                          controller: _number,
                          enabled: !locked,
                          textCapitalization: TextCapitalization.characters,
                          decoration: deco(l10n.plateNumber, 'plate_number'),
                        ),
                      ),
                    ],
                  ),
                  gap,
                  SwitchListTile(
                    key: const Key('owner-is-driver'),
                    contentPadding: EdgeInsets.zero,
                    value: _ownerIsDriver,
                    title: Text(l10n.ownerIsMe),
                    onChanged: locked
                        ? null
                        : (v) => setState(() => _ownerIsDriver = v),
                  ),
                  if (!_ownerIsDriver) ...[
                    TextField(
                      key: const Key('owner-name'),
                      controller: _owner,
                      enabled: !locked,
                      decoration: deco(l10n.ownerName, 'owner_name'),
                    ),
                    const SizedBox(height: TelalakiSpacing.sm),
                    Text(l10n.ownerAuthorisationNeeded, style: text.bodySmall),
                  ],
                  gap,
                  Text(l10n.cargoSpace, style: text.titleMedium),
                  if (_selected != null)
                    Padding(
                      padding: const EdgeInsets.symmetric(
                        vertical: TelalakiSpacing.sm,
                      ),
                      child: Text(
                        _guide(l10n, _selected!),
                        style: text.bodySmall,
                      ),
                    ),
                  number(
                    'capacity',
                    _capacity,
                    l10n.capacityKg,
                    'capacity_kg',
                    'kg',
                  ),
                  gap,
                  number(
                    'length',
                    _length,
                    l10n.lengthCm,
                    'cargo_length_cm',
                    'cm',
                  ),
                  gap,
                  number('width', _width, l10n.widthCm, 'cargo_width_cm', 'cm'),
                  gap,
                  number(
                    'height',
                    _height,
                    l10n.heightCm,
                    'cargo_height_cm',
                    'cm',
                  ),
                  SwitchListTile(
                    key: const Key('weather-cover'),
                    contentPadding: EdgeInsets.zero,
                    value: _cover,
                    title: Text(l10n.weatherCover),
                    onChanged: locked
                        ? null
                        : (v) => setState(() => _cover = v),
                  ),
                  ErrorMessage(_error),
                  const SizedBox(height: TelalakiSpacing.lg),
                  PrimaryButton(
                    key: const Key('save-vehicle'),
                    label: l10n.save,
                    busy: _busy,
                    onPressed: locked ? null : _save,
                  ),
                ],
              ),
      ),
    );
  }
}
