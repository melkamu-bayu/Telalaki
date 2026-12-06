import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'booking_api.dart';
import 'common.dart';
import 'draft.dart';
import 'models.dart';
import 'vehicle_screen.dart';

const maxItems = 20;
const maxPhotos = 5;

/// CS-08: the goods as item lines, photos and the prohibited-goods declaration.
class ItemsScreen extends ConsumerStatefulWidget {
  const ItemsScreen({super.key, required this.draft});

  final BookingDraft draft;

  @override
  ConsumerState<ItemsScreen> createState() => _ItemsScreenState();
}

class _ItemsScreenState extends ConsumerState<ItemsScreen> {
  late final Future<List<CargoCategory>> _categories = ref
      .read(bookingApiProvider)
      .cargoCategories();
  late final _description = TextEditingController(
    text: widget.draft.description,
  );
  bool _uploading = false;
  String? _error;

  BookingDraft get d => widget.draft;

  @override
  void dispose() {
    _description.dispose();
    super.dispose();
  }

  List<CargoCategory> _offered(List<CargoCategory> all) {
    final defaults = d.service.defaultCargoCategories.toSet();
    final first = all.where(
      (c) => defaults.contains(c.code) || defaults.contains(c.id),
    );
    return [...first, ...all.where((c) => !first.contains(c))];
  }

  Future<void> _edit(List<CargoCategory> all, [int? index]) async {
    final offered = _offered(all);
    final start = index == null ? _newItem(offered) : d.items[index].copy();
    final result = await showModalBottomSheet<ItemDraft>(
      context: context,
      isScrollControlled: true,
      useSafeArea: true,
      builder: (_) => ItemEditor(
        item: start,
        categories: offered,
        presets: d.service.sizePresets,
      ),
    );
    if (result == null) return;
    setState(() {
      if (index == null) {
        d.items.add(result);
      } else {
        d.items[index] = result;
      }
    });
  }

  ItemDraft _newItem(List<CargoCategory> offered) {
    final category = offered.firstWhere(
      (c) => !c.isProhibited,
      orElse: () => offered.first,
    );
    final item = ItemDraft(category: category);
    final preset = d.service.sizePresets.firstOrNull;
    if (preset != null) _applyPreset(item, preset);
    return item;
  }

  Future<void> _addPhoto(bool camera) async {
    final l10n = AppLocalizations.of(context);
    setState(() => _error = null);
    final bytes = await ref.read(photoPickerProvider).pick(camera: camera);
    if (bytes == null) return;
    setState(() => _uploading = true);
    try {
      final id = await ref
          .read(uploaderProvider)
          .upload(
            purpose: 'CARGO_PHOTO',
            bytes: bytes,
            capturedAt: DateTime.now(),
          );
      setState(() => d.photoIds.add(id));
    } on Object catch (e) {
      if (mounted) {
        setState(
          () => _error = '${l10n.photoFailed} ${bookingErrorText(context, e)}',
        );
      }
    } finally {
      if (mounted) setState(() => _uploading = false);
    }
  }

  void _continue() {
    d.description = _description.text.trim();
    Navigator.of(context)
        .push(MaterialPageRoute<void>(builder: (_) => VehicleScreen(draft: d)));
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final lang = appLanguage(context);
    final photosOk = !d.photosRequired || d.photoIds.isNotEmpty;
    final ready =
        d.items.isNotEmpty &&
        d.items.every((i) => i.isValid) &&
        d.declared &&
        photosOk &&
        !_uploading;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.goodsTitle)),
      body: FutureBuilder<List<CargoCategory>>(
        future: _categories,
        builder: (context, snap) {
          if (snap.hasError) {
            return Center(child: Text(bookingErrorText(context, snap.error!)));
          }
          if (!snap.hasData) {
            return const Center(child: CircularProgressIndicator());
          }
          final all = snap.data!;
          return ListView(
            padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
            children: [
              Text(
                l10n.goodsHelp,
                style: Theme.of(context).textTheme.bodySmall,
              ),
              const SizedBox(height: TelalakiSpacing.md),
              for (final (i, item) in d.items.indexed)
                Card(
                  child: ListTile(
                    key: Key('item-$i'),
                    title: Text(
                      '${item.quantity} × ${item.description.isEmpty ? item.category.name(lang) : item.description}',
                    ),
                    subtitle: Text(
                      [
                        item.category.name(lang),
                        if (item.hasSize)
                          '${item.lengthCm}×${item.widthCm}×${item.heightCm} cm',
                        if (item.weightG != null)
                          l10n.kgEach(
                            (item.weightG! / 1000).toStringAsFixed(1),
                          ),
                        if (!item.isValid) l10n.itemIncomplete,
                      ].join(' · '),
                    ),
                    onTap: () => _edit(all, i),
                    trailing: PopupMenuButton<String>(
                      onSelected: (v) => setState(() {
                        if (v == 'copy' && d.items.length < maxItems) {
                          d.items.insert(i + 1, item.copy());
                        }
                        if (v == 'delete') d.items.removeAt(i);
                      }),
                      itemBuilder: (_) => [
                        PopupMenuItem(
                          value: 'copy',
                          child: Text(l10n.duplicate),
                        ),
                        PopupMenuItem(
                          value: 'delete',
                          child: Text(l10n.delete),
                        ),
                      ],
                    ),
                  ),
                ),
              if (d.items.length < maxItems)
                OutlinedButton.icon(
                  key: const Key('add-item'),
                  onPressed: () => _edit(all),
                  icon: const Icon(Icons.add),
                  label: Text(l10n.addItem),
                ),
              if (d.items.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.symmetric(
                    vertical: TelalakiSpacing.sm,
                  ),
                  child: Text(
                    l10n.goodsTotals(
                      d.pieces,
                      (d.weightG / 1000).toStringAsFixed(1),
                    ),
                  ),
                ),
              const Divider(height: TelalakiSpacing.xl),
              Text(
                d.photosRequired ? l10n.photosRequired : l10n.photosOptional,
                style: Theme.of(context).textTheme.titleSmall,
              ),
              const SizedBox(height: TelalakiSpacing.sm),
              Wrap(
                spacing: TelalakiSpacing.sm,
                children: [
                  for (final (i, _) in d.photoIds.indexed)
                    InputChip(
                      label: Text(l10n.photoN(i + 1)),
                      onDeleted: () => setState(() => d.photoIds.removeAt(i)),
                    ),
                  if (d.photoIds.length < maxPhotos && !_uploading) ...[
                    ActionChip(
                      avatar: const Icon(Icons.photo_camera_outlined, size: 18),
                      label: Text(l10n.takePhoto),
                      onPressed: () => _addPhoto(true),
                    ),
                    ActionChip(
                      avatar: const Icon(
                        Icons.photo_library_outlined,
                        size: 18,
                      ),
                      label: Text(l10n.choosePhoto),
                      onPressed: () => _addPhoto(false),
                    ),
                  ],
                  if (_uploading)
                    const SizedBox.square(
                      dimension: 24,
                      child: CircularProgressIndicator(strokeWidth: 2),
                    ),
                ],
              ),
              const SizedBox(height: TelalakiSpacing.md),
              TextField(
                controller: _description,
                maxLength: 500,
                maxLines: 3,
                minLines: 1,
                decoration: InputDecoration(labelText: l10n.goodsDescription),
              ),
              CheckboxListTile(
                key: const Key('declare'),
                contentPadding: EdgeInsets.zero,
                value: d.declared,
                onChanged: (v) => setState(() => d.declared = v ?? false),
                title: Text(l10n.declaration),
                subtitle: Text(
                  l10n.prohibitedList(
                    all
                        .where((c) => c.isProhibited)
                        .map((c) => c.name(lang))
                        .join(', '),
                  ),
                ),
              ),
              ErrorMessage(_error),
              const SizedBox(height: TelalakiSpacing.md),
              PrimaryButton(
                key: const Key('items-continue'),
                label: l10n.seePrices,
                onPressed: ready ? _continue : null,
              ),
            ],
          );
        },
      ),
    );
  }
}

void _applyPreset(ItemDraft item, SizePreset p) {
  item
    ..preset = p.code
    ..lengthCm = p.lengthCm
    ..widthCm = p.widthCm
    ..heightCm = p.heightCm
    ..weightG = p.maxWeightG;
}

/// Bottom sheet editing one item line.
class ItemEditor extends StatefulWidget {
  const ItemEditor({
    super.key,
    required this.item,
    required this.categories,
    required this.presets,
  });

  final ItemDraft item;
  final List<CargoCategory> categories;
  final List<SizePreset> presets;

  @override
  State<ItemEditor> createState() => _ItemEditorState();
}

class _ItemEditorState extends State<ItemEditor> {
  late final ItemDraft it = widget.item;
  late final _desc = TextEditingController(text: it.description);
  late final _l = TextEditingController(text: it.lengthCm?.toString() ?? '');
  late final _w = TextEditingController(text: it.widthCm?.toString() ?? '');
  late final _h = TextEditingController(text: it.heightCm?.toString() ?? '');
  late final _kg = TextEditingController(
    text: it.weightG == null ? '' : (it.weightG! / 1000).toString(),
  );
  late bool _custom = it.preset == null;

  @override
  void dispose() {
    for (final c in [_desc, _l, _w, _h, _kg]) {
      c.dispose();
    }
    super.dispose();
  }

  int? _cm(TextEditingController c) {
    final v = int.tryParse(c.text.trim());
    return v != null && v >= 1 && v <= 2000 ? v : null;
  }

  void _sync() {
    it.description = _desc.text;
    if (_custom) {
      it
        ..preset = null
        ..lengthCm = _cm(_l)
        ..widthCm = _cm(_w)
        ..heightCm = _cm(_h);
    }
    final kg = double.tryParse(_kg.text.trim().replaceAll(',', '.'));
    it.weightG = kg != null && kg > 0 && kg <= 10000
        ? (kg * 1000).round()
        : null;
  }

  void _preset(SizePreset p) => setState(() {
    _custom = false;
    _applyPreset(it, p);
    _l.text = '${p.lengthCm}';
    _w.text = '${p.widthCm}';
    _h.text = '${p.heightCm}';
    _kg.text = '${p.maxWeightG / 1000}';
  });

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final lang = appLanguage(context);
    _sync();
    final digits = [FilteringTextInputFormatter.digitsOnly];
    return Padding(
      padding: EdgeInsets.only(bottom: MediaQuery.viewInsetsOf(context).bottom),
      child: ListView(
        shrinkWrap: true,
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        children: [
          Text(l10n.itemTitle, style: Theme.of(context).textTheme.titleLarge),
          const SizedBox(height: TelalakiSpacing.md),
          Text(l10n.cargoCategory),
          Wrap(
            spacing: TelalakiSpacing.sm,
            children: [
              for (final c in widget.categories)
                ChoiceChip(
                  label: Text(c.name(lang)),
                  selected: it.category.id == c.id,
                  onSelected: c.isProhibited
                      ? null
                      : (_) => setState(() => it.category = c),
                  tooltip: c.isProhibited ? l10n.prohibited : null,
                ),
            ],
          ),
          TextField(
            key: const Key('item-description'),
            controller: _desc,
            maxLength: 120,
            onChanged: (_) => setState(() {}),
            decoration: InputDecoration(
              labelText: l10n.itemDescription,
              hintText: l10n.itemDescriptionHint,
            ),
          ),
          CountStepper(
            label: l10n.quantity,
            value: it.quantity,
            min: 1,
            max: 100,
            onChanged: (v) => setState(() => it.quantity = v),
          ),
          Text(l10n.size),
          Wrap(
            spacing: TelalakiSpacing.sm,
            children: [
              for (final p in widget.presets)
                ChoiceChip(
                  label: Text(_presetName(l10n, p.code)),
                  selected: !_custom && it.preset == p.code,
                  onSelected: (_) => _preset(p),
                ),
              ChoiceChip(
                label: Text(l10n.enterSize),
                selected: _custom,
                onSelected: (_) => setState(() => _custom = true),
              ),
            ],
          ),
          if (_custom)
            Row(
              children: [
                for (final (c, label, key) in [
                  (_l, l10n.lengthCm, 'len'),
                  (_w, l10n.widthCm, 'wid'),
                  (_h, l10n.heightCm, 'hei'),
                ])
                  Expanded(
                    child: Padding(
                      padding: const EdgeInsets.only(right: TelalakiSpacing.sm),
                      child: TextField(
                        key: Key('item-$key'),
                        controller: c,
                        keyboardType: TextInputType.number,
                        inputFormatters: digits,
                        onChanged: (_) => setState(() {}),
                        decoration: InputDecoration(labelText: label),
                      ),
                    ),
                  ),
              ],
            ),
          if (it.category.requiresDimensions && !it.hasSize)
            ErrorMessage(l10n.sizeRequired),
          TextField(
            key: const Key('item-kg'),
            controller: _kg,
            keyboardType: const TextInputType.numberWithOptions(decimal: true),
            onChanged: (_) => setState(() {}),
            decoration: InputDecoration(
              labelText: l10n.weightKg,
              helperText: l10n.weightHelp,
            ),
          ),
          for (final (value, label, set) in [
            (it.fragile, l10n.fragile, (bool v) => it.fragile = v),
            (it.keepUpright, l10n.keepUpright, (bool v) => it.keepUpright = v),
            (it.keepDry, l10n.keepDry, (bool v) => it.keepDry = v),
            (
              it.twoPersonLift,
              l10n.twoPerson,
              (bool v) => it.twoPersonLift = v,
            ),
          ])
            SwitchListTile(
              contentPadding: EdgeInsets.zero,
              value: value,
              title: Text(label),
              onChanged: (v) => setState(() => set(v)),
            ),
          const SizedBox(height: TelalakiSpacing.md),
          PrimaryButton(
            key: const Key('item-save'),
            label: l10n.save,
            onPressed: it.isValid ? () => Navigator.of(context).pop(it) : null,
          ),
        ],
      ),
    );
  }
}

String _presetName(AppLocalizations l10n, String code) => switch (code) {
  'ENVELOPE' => l10n.presetEnvelope,
  'SMALL_BOX' => l10n.presetSmall,
  'MEDIUM_BOX' => l10n.presetMedium,
  'LARGE_BOX' => l10n.presetLarge,
  _ => code,
};
