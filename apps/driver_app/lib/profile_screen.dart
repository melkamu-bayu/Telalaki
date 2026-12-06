import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import 'l10n/app_localizations.dart';

/// Minimum driver age [BASELINE], checked again by the backend (FR-DRV-01).
const minDriverAge = 21;

/// DS-06 personal details (API-060). The live selfie is added with document
/// uploads in driver onboarding, which needs the files API.
class DriverProfileScreen extends ConsumerStatefulWidget {
  const DriverProfileScreen({super.key, this.today});

  /// Fixed date for tests; defaults to now.
  final DateTime? today;

  @override
  ConsumerState<DriverProfileScreen> createState() =>
      _DriverProfileScreenState();
}

class _DriverProfileScreenState extends ConsumerState<DriverProfileScreen> {
  final _name = TextEditingController();
  final _contactName = TextEditingController();
  final _contactPhone = TextEditingController();
  DateTime? _birthDate;
  String? _gender;
  String? _cityId;
  bool _accepted = false;
  bool _busy = false;
  final Map<String, String> _errors = {};
  String? _error;

  DateTime get _today {
    final now = widget.today ?? DateTime.now();
    return DateTime(now.year, now.month, now.day);
  }

  DateTime get _latestBirthDate =>
      DateTime(_today.year - minDriverAge, _today.month, _today.day);

  @override
  void initState() {
    super.initState();
    final cities = ref.read(authControllerProvider).config?.cities ?? const [];
    if (cities.length == 1) _cityId = cities.single.id;
  }

  @override
  void dispose() {
    _name.dispose();
    _contactName.dispose();
    _contactPhone.dispose();
    super.dispose();
  }

  Future<void> _pickBirthDate() async {
    final picked = await showDatePicker(
      context: context,
      initialDate: _birthDate ?? _latestBirthDate,
      firstDate: DateTime(_today.year - 100),
      lastDate: _latestBirthDate,
      initialEntryMode: DatePickerEntryMode.calendarOnly,
    );
    if (picked != null) {
      setState(() {
        _birthDate = picked;
        _errors.remove('date_of_birth');
      });
    }
  }

  Map<String, String> _validate(AppLocalizations l10n) => {
    if (cleanPersonName(_name.text) == null) 'full_name': l10n.fullNameInvalid,
    if (_birthDate == null) 'date_of_birth': l10n.dateOfBirthMissing,
    if (_birthDate != null && _birthDate!.isAfter(_latestBirthDate))
      'date_of_birth': l10n.tooYoung(minDriverAge),
    if (_cityId == null) 'city_id': l10n.cityMissing,
    if (cleanPersonName(_contactName.text) == null)
      'emergency_contact_name': l10n.fullNameInvalid,
    if (normalizeEtMobile(_contactPhone.text) == null)
      'emergency_contact_phone': l10n.emergencyPhoneInvalid,
  };

  Future<void> _submit() async {
    final l10n = AppLocalizations.of(context);
    final controller = ref.read(authControllerProvider);
    final config = controller.config;
    setState(() {
      _errors
        ..clear()
        ..addAll(_validate(l10n));
      _error = null;
    });
    if (_errors.isNotEmpty || config == null) return;
    setState(() => _busy = true);
    try {
      await controller.authorized(
        (api, bearer) => api.post(
          '/v1/driver/profile',
          bearer: bearer,
          body: {
            'full_name': cleanPersonName(_name.text),
            'date_of_birth': DateFormat('yyyy-MM-dd').format(_birthDate!),
            'gender': _gender,
            'city_id': _cityId,
            'emergency_contact_name': cleanPersonName(_contactName.text),
            'emergency_contact_phone': normalizeEtMobile(_contactPhone.text),
            'accepted_terms_version': config.termsVersion,
            'accepted_privacy_version': config.privacyVersion,
          },
        ),
      );
      await controller.profileCreated();
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.code == 'LEGAL_VERSION_OUTDATED') {
        await controller.reloadConfig();
        setState(() {
          _accepted = false;
          _error = l10n.legalUpdated;
        });
      } else if (e.code == 'PROFILE_ALREADY_EXISTS') {
        await controller.profileCreated();
      } else {
        setState(() {
          for (final p in e.errors) {
            final field = p.field.split('.').last;
            _errors[field] = switch (p.code) {
              'too_young' => l10n.tooYoung(minDriverAge),
              'unknown_city' => l10n.cityMissing,
              _ when field.contains('phone') => l10n.emergencyPhoneInvalid,
              _ when field.contains('name') => l10n.fullNameInvalid,
              _ => p.message ?? '',
            };
          }
          if (e.errors.isEmpty) {
            _error = authErrorText(AuthLocalizations.of(context), e);
          }
        });
      }
    } on SessionEndedException {
      // The router returns to phone entry.
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  InputDecoration _decoration(String label, String field) => InputDecoration(
    labelText: label,
    errorText: _errors[field],
    border: const OutlineInputBorder(),
  );

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final controller = ref.watch(authControllerProvider);
    final config = controller.config;
    final language = Localizations.localeOf(context).languageCode;
    final published = config?.legalPublished ?? false;
    const gap = SizedBox(height: TelalakiSpacing.md);
    return AuthScaffold(
      title: l10n.profileTitle,
      children: [
        TextField(
          key: const Key('name-field'),
          controller: _name,
          textCapitalization: TextCapitalization.words,
          autofillHints: const [AutofillHints.name],
          maxLength: 100,
          decoration: _decoration(l10n.fullNameLabel, 'full_name'),
        ),
        gap,
        InkWell(
          key: const Key('birth-date'),
          onTap: _pickBirthDate,
          child: InputDecorator(
            decoration: _decoration(l10n.dateOfBirthLabel, 'date_of_birth'),
            child: Text(
              _birthDate == null
                  ? ''
                  : DateFormat.yMMMd(language).format(_birthDate!),
            ),
          ),
        ),
        gap,
        DropdownButtonFormField<String?>(
          key: const Key('gender'),
          isExpanded: true,
          initialValue: _gender,
          decoration: _decoration(l10n.genderLabel, 'gender'),
          items: [
            for (final (value, label) in [
              ('FEMALE', l10n.genderFemale),
              ('MALE', l10n.genderMale),
              ('UNDISCLOSED', l10n.genderUndisclosed),
            ])
              DropdownMenuItem(value: value, child: Text(label)),
          ],
          onChanged: (v) => setState(() => _gender = v),
        ),
        gap,
        DropdownButtonFormField<String>(
          key: const Key('city'),
          isExpanded: true,
          initialValue: _cityId,
          decoration: _decoration(l10n.cityLabel, 'city_id'),
          items: [
            for (final city in config?.cities ?? const <City>[])
              DropdownMenuItem(
                value: city.id,
                child: Text(city.name(language)),
              ),
          ],
          onChanged: (v) => setState(() => _cityId = v),
        ),
        gap,
        TextField(
          key: const Key('contact-name-field'),
          controller: _contactName,
          textCapitalization: TextCapitalization.words,
          decoration: _decoration(
            l10n.emergencyNameLabel,
            'emergency_contact_name',
          ),
        ),
        gap,
        TextField(
          key: const Key('contact-phone-field'),
          controller: _contactPhone,
          keyboardType: TextInputType.phone,
          decoration: _decoration(
            l10n.emergencyPhoneLabel,
            'emergency_contact_phone',
          ).copyWith(prefixText: '+251 ', hintText: '9XX XXX XXX'),
        ),
        gap,
        if (!published)
          Text(l10n.legalNotPublished)
        else
          CheckboxListTile(
            key: const Key('terms-checkbox'),
            value: _accepted,
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            title: Text(l10n.termsAgree),
            onChanged: (v) => setState(() => _accepted = v ?? false),
          ),
        ErrorMessage(_error),
        const SizedBox(height: TelalakiSpacing.xl),
        PrimaryButton(
          label: l10n.continueButton,
          busy: _busy,
          onPressed: published && _accepted ? _submit : null,
        ),
      ],
    );
  }
}
