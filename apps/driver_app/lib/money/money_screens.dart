import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import '../work/work_api.dart';
import '../work/work_screen.dart';
import 'money_api.dart';

String _day(BuildContext context, DateTime d) =>
    DateFormat.yMMMd(Localizations.localeOf(context).languageCode)
        .format(d.toLocal());

String _pct(double? v) => v == null ? '—' : '${(v * 100).round()}%';

String moneyErrorText(BuildContext context, Object error) {
  final l10n = AppLocalizations.of(context);
  if (error is! ApiException) return l10n.errorTryAgain;
  return switch (error.code) {
    ApiException.networkError => AuthLocalizations.of(context).errorOffline,
    'OTP_INVALID' => l10n.codeIncorrect,
    'OTP_EXPIRED' => l10n.codeExpired,
    'PAYOUT_LIMIT_REACHED' => l10n.payoutOncePerDay,
    'PAYOUT_METHOD_REQUIRED' => l10n.payoutNeedsMethod,
    'RATE_LIMITED' => l10n.tooManyUploads,
    'VALIDATION_ERROR' => l10n.checkDetails,
    _ => l10n.errorTryAgain,
  };
}

/// Loads with [load], shows an error with retry, and reloads on pull.
class _Load<T> extends ConsumerStatefulWidget {
  const _Load({super.key, required this.load, required this.builder});

  final Future<T> Function(MoneyApi api) load;
  final Widget Function(
    BuildContext context,
    T data,
    Future<void> Function() reload,
  )
  builder;

  @override
  ConsumerState<_Load<T>> createState() => _LoadState<T>();
}

class _LoadState<T> extends ConsumerState<_Load<T>> {
  T? _data;
  Object? _error;

  @override
  void initState() {
    super.initState();
    _reload();
  }

  Future<void> _reload() async {
    try {
      final d = await widget.load(ref.read(moneyApiProvider));
      if (mounted) {
        setState(() {
          _data = d;
          _error = null;
        });
      }
    } on Object catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  @override
  Widget build(BuildContext context) {
    final data = _data;
    if (data != null) {
      return RefreshIndicator(
        onRefresh: _reload,
        child: widget.builder(context, data, _reload),
      );
    }
    if (_error != null) {
      return Center(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ErrorMessage(moneyErrorText(context, _error!)),
            TextButton(
              onPressed: () {
                setState(() => _error = null);
                _reload();
              },
              child: Text(AppLocalizations.of(context).retry),
            ),
          ],
        ),
      );
    }
    return const Center(child: CircularProgressIndicator());
  }
}

class _Row extends StatelessWidget {
  const _Row(this.label, this.value, {this.bold = false, this.valueKey});

  final String label, value;
  final bool bold;
  final Key? valueKey;

  @override
  Widget build(BuildContext context) {
    final style = bold ? Theme.of(context).textTheme.titleMedium : null;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 2),
      child: Row(
        children: [
          Expanded(child: Text(label, style: style)),
          Text(value, key: valueKey, style: style),
        ],
      ),
    );
  }
}

/// The approved driver's account menu (DS-23…DS-27).
class AccountMenu extends StatelessWidget {
  const AccountMenu({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    void open(Widget screen) =>
        Navigator.of(context)
            .push(MaterialPageRoute<void>(builder: (_) => screen));
    return Column(
      children: [
        for (final (key, icon, label, screen) in [
          (
            'menu-earnings',
            Icons.payments_outlined,
            l10n.earningsTitle,
            const EarningsScreen(),
          ),
          (
            'menu-wallet',
            Icons.account_balance_wallet_outlined,
            l10n.walletTitle,
            const WalletScreen(),
          ),
          (
            'menu-payouts',
            Icons.account_balance_outlined,
            l10n.payoutsTitle,
            const PayoutsScreen(),
          ),
          ('menu-jobs', Icons.history, l10n.jobsTitle, const JobsScreen()),
          (
            'menu-performance',
            Icons.star_outline,
            l10n.performanceTitle,
            const PerformanceScreen(),
          ),
        ])
          ListTile(
            key: Key(key),
            contentPadding: EdgeInsets.zero,
            leading: Icon(icon),
            title: Text(label),
            trailing: const Icon(Icons.chevron_right),
            onTap: () => open(screen),
          ),
      ],
    );
  }
}

/// DS-23 (FR-DRV-17).
class EarningsScreen extends StatefulWidget {
  const EarningsScreen({super.key});

  @override
  State<EarningsScreen> createState() => _EarningsState();
}

class _EarningsState extends State<EarningsScreen> {
  String _period = 'today';
  DateTimeRange? _range;

  Future<void> _pickRange() async {
    final now = DateTime.now();
    final r = await showDateRangePicker(
      context: context,
      firstDate: now.subtract(const Duration(days: 366)),
      lastDate: now,
      initialDateRange: _range,
    );
    if (r != null) {
      setState(() {
        _range = r;
        _period = 'custom';
      });
    }
  }

  void _breakdown(TripEarning t) {
    final l10n = AppLocalizations.of(context);
    showModalBottomSheet<void>(
      context: context,
      builder: (context) => SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(t.reference, style: Theme.of(context).textTheme.titleMedium),
              Text(_day(context, t.completedAt)),
              const Divider(),
              _Row(l10n.fare, formatEtb(t.fare)),
              _Row(l10n.commission, '− ${formatEtb(t.commission)}'),
              if (t.promo != 0)
                _Row(l10n.promoCompensation, formatEtb(t.promo)),
              if (t.adjustments != 0)
                _Row(l10n.adjustments, formatEtb(t.adjustments)),
              _Row(l10n.net, formatEtb(t.net), bold: true),
              if (t.paymentMethod == 'CASH') ...[
                const SizedBox(height: TelalakiSpacing.sm),
                Text(l10n.cashTripNote),
              ],
            ],
          ),
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.earningsTitle)),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.all(TelalakiSpacing.sm),
            child: SegmentedButton<String>(
              segments: [
                ButtonSegment(value: 'today', label: Text(l10n.periodToday)),
                ButtonSegment(value: 'week', label: Text(l10n.periodWeek)),
                ButtonSegment(value: 'custom', label: Text(l10n.periodCustom)),
              ],
              selected: {_period},
              onSelectionChanged: (s) {
                if (s.first == 'custom') {
                  _pickRange();
                } else {
                  setState(() => _period = s.first);
                }
              },
            ),
          ),
          Expanded(
            child: _Load<Earnings>(
              key: ValueKey('$_period ${_range?.start} ${_range?.end}'),
              load: (api) =>
                  api.earnings(_period, from: _range?.start, to: _range?.end),
              builder: (context, e, _) => ListView(
                padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
                children: [
                  Text(
                    '${_day(context, e.from)} – ${_day(context, e.to)} · ${l10n.tripsCount(e.trips)}',
                  ),
                  const SizedBox(height: TelalakiSpacing.sm),
                  _Row(l10n.grossFares, formatEtb(e.gross)),
                  _Row(l10n.commission, '− ${formatEtb(e.commission)}'),
                  _Row(l10n.promoCompensation, formatEtb(e.promo)),
                  _Row(l10n.adjustments, formatEtb(e.adjustments)),
                  _Row(
                    l10n.net,
                    formatEtb(e.net),
                    bold: true,
                    valueKey: const Key('earnings-net'),
                  ),
                  _Row(l10n.cashCollected, formatEtb(e.cash)),
                  const SizedBox(height: TelalakiSpacing.sm),
                  Text(
                    l10n.commissionExplained,
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const Divider(),
                  if (e.items.isEmpty) Text(l10n.noEarnings),
                  for (final t in e.items)
                    ListTile(
                      contentPadding: EdgeInsets.zero,
                      title: Text(t.reference),
                      subtitle: Text(_day(context, t.completedAt)),
                      trailing: Text(formatEtb(t.net)),
                      onTap: () => _breakdown(t),
                    ),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// DS-24 (FR-DRV-18).
class WalletScreen extends StatelessWidget {
  const WalletScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.walletTitle)),
      body: _Load<Wallet>(
        load: (api) => api.wallet(),
        builder: (context, w, _) {
          final owed = w.balance >= 0;
          return ListView(
            padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
            children: [
              Text(
                formatEtb(w.balance),
                key: const Key('wallet-balance'),
                style: Theme.of(context).textTheme.headlineMedium?.copyWith(
                  color: owed ? TelalakiColors.success : TelalakiColors.error,
                ),
              ),
              Text(owed ? l10n.walletOwedToYou : l10n.walletYouOwe),
              if (w.state != 'OK')
                Padding(
                  padding: const EdgeInsets.only(top: TelalakiSpacing.sm),
                  child: ErrorMessage(
                    w.state == 'BLOCKED'
                        ? l10n.walletBlocked
                        : l10n.walletWarning,
                  ),
                ),
              const SizedBox(height: TelalakiSpacing.sm),
              _Row(l10n.warningLimit, formatEtb(w.warningLimit)),
              _Row(l10n.blockingLimit, formatEtb(w.blockingLimit)),
              const SizedBox(height: TelalakiSpacing.md),
              OutlinedButton(
                key: const Key('top-up'),
                onPressed: null,
                child: Text(l10n.topUpUnavailable),
              ),
              const Divider(),
              Text(
                l10n.statement,
                style: Theme.of(context).textTheme.titleSmall,
              ),
              const _Statement(),
            ],
          );
        },
      ),
    );
  }
}

class _Statement extends ConsumerStatefulWidget {
  const _Statement();

  @override
  ConsumerState<_Statement> createState() => _StatementState();
}

class _StatementState extends ConsumerState<_Statement> {
  final _items = <WalletEntry>[];
  String? _next;
  bool _loading = false;
  bool _started = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _more();
  }

  Future<void> _more() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final page = await ref.read(moneyApiProvider).entries(cursor: _next);
      if (!mounted) return;
      setState(() {
        _items.addAll(page.items);
        _next = page.next;
        _started = true;
      });
    } on Object catch (e) {
      if (mounted) setState(() => _error = moneyErrorText(context, e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Column(
      children: [
        if (_started && _items.isEmpty) Text(l10n.noEntries),
        for (final e in _items)
          ListTile(
            contentPadding: EdgeInsets.zero,
            title: Text(e.description),
            subtitle: Text(_day(context, e.at)),
            trailing: Text(
              '${e.amount > 0 ? '+' : ''}${formatEtb(e.amount)}',
              style: TextStyle(
                color: e.amount >= 0
                    ? TelalakiColors.success
                    : TelalakiColors.error,
              ),
            ),
          ),
        if (_error != null) ErrorMessage(_error!),
        if (_loading)
          const Padding(
            padding: EdgeInsets.all(8),
            child: CircularProgressIndicator(),
          )
        else if (_next != null || _error != null)
          TextButton(onPressed: _more, child: Text(l10n.loadMore)),
      ],
    );
  }
}

String _methodLabel(AppLocalizations l10n, String type) => switch (type) {
  'BANK_ACCOUNT' => l10n.methodBank,
  'TELEBIRR' => 'telebirr',
  'CBE_BIRR' => 'CBE Birr',
  'MPESA' => 'M-PESA',
  _ => type,
};

String _payoutStatus(AppLocalizations l10n, String s) => switch (s) {
  'PENDING' => l10n.payoutRequested,
  'PROCESSING' => l10n.payoutProcessing,
  'SUCCEEDED' => l10n.payoutPaid,
  'FAILED' => l10n.payoutFailed,
  'CANCELLED' => l10n.payoutCancelled,
  _ => s,
};

String _whyNot(AppLocalizations l10n, Payouts p) => switch (p.reason) {
  'PAYOUT_METHOD_REQUIRED' => l10n.payoutNeedsMethod,
  'PAYOUT_METHOD_COOLING' => l10n.payoutCooling,
  'PAYOUT_LIMIT_REACHED' => l10n.payoutOncePerDay,
  'BELOW_MINIMUM' => l10n.payoutBelowMinimum(formatEtb(p.minimum)),
  _ => l10n.errorTryAgain,
};

/// DS-25 (FR-DRV-18/19).
class PayoutsScreen extends ConsumerStatefulWidget {
  const PayoutsScreen({super.key});

  @override
  ConsumerState<PayoutsScreen> createState() => _PayoutsState();
}

class _PayoutsState extends ConsumerState<PayoutsScreen> {
  int _version = 0;
  bool _busy = false;
  String? _error;
  String? _key;

  void _refresh() => setState(() => _version++);

  Future<void> _request(Payouts p) async {
    final l10n = AppLocalizations.of(context);
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        content: Text(l10n.payoutConfirm(formatEtb(p.payable))),
        actions: [
          TextButton(
            onPressed: () => Navigator.pop(context, false),
            child: Text(l10n.back),
          ),
          TextButton(
            key: const Key('confirm-payout'),
            onPressed: () => Navigator.pop(context, true),
            child: Text(l10n.requestPayout),
          ),
        ],
      ),
    );
    if (ok != true) return;
    setState(() {
      _busy = true;
      _error = null;
    });
    _key ??= newUuid();
    try {
      await ref.read(moneyApiProvider).requestPayout(_key!);
      _key = null;
      _refresh();
    } on Object catch (e) {
      if (mounted) setState(() => _error = moneyErrorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _remove(PayoutMethod m) async {
    try {
      await ref.read(moneyApiProvider).removeMethod(m.id);
      _refresh();
    } on Object catch (e) {
      if (mounted) setState(() => _error = moneyErrorText(context, e));
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.payoutsTitle)),
      body: _Load<(Payouts, List<PayoutMethod>)>(
        key: ValueKey(_version),
        load: (api) async => (await api.payouts(), await api.methods()),
        builder: (context, data, _) {
          final (p, methods) = data;
          return ListView(
            padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
            children: [
              _Row(
                l10n.payable,
                formatEtb(p.payable),
                bold: true,
                valueKey: const Key('payable'),
              ),
              if (p.held > 0) _Row(l10n.heldAmount, formatEtb(p.held)),
              _Row(l10n.minimumPayout, formatEtb(p.minimum)),
              if (!p.canRequest)
                Padding(
                  padding: const EdgeInsets.only(top: TelalakiSpacing.sm),
                  child: Text(
                    _whyNot(l10n, p),
                    key: const Key('payout-why-not'),
                  ),
                ),
              if (_error != null) ErrorMessage(_error!),
              const SizedBox(height: TelalakiSpacing.sm),
              PrimaryButton(
                key: const Key('request-payout'),
                label: l10n.requestPayout,
                busy: _busy,
                onPressed: p.canRequest ? () => _request(p) : null,
              ),
              const Divider(height: TelalakiSpacing.xl),
              Text(
                l10n.payoutMethods,
                style: Theme.of(context).textTheme.titleSmall,
              ),
              for (final m in methods)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(
                    '${_methodLabel(l10n, m.type)}${m.bankCode == null ? '' : ' · ${m.bankCode}'} · ••${m.last4}',
                  ),
                  subtitle: Text(
                    [
                      m.accountName,
                      if (m.isDefault) l10n.defaultMethod,
                      if (m.cooling)
                        l10n.usableFrom(_day(context, m.usableFrom)),
                    ].join(' · '),
                  ),
                  trailing: IconButton(
                    tooltip: l10n.remove,
                    icon: const Icon(Icons.delete_outline),
                    onPressed: () => _remove(m),
                  ),
                ),
              OutlinedButton.icon(
                key: const Key('add-method'),
                onPressed: () async {
                  final added = await Navigator.of(context).push<bool>(
                    MaterialPageRoute(
                      builder: (_) => const AddPayoutMethodScreen(),
                    ),
                  );
                  if (added == true) _refresh();
                },
                icon: const Icon(Icons.add),
                label: Text(l10n.addMethod),
              ),
              const Divider(height: TelalakiSpacing.xl),
              Text(
                l10n.payoutHistory,
                style: Theme.of(context).textTheme.titleSmall,
              ),
              if (p.items.isEmpty) Text(l10n.noPayouts),
              for (final x in p.items)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  title: Text(
                    '${formatEtb(x.amount)} · ${_payoutStatus(l10n, x.status)}',
                  ),
                  subtitle: Text(
                    [
                      _day(context, x.at),
                      '${_methodLabel(l10n, x.method.type)} ••${x.method.last4}',
                      if (x.reference != null) x.reference!,
                      if (x.failure != null) x.failure!,
                    ].join(' · '),
                  ),
                ),
            ],
          );
        },
      ),
    );
  }
}

/// Adds a payout method; the driver confirms with a code sent by SMS.
class AddPayoutMethodScreen extends ConsumerStatefulWidget {
  const AddPayoutMethodScreen({super.key});

  @override
  ConsumerState<AddPayoutMethodScreen> createState() => _AddMethodState();
}

class _AddMethodState extends ConsumerState<AddPayoutMethodScreen> {
  String _type = 'TELEBIRR';
  final _bank = TextEditingController();
  final _name = TextEditingController();
  final _number = TextEditingController();
  final _code = TextEditingController();
  bool _default = true;
  String? _challenge;
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    for (final c in [_bank, _name, _number, _code]) {
      c.dispose();
    }
    super.dispose();
  }

  bool get _detailsOk =>
      _name.text.trim().length >= 2 &&
      RegExp(r'^[0-9+ ]{6,24}$').hasMatch(_number.text.trim()) &&
      (_type != 'BANK_ACCOUNT' ||
          RegExp(r'^[A-Z0-9_]{2,20}$').hasMatch(_bank.text.trim()));

  Future<void> _run(Future<void> Function() f) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      await f();
    } on Object catch (e) {
      if (mounted) setState(() => _error = moneyErrorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final api = ref.read(moneyApiProvider);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.addMethod)),
      body: ListView(
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        children: [
          DropdownButtonFormField<String>(
            key: const Key('method-type'),
            initialValue: _type,
            decoration: InputDecoration(labelText: l10n.methodType),
            items: [
              for (final t in ['TELEBIRR', 'CBE_BIRR', 'MPESA', 'BANK_ACCOUNT'])
                DropdownMenuItem(value: t, child: Text(_methodLabel(l10n, t))),
            ],
            onChanged: _challenge != null
                ? null
                : (v) => setState(() => _type = v!),
          ),
          if (_type == 'BANK_ACCOUNT')
            TextField(
              key: const Key('bank-code'),
              controller: _bank,
              enabled: _challenge == null,
              textCapitalization: TextCapitalization.characters,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(
                labelText: l10n.bankCode,
                helperText: l10n.bankCodeHelp,
              ),
            ),
          TextField(
            key: const Key('account-name'),
            controller: _name,
            enabled: _challenge == null,
            maxLength: 120,
            onChanged: (_) => setState(() {}),
            decoration: InputDecoration(labelText: l10n.accountName),
          ),
          TextField(
            key: const Key('account-number'),
            controller: _number,
            enabled: _challenge == null,
            keyboardType: TextInputType.number,
            maxLength: 24,
            onChanged: (_) => setState(() {}),
            decoration: InputDecoration(
              labelText: _type == 'BANK_ACCOUNT'
                  ? l10n.accountNumber
                  : l10n.walletPhone,
            ),
          ),
          SwitchListTile(
            contentPadding: EdgeInsets.zero,
            value: _default,
            onChanged: (v) => setState(() => _default = v),
            title: Text(l10n.makeDefault),
          ),
          Text(
            l10n.coolingNotice,
            style: Theme.of(context).textTheme.bodySmall,
          ),
          const SizedBox(height: TelalakiSpacing.md),
          if (_challenge == null)
            PrimaryButton(
              key: const Key('send-method-code'),
              label: l10n.sendCode,
              busy: _busy,
              onPressed: _detailsOk
                  ? () => _run(() async {
                      final id = await api.methodCode();
                      setState(() => _challenge = id);
                    })
                  : null,
            )
          else ...[
            TextField(
              key: const Key('method-code'),
              controller: _code,
              keyboardType: TextInputType.number,
              maxLength: 6,
              onChanged: (_) => setState(() {}),
              decoration: InputDecoration(labelText: l10n.smsCode),
            ),
            PrimaryButton(
              key: const Key('save-method'),
              label: l10n.saveMethod,
              busy: _busy,
              onPressed: RegExp(r'^\d{6}$').hasMatch(_code.text.trim())
                  ? () => _run(() async {
                      await api.addMethod(
                        challengeId: _challenge!,
                        code: _code.text.trim(),
                        type: _type,
                        bankCode: _type == 'BANK_ACCOUNT'
                            ? _bank.text.trim()
                            : null,
                        accountName: _name.text.trim(),
                        accountNumber: _number.text.replaceAll(' ', ''),
                        makeDefault: _default,
                      );
                      if (context.mounted) Navigator.of(context).pop(true);
                    })
                  : null,
            ),
          ],
          if (_error != null) ErrorMessage(_error!),
        ],
      ),
    );
  }
}

String _outcomeLabel(AppLocalizations l10n, String o) => switch (o) {
  'IN_PROGRESS' => l10n.outcomeInProgress,
  'COMPLETED' => l10n.jobCompleted,
  'DRIVER_CANCELLED' => l10n.outcomeYouCancelled,
  'REASSIGNED' => l10n.outcomeReassigned,
  'TRIP_CANCELLED' => l10n.jobCancelled,
  _ => o,
};

/// Jobs taken, newest first (API-078).
class JobsScreen extends ConsumerStatefulWidget {
  const JobsScreen({super.key});

  @override
  ConsumerState<JobsScreen> createState() => _JobsState();
}

class _JobsState extends ConsumerState<JobsScreen> {
  String? _outcome;
  final _items = <JobSummary>[];
  String? _next;
  bool _loading = false;
  String? _error;

  @override
  void initState() {
    super.initState();
    _load(reset: true);
  }

  Future<void> _load({bool reset = false}) async {
    setState(() {
      _loading = true;
      _error = null;
      if (reset) {
        _items.clear();
        _next = null;
      }
    });
    try {
      final page = await ref
          .read(moneyApiProvider)
          .jobs(outcome: _outcome, cursor: _next);
      if (!mounted) return;
      setState(() {
        _items.addAll(page.items);
        _next = page.next;
      });
    } on Object catch (e) {
      if (mounted) setState(() => _error = moneyErrorText(context, e));
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.jobsTitle)),
      body: ListView(
        padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
        children: [
          Wrap(
            spacing: TelalakiSpacing.sm,
            children: [
              for (final (value, label) in [
                (null, l10n.filterAll),
                ('completed', l10n.jobCompleted),
                ('cancelled', l10n.jobCancelled),
              ])
                ChoiceChip(
                  label: Text(label),
                  selected: _outcome == value,
                  onSelected: (_) {
                    _outcome = value;
                    _load(reset: true);
                  },
                ),
            ],
          ),
          if (!_loading && _items.isEmpty && _error == null) Text(l10n.noJobs),
          for (final j in _items)
            ListTile(
              contentPadding: EdgeInsets.zero,
              title: Text('${j.pickupArea} → ${j.dropoffArea}'),
              subtitle: Text(
                '${j.reference} · ${_day(context, j.assignedAt)} · ${_outcomeLabel(l10n, j.outcome)}',
              ),
              trailing: j.earning == null ? null : Text(formatEtb(j.earning!)),
            ),
          if (_error != null) ErrorMessage(_error!),
          if (_loading)
            const Center(child: CircularProgressIndicator())
          else if (_next != null)
            TextButton(onPressed: _load, child: Text(l10n.loadMore)),
        ],
      ),
    );
  }
}

/// DS-27 (FR-DRV-20); customer identities behind ratings stay hidden.
class PerformanceScreen extends StatelessWidget {
  const PerformanceScreen({super.key});

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(l10n.performanceTitle)),
      body: _Load<Performance>(
        load: (api) => api.performance(),
        builder: (context, p, _) => ListView(
          padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
          children: [
            _Row(
              l10n.ratingLast50,
              p.ratingLast50 == null
                  ? '—'
                  : '★ ${p.ratingLast50!.toStringAsFixed(2)}',
              bold: true,
            ),
            _Row(l10n.ratingsCount, '${p.ratingCount}'),
            const Divider(),
            Text(
              l10n.lastDays(p.days),
              style: Theme.of(context).textTheme.titleSmall,
            ),
            _Row(l10n.acceptanceRate, _pct(p.acceptance)),
            _Row(l10n.completionRate, _pct(p.completion)),
            _Row(l10n.cancellationRate, _pct(p.cancellation)),
            _Row(l10n.tripsCompleted, '${p.completed}'),
            if (p.flags.isNotEmpty) ...[
              const SizedBox(height: TelalakiSpacing.md),
              for (final f in p.flags) ErrorMessage(_flag(l10n, f)),
            ],
            const SizedBox(height: TelalakiSpacing.md),
            Text(
              l10n.performanceExplained,
              style: Theme.of(context).textTheme.bodySmall,
            ),
          ],
        ),
      ),
    );
  }
}

String _flag(AppLocalizations l10n, String f) => switch (f) {
  'RATING_REVIEW' => l10n.flagRatingReview,
  'RATING_WARNING' => l10n.flagRatingWarning,
  'CANCELLATION_FLAG' => l10n.flagCancellationReview,
  'CANCELLATION_WARNING' => l10n.flagCancellationWarning,
  _ => f,
};
