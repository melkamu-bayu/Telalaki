import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/auth_localizations.dart';
import '../platform.dart';
import '../widgets.dart';

/// CS-04 / DS-04: six-digit SMS code with resend countdown and "Change number".
/// Screenshots are blocked on Android while it is shown (DOC-18).
class CodeScreen extends ConsumerStatefulWidget {
  const CodeScreen({super.key});

  @override
  ConsumerState<CodeScreen> createState() => _CodeScreenState();
}

class _CodeScreenState extends ConsumerState<CodeScreen> {
  final _field = TextEditingController();
  final _focus = FocusNode();
  Timer? _timer;
  int _resendIn = 0;
  bool _busy = false;
  String? _error;
  String? _notice;

  @override
  void initState() {
    super.initState();
    unawaited(SecureScreen.set(enabled: true));
    _startCountdown(
      ref.read(authControllerProvider).challenge?.resendAfter ?? 60,
    );
  }

  @override
  void dispose() {
    unawaited(SecureScreen.set(enabled: false));
    _timer?.cancel();
    _field.dispose();
    _focus.dispose();
    super.dispose();
  }

  void _startCountdown(int seconds) {
    _timer?.cancel();
    setState(() => _resendIn = seconds);
    _timer = Timer.periodic(const Duration(seconds: 1), (timer) {
      if (!mounted) return;
      setState(() => _resendIn = _resendIn > 0 ? _resendIn - 1 : 0);
      if (_resendIn == 0) timer.cancel();
    });
  }

  Future<void> _verify() async {
    if (_field.text.length != 6 || _busy) return;
    setState(() {
      _busy = true;
      _error = null;
      _notice = null;
    });
    try {
      await ref.read(authControllerProvider).verifyCode(_field.text);
    } on Object catch (e) {
      if (!mounted) return;
      _field.clear();
      _focus.requestFocus();
      setState(() => _error = authErrorText(AuthLocalizations.of(context), e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _resend() async {
    setState(() {
      _busy = true;
      _error = null;
      _notice = null;
    });
    final l10n = AuthLocalizations.of(context);
    try {
      final controller = ref.read(authControllerProvider);
      await controller.resendCode();
      if (!mounted) return;
      _field.clear();
      _startCountdown(controller.challenge?.resendAfter ?? 60);
      setState(() => _notice = l10n.codeSentAgain);
    } on ApiException catch (e) {
      if (!mounted) return;
      if (e.code == 'RATE_LIMITED' && e.retryAfter != null) {
        _startCountdown(e.retryAfter!);
      }
      setState(() => _error = authErrorText(l10n, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AuthLocalizations.of(context);
    final controller = ref.watch(authControllerProvider);
    final phone = controller.challenge?.phone ?? '';
    return AuthScaffold(
      title: l10n.codeTitle,
      onBack: controller.changeNumber,
      children: [
        Text(l10n.codeSentTo(displayEtPhone(phone))),
        const SizedBox(height: TelalakiSpacing.xl),
        _CodeBoxes(
          controller: _field,
          focusNode: _focus,
          label: l10n.codeLabel,
          enabled: !_busy,
          onCompleted: _verify,
        ),
        ErrorMessage(_error),
        if (_notice != null)
          Padding(
            padding: const EdgeInsets.only(top: TelalakiSpacing.sm),
            child: Semantics(liveRegion: true, child: Text(_notice!)),
          ),
        const SizedBox(height: TelalakiSpacing.xl),
        if (_busy)
          const Center(child: CircularProgressIndicator())
        else if (_resendIn > 0)
          Text(l10n.codeResendIn(_resendIn), textAlign: TextAlign.center)
        else
          TextButton(onPressed: _resend, child: Text(l10n.codeResend)),
        TextButton(
          onPressed: _busy ? null : controller.changeNumber,
          child: Text(l10n.codeChangeNumber),
        ),
      ],
    );
  }
}

/// Six boxes over one text field, so paste and SMS autofill
/// (`AutofillHints.oneTimeCode`) fill all digits at once.
class _CodeBoxes extends StatelessWidget {
  const _CodeBoxes({
    required this.controller,
    required this.focusNode,
    required this.label,
    required this.enabled,
    required this.onCompleted,
  });

  final TextEditingController controller;
  final FocusNode focusNode;
  final String label;
  final bool enabled;
  final VoidCallback onCompleted;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Stack(
      alignment: Alignment.center,
      children: [
        ListenableBuilder(
          listenable: Listenable.merge([controller, focusNode]),
          builder: (context, _) {
            final text = controller.text;
            return ExcludeSemantics(
              child: Row(
                mainAxisAlignment: MainAxisAlignment.spaceBetween,
                children: [
                  for (var i = 0; i < 6; i++)
                    Container(
                      width: 46,
                      height: 56,
                      alignment: Alignment.center,
                      decoration: BoxDecoration(
                        borderRadius: BorderRadius.circular(8),
                        border: Border.all(
                          width: focusNode.hasFocus && i == text.length ? 2 : 1,
                          color: focusNode.hasFocus && i == text.length
                              ? scheme.primary
                              : scheme.outline,
                        ),
                      ),
                      child: Text(
                        i < text.length ? text[i] : '',
                        style: Theme.of(context).textTheme.headlineSmall,
                      ),
                    ),
                ],
              ),
            );
          },
        ),
        Positioned.fill(
          child: Opacity(
            opacity: 0,
            child: TextField(
              key: const Key('code-field'),
              controller: controller,
              focusNode: focusNode,
              enabled: enabled,
              autofocus: true,
              keyboardType: TextInputType.number,
              autofillHints: const [AutofillHints.oneTimeCode],
              maxLength: 6,
              showCursor: false,
              enableInteractiveSelection: false,
              inputFormatters: [FilteringTextInputFormatter.digitsOnly],
              decoration: InputDecoration(labelText: label, counterText: ''),
              onChanged: (value) {
                if (value.length == 6) onCompleted();
              },
            ),
          ),
        ),
      ],
    );
  }
}
