import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import 'l10n/app_localizations.dart';

final _email = RegExp(r'^[^@\s]{1,64}@[^@\s]{1,253}\.[A-Za-z]{2,63}$');

/// CS-05: full name, optional email and acceptance of the current Terms and
/// Privacy Notice (API-030, FR-CUS-01, FR-AUTH-04).
class CustomerProfileScreen extends ConsumerStatefulWidget {
  const CustomerProfileScreen({super.key});

  @override
  ConsumerState<CustomerProfileScreen> createState() =>
      _CustomerProfileScreenState();
}

class _CustomerProfileScreenState extends ConsumerState<CustomerProfileScreen> {
  final _name = TextEditingController();
  final _emailField = TextEditingController();
  bool _accepted = false;
  bool _busy = false;
  String? _nameError;
  String? _emailError;
  String? _error;

  @override
  void dispose() {
    _name.dispose();
    _emailField.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    final l10n = AppLocalizations.of(context);
    final controller = ref.read(authControllerProvider);
    final config = controller.config;
    final name = cleanPersonName(_name.text);
    final email = _emailField.text.trim();
    setState(() {
      _nameError = name == null ? l10n.fullNameInvalid : null;
      _emailError = email.isNotEmpty && !_email.hasMatch(email)
          ? l10n.emailInvalid
          : null;
      _error = null;
    });
    if (name == null || _emailError != null || config == null) return;
    setState(() => _busy = true);
    try {
      await controller.authorized(
        (api, bearer) => api.post(
          '/v1/customer/profile',
          bearer: bearer,
          body: {
            'full_name': name,
            'email': email.isEmpty ? null : email,
            'language': controller.language,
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
      } else if (e.code == 'EMAIL_IN_USE') {
        setState(() => _emailError = l10n.emailInUse);
      } else if (e.code == 'PROFILE_ALREADY_EXISTS') {
        await controller.profileCreated();
      } else {
        setState(() => _error = _fieldOrGeneric(e, l10n));
      }
    } on SessionEndedException {
      // The router returns to phone entry.
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  String _fieldOrGeneric(ApiException e, AppLocalizations l10n) {
    for (final problem in e.errors) {
      if (problem.field.endsWith('full_name')) return l10n.fullNameInvalid;
      if (problem.field.endsWith('email')) return l10n.emailInvalid;
    }
    return authErrorText(AuthLocalizations.of(context), e);
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final published =
        ref.watch(authControllerProvider).config?.legalPublished ?? false;
    return AuthScaffold(
      title: l10n.profileTitle,
      children: [
        TextField(
          key: const Key('name-field'),
          controller: _name,
          autofocus: true,
          textCapitalization: TextCapitalization.words,
          autofillHints: const [AutofillHints.name],
          maxLength: 100,
          decoration: InputDecoration(
            labelText: l10n.fullNameLabel,
            errorText: _nameError,
            border: const OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: TelalakiSpacing.md),
        TextField(
          key: const Key('email-field'),
          controller: _emailField,
          keyboardType: TextInputType.emailAddress,
          autofillHints: const [AutofillHints.email],
          decoration: InputDecoration(
            labelText: l10n.emailLabel,
            errorText: _emailError,
            border: const OutlineInputBorder(),
          ),
        ),
        const SizedBox(height: TelalakiSpacing.md),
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
          label: l10n.startButton,
          busy: _busy,
          onPressed: published && _accepted ? _submit : null,
        ),
      ],
    );
  }
}
