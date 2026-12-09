import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'models.dart';
import 'onboarding_api.dart';
import 'widgets.dart';

/// DS-07 identity documents: national ID or passport, and the driving
/// licence (API-065). ID numbers are not typed in: the officer reads them
/// from the images, so they are never stored in plain text.
class IdentityScreen extends StatelessWidget {
  const IdentityScreen({super.key, required this.checklist, this.today});

  final Checklist checklist;

  /// Fixed date for tests; defaults to now.
  final DateTime? today;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.stepIdentity)),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
          children: [
            _DocumentForm(
              key: const Key('identity-form'),
              licence: false,
              item: checklist.item('IDENTITY'),
              today: today,
            ),
            const SizedBox(height: TelalakiSpacing.xl),
            _DocumentForm(
              key: const Key('licence-form'),
              licence: true,
              item: checklist.item('DRIVING_LICENCE'),
              today: today,
            ),
          ],
        ),
      ),
    );
  }
}

class _DocumentForm extends ConsumerStatefulWidget {
  const _DocumentForm({
    super.key,
    required this.licence,
    required this.item,
    this.today,
  });

  final bool licence;
  final ChecklistItem? item;
  final DateTime? today;

  @override
  ConsumerState<_DocumentForm> createState() => _DocumentFormState();
}

class _DocumentFormState extends ConsumerState<_DocumentForm> {
  String _type = 'NATIONAL_ID';
  Uint8List? _front;
  Uint8List? _back;
  final _number = TextEditingController();
  final _class = TextEditingController();
  DateTime? _expiry;
  bool _busy = false;
  bool _saved = false;
  String? _error;
  Map<String, String> _errors = {};

  String get _docType => widget.licence ? 'DRIVING_LICENCE' : _type;
  bool get _twoSided => _docType != 'PASSPORT';

  DateTime get _today {
    final now = widget.today ?? DateTime.now();
    return DateTime(now.year, now.month, now.day);
  }

  @override
  void dispose() {
    _number.dispose();
    _class.dispose();
    super.dispose();
  }

  Future<void> _capture(bool front) async {
    final bytes = await capturePhoto(context, ref);
    if (bytes == null) return;
    setState(() {
      if (front) {
        _front = bytes;
      } else {
        _back = bytes;
      }
      _saved = false;
    });
  }

  Future<void> _pickExpiry() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _expiry ?? _today.add(const Duration(days: 365)),
      firstDate: _today.add(const Duration(days: 1)),
      lastDate: DateTime(_today.year + 20),
    );
    if (picked != null) setState(() => _expiry = picked);
  }

  Map<String, String> _validate(AppLocalizations l10n) => {
    if (_front == null) 'front_file_id': l10n.photoRequired,
    if (_twoSided && _back == null) 'back_file_id': l10n.photoRequired,
    if (widget.licence && _number.text.trim().isEmpty)
      'document_number': l10n.fieldRequired,
    if (widget.licence && _class.text.trim().isEmpty)
      'licence_class': l10n.fieldRequired,
    if (widget.licence && _expiry == null) 'expires_on': l10n.fieldRequired,
  };

  Future<void> _save() async {
    final l10n = AppLocalizations.of(context);
    setState(() {
      _errors = _validate(l10n);
      _error = null;
    });
    if (_errors.isNotEmpty) return;
    setState(() => _busy = true);
    try {
      final api = ref.read(onboardingApiProvider);
      final front = await api.upload('DRIVER_DOCUMENT', _front!);
      final back = _twoSided
          ? await api.upload('DRIVER_DOCUMENT', _back!)
          : null;
      await api.addDocument({
        'doc_type': _docType,
        'front_file_id': front,
        'back_file_id': ?back,
        if (widget.licence) ...{
          'document_number': _number.text.trim(),
          'licence_class': _class.text.trim(),
          'expires_on': DateFormat('yyyy-MM-dd').format(_expiry!),
        },
      });
      if (mounted) setState(() => _saved = true);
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

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final language = Localizations.localeOf(context).languageCode;
    final item = widget.item;
    final status = _saved ? 'PROVIDED' : item?.status ?? 'MISSING';
    final note = item?.needsFix ?? false
        ? [
            reasonText(l10n, item!.rejectionCode),
            ?item.rejectionNote,
          ].join(' — ')
        : null;
    InputDecoration decoration(String label, String field) => InputDecoration(
      labelText: label,
      errorText: _errors[field],
      border: const OutlineInputBorder(),
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(
          widget.licence ? l10n.itemLicence : l10n.itemIdentity,
          style: text.titleMedium,
        ),
        if (note != null)
          Text(
            note,
            style: TextStyle(color: Theme.of(context).colorScheme.error),
          ),
        const SizedBox(height: TelalakiSpacing.sm),
        if (!widget.licence) ...[
          SegmentedButton<String>(
            segments: [
              ButtonSegment(
                value: 'NATIONAL_ID',
                label: Text(l10n.docNationalId),
              ),
              ButtonSegment(value: 'PASSPORT', label: Text(l10n.docPassport)),
            ],
            selected: {_type},
            onSelectionChanged: (v) => setState(() {
              _type = v.single;
              _back = null;
            }),
          ),
          const SizedBox(height: TelalakiSpacing.sm),
          Text(l10n.idNumberNotNeeded, style: text.bodySmall),
          const SizedBox(height: TelalakiSpacing.sm),
        ],
        CaptureTile(
          key: Key('${_docType.toLowerCase()}-front'),
          label: _twoSided ? l10n.frontSide : l10n.photoPage,
          status: _front == null ? status : 'PROVIDED',
          note: _errors['front_file_id'],
          preview: _front,
          onTap: () => _capture(true),
        ),
        if (_twoSided)
          CaptureTile(
            key: Key('${_docType.toLowerCase()}-back'),
            label: l10n.backSide,
            status: _back == null ? status : 'PROVIDED',
            note: _errors['back_file_id'],
            preview: _back,
            onTap: () => _capture(false),
          ),
        if (widget.licence) ...[
          const SizedBox(height: TelalakiSpacing.sm),
          TextField(
            key: const Key('licence-number'),
            controller: _number,
            maxLength: 40,
            decoration: decoration(l10n.licenceNumber, 'document_number'),
          ),
          TextField(
            key: const Key('licence-class'),
            controller: _class,
            maxLength: 10,
            textCapitalization: TextCapitalization.characters,
            decoration: decoration(l10n.licenceClass, 'licence_class'),
          ),
          InkWell(
            key: const Key('licence-expiry'),
            onTap: _pickExpiry,
            child: InputDecorator(
              decoration: decoration(l10n.expiryDate, 'expires_on'),
              child: Text(
                _expiry == null
                    ? ''
                    : DateFormat.yMMMd(language).format(_expiry!),
              ),
            ),
          ),
        ],
        ErrorMessage(_error),
        const SizedBox(height: TelalakiSpacing.md),
        PrimaryButton(
          key: Key('save-${widget.licence ? 'licence' : 'identity'}'),
          label: _saved ? l10n.saved : l10n.save,
          busy: _busy,
          onPressed: _saved ? null : _save,
        ),
      ],
    );
  }
}
