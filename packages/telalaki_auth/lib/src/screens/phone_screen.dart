import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/auth_localizations.dart';
import '../widgets.dart';

/// CS-03 / DS-03: Ethiopian mobile number with a fixed +251 prefix.
class PhoneScreen extends ConsumerStatefulWidget {
  const PhoneScreen({super.key, this.initialPhone});

  /// Pre-fills the number after "Change number".
  final String? initialPhone;

  @override
  ConsumerState<PhoneScreen> createState() => _PhoneScreenState();
}

class _PhoneScreenState extends ConsumerState<PhoneScreen> {
  late final _field = TextEditingController(
    text: widget.initialPhone == null
        ? ''
        : formatEtLocal(widget.initialPhone!),
  );
  bool _busy = false;
  String? _error;

  bool get _valid => normalizeEtMobile(_field.text) != null;

  @override
  void dispose() {
    _field.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (!_valid || _busy) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await ref.read(authControllerProvider).requestCode(_field.text);
    } on Object catch (e) {
      if (mounted) {
        setState(
          () => _error = authErrorText(AuthLocalizations.of(context), e),
        );
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AuthLocalizations.of(context);
    return AuthScaffold(
      title: l10n.phoneTitle,
      children: [
        TextField(
          key: const Key('phone-field'),
          controller: _field,
          autofocus: true,
          keyboardType: TextInputType.phone,
          textInputAction: TextInputAction.done,
          autofillHints: const [AutofillHints.telephoneNumberNational],
          inputFormatters: [
            FilteringTextInputFormatter.allow(RegExp(r'[0-9 ]')),
            _EtPhoneFormatter(),
          ],
          decoration: InputDecoration(
            labelText: l10n.phoneLabel,
            hintText: l10n.phoneHint,
            prefixText: '🇪🇹 +251 ',
            border: const OutlineInputBorder(),
          ),
          onChanged: (_) => setState(() => _error = null),
          onSubmitted: (_) => _submit(),
        ),
        ErrorMessage(_error),
        const SizedBox(height: TelalakiSpacing.md),
        Text(
          l10n.phoneSmsNotice,
          style: Theme.of(context).textTheme.bodyMedium,
        ),
        const SizedBox(height: TelalakiSpacing.xl),
        PrimaryButton(
          label: l10n.continueButton,
          busy: _busy,
          onPressed: _valid ? _submit : null,
        ),
      ],
    );
  }
}

/// Live formatting `9XX XXX XXX`; a leading 0 or 251 is dropped.
class _EtPhoneFormatter extends TextInputFormatter {
  @override
  TextEditingValue formatEditUpdate(
    TextEditingValue oldValue,
    TextEditingValue newValue,
  ) {
    final text = formatEtLocal(newValue.text);
    return TextEditingValue(
      text: text,
      selection: TextSelection.collapsed(offset: text.length),
    );
  }
}
