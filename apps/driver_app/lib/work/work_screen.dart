import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_core/telalaki_core.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import '../l10n/app_localizations.dart';
import 'job_screen.dart';
import 'location.dart';
import 'outbox.dart';
import 'work_api.dart';

/// How often the app reports its position and looks for offers while online.
/// The location upload is also the heartbeat that keeps the driver matchable.
const workTick = Duration(seconds: 10);

String formatEtb(int santim) {
  final birr = santim ~/ 100;
  final cents = (santim % 100).toString().padLeft(2, '0');
  final digits = birr.toString().replaceAllMapped(
    RegExp(r'\B(?=(\d{3})+(?!\d))'),
    (_) => ',',
  );
  return '$digits.$cents ETB';
}

String formatKm(int metres) => '${(metres / 1000).toStringAsFixed(1)} km';

/// Localised text for an error from the work and job calls.
String workErrorText(BuildContext context, Object error) {
  final l10n = AppLocalizations.of(context);
  if (error is FixException) {
    return switch (error.failure) {
      FixFailure.serviceOff => l10n.gpsOff,
      FixFailure.denied => l10n.gpsDenied,
      FixFailure.unavailable => l10n.gpsUnavailable,
    };
  }
  if (error is! ApiException) return l10n.errorTryAgain;
  final extra = error.extra;
  return switch (error.code) {
    ApiException.networkError => AuthLocalizations.of(context).errorOffline,
    'OFFER_NO_LONGER_AVAILABLE' => l10n.offerGone,
    'GEOFENCE_VIOLATION' => l10n.notAtStop(
      (extra['distance_m'] as num?)?.round() ?? 0,
      (extra['limit_m'] as num?)?.round() ?? 0,
    ),
    'DELIVERY_CODE_INVALID' =>
      (extra['attempts_left'] as num? ?? 0) > 0
          ? l10n.codeWrong((extra['attempts_left']! as num).toInt())
          : l10n.codeLocked,
    'PHOTO_REQUIRED' => l10n.photoNeeded,
    'NO_SHOW_TOO_EARLY' => l10n.noShowTooEarly(
      (((extra['seconds_left'] as num?) ?? 60) / 60).ceil(),
    ),
    'CALLS_REQUIRED' => l10n.callsRequired,
    'INVALID_STATE_TRANSITION' => l10n.jobChanged,
    'UNSUPPORTED_FILE_TYPE' || 'FILE_REJECTED' => l10n.fileRejected,
    'RATE_LIMITED' => l10n.tooManyUploads,
    _ => l10n.errorTryAgain,
  };
}

String _ineligible(AppLocalizations l10n, String code) => switch (code) {
  'DRIVER_NOT_ACTIVE' => l10n.notEligibleNotActive,
  'PROFILE_REQUIRED' => l10n.notEligibleProfile,
  'NO_ACTIVE_VEHICLE' || 'VEHICLE_NOT_APPROVED' => l10n.notEligibleVehicle,
  'DRIVER_DOCUMENT_EXPIRED' => l10n.notEligibleDriverDocs,
  'VEHICLE_DOCUMENT_EXPIRED' => l10n.notEligibleVehicleDocs,
  'WALLET_BLOCKED' => l10n.notEligibleWallet,
  _ => code,
};

/// DS-13/14: go online, report the position, take offers (DS-15).
class WorkScreen extends ConsumerStatefulWidget {
  const WorkScreen({super.key});

  @override
  ConsumerState<WorkScreen> createState() => _WorkScreenState();
}

class _WorkScreenState extends ConsumerState<WorkScreen>
    with WidgetsBindingObserver {
  bool _online = false;
  bool _busy = false;
  bool _onJob = false;
  bool _ticking = false;
  String? _error;
  String? _gpsProblem;
  String? _notice;
  List<String> _reasons = const [];
  Offer? _offer;
  Timer? _timer;
  Timer? _clock;

  // Read once: ref cannot be used in dispose.
  late final WorkApi _api = ref.read(workApiProvider);
  late final LocationReporter _location = ref.read(locationReporterProvider);

  /// Last tap on this screen; with [LocationReporter.lastMovedAt] it decides
  /// the auto-offline prompt (DOC-12 §7).
  late final DateTime Function() _now = ref.read(clockProvider);
  late DateTime _touchedAt = _now();
  DateTime? _idleAskedAt;

  TrackingNotice _trackingNotice(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    return TrackingNotice(l10n.trackingNoticeTitle, l10n.trackingNoticeText);
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed && _online && mounted) {
      unawaited(_location.restartIfFailed(_trackingNotice(context)));
    }
  }

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    // A job left open (app restarted) comes first.
    WidgetsBinding.instance.addPostFrameCallback((_) => _resumeJob());
    _location.problem.addListener(_onProblem);
  }

  void _onProblem() {
    final p = _location.problem.value;
    if (mounted) {
      setState(
        () => _gpsProblem = p == null ? null : workErrorText(context, p),
      );
    }
  }

  /// DOC-12 §10: explained before the first time online; kept on the device.
  Future<bool> _consent() async {
    final store = ref.read(authControllerProvider).store;
    if (await store.readSetting('location_consent') == 'v1') return true;
    if (!mounted) return false;
    final l10n = AppLocalizations.of(context);
    final ok = await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (context) => AlertDialog(
        title: Text(l10n.locationConsentTitle),
        content: SingleChildScrollView(child: Text(l10n.locationConsentBody)),
        actions: [
          TextButton(
            onPressed: () => Navigator.of(context).pop(false),
            child: Text(l10n.notNow),
          ),
          TextButton(
            key: const Key('location-consent'),
            onPressed: () => Navigator.of(context).pop(true),
            child: Text(l10n.agreeAndGoOnline),
          ),
        ],
      ),
    );
    if (ok != true) return false;
    await store.writeSetting('location_consent', 'v1');
    // The ongoing "you are online" notification; refusing does not block work,
    // the screen text below the switch says the same.
    final shown = await ref.read(notificationPermissionProvider).request();
    if (!shown && mounted) {
      setState(() => _notice = AppLocalizations.of(context).notificationsOff);
    }
    return true;
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    _timer?.cancel();
    _clock?.cancel();
    _location.problem.removeListener(_onProblem);
    unawaited(_location.stop());
    // Leaving the screen stops the heartbeat, so stop being offered jobs too.
    if (_online) unawaited(_api.setOnline(false).then((_) {}, onError: (_) {}));
    super.dispose();
  }

  Future<void> _resumeJob() async {
    try {
      final job = await _api.activeJob();
      if (job != null && mounted) await _openJob(job);
    } on Object catch (e) {
      if (mounted) setState(() => _error = workErrorText(context, e));
    }
  }

  Future<void> _openJob(Job job) async {
    _onJob = true;
    setState(() => _offer = null);
    await Navigator.of(context)
        .push(MaterialPageRoute<void>(builder: (_) => JobScreen(job: job)));
    _onJob = false;
    if (mounted && _online) unawaited(_tick());
  }

  Future<void> _toggle(bool online) async {
    setState(() {
      _busy = true;
      _error = null;
      _reasons = const [];
    });
    try {
      if (online) {
        if (!await _consent()) return;
        if (!mounted) return;
        final fixes = ref.read(fixSourceProvider);
        await fixes.ensurePermission();
        // Start the location service now, while the tap keeps the app in the foreground:
        // Android 14+ refuses it once the screen is off or the app is in the background,
        // and the server call below can take seconds.
        // No wait for a first fix: indoors with the screen off it can take longer than
        // any sensible limit (Samsung A54: a 15 s wait failed, so the driver could not go
        // online). Dispatch offers jobs only to drivers with a fresh position (DOC-15 §6),
        // and a lasting GPS problem is shown on this screen.
        if (!mounted) return;
        _location.prepare(_trackingNotice(context));
      }
      final bool now;
      try {
        now = await _api.setOnline(online);
      } on Object {
        if (online) await _location.stop();
        rethrow;
      }
      setState(() => _online = now);
      _timer?.cancel();
      _clock?.cancel();
      if (now) {
        _touchedAt = _now();
        _idleAskedAt = null;
        if (!mounted) return;
        _location.start(_trackingNotice(context));
        _timer = Timer.periodic(workTick, (_) => _tick());
        _clock = Timer.periodic(const Duration(seconds: 1), (_) {
          if (_offer != null && mounted) setState(() {});
        });
        await _tick();
      } else {
        await _location.stop();
        setState(() {
          _offer = null;
          _gpsProblem = null;
          _idleAskedAt = null;
        });
      }
    } on ApiException catch (e) {
      if (!mounted) return;
      setState(() {
        if (e.code == 'DRIVER_NOT_ELIGIBLE') {
          _reasons = [for (final p in e.errors) p.code];
        } else {
          _error = workErrorText(context, e);
        }
      });
    } on Object catch (e) {
      if (mounted) setState(() => _error = workErrorText(context, e));
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  /// Heartbeat: send the position, then look for a job or an offer.
  Future<void> _tick() async {
    if (_ticking || _onJob || !_online) return;
    if (_idle()) return;
    _ticking = true;
    try {
      // Steps saved offline (also before an app restart) go first.
      await ref.read(outboxProvider).sync();
      final job = await _api.activeJob();
      if (!mounted) return;
      if (job != null) {
        unawaited(_openJob(job));
        return;
      }
      final offer = await _api.currentOffer();
      if (mounted) setState(() => _offer = offer);
    } on Object catch (e) {
      if (mounted) setState(() => _error = workErrorText(context, e));
    } finally {
      _ticking = false;
    }
  }

  /// Auto-offline after 30 min without movement or a tap: asked first, and
  /// offline 2 min after an unanswered question (DOC-12 §7, [BASELINE]).
  static const idleAfter = Duration(minutes: 30);
  static const idleAnswer = Duration(minutes: 2);

  bool _idle() {
    final now = _now();
    final moved = _location.lastMovedAt ?? _touchedAt;
    final last = moved.isAfter(_touchedAt) ? moved : _touchedAt;
    if (now.difference(last) < idleAfter) {
      if (_idleAskedAt != null) setState(() => _idleAskedAt = null);
      return false;
    }
    final asked = _idleAskedAt;
    if (asked == null) {
      setState(() => _idleAskedAt = now);
    } else if (now.difference(asked) >= idleAnswer) {
      unawaited(
        _toggle(false).then((_) {
          if (mounted) {
            setState(() => _error = AppLocalizations.of(context).wentOffline);
          }
        }),
      );
      return true;
    }
    return false;
  }

  void _stillHere() => setState(() {
    _touchedAt = _now();
    _idleAskedAt = null;
  });

  Future<void> _accept(Offer offer) async {
    setState(() {
      _busy = true;
      _error = null;
    });
    try {
      final job = await _api.accept(offer.id, newUuid());
      if (mounted) await _openJob(job);
    } on Object catch (e) {
      if (mounted) {
        setState(() {
          _offer = null;
          _error = workErrorText(context, e);
        });
      }
    } finally {
      if (mounted) setState(() => _busy = false);
    }
  }

  Future<void> _decline(Offer offer) async {
    final l10n = AppLocalizations.of(context);
    final reason = await showModalBottomSheet<String>(
      context: context,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(title: Text(l10n.declineWhy)),
            for (final (code, label) in [
              ('TOO_FAR', l10n.declineTooFar),
              ('GOODS_UNSUITABLE', l10n.declineGoods),
              ('BUSY', l10n.declineBusy),
              ('LOW_FARE', l10n.declineLowFare),
              ('OTHER', l10n.reasonOther),
            ])
              ListTile(
                key: Key('decline-$code'),
                title: Text(label),
                onTap: () => Navigator.of(context).pop(code),
              ),
          ],
        ),
      ),
    );
    if (reason == null || !mounted) return;
    setState(() => _offer = null);
    try {
      await _api.decline(offer.id, reason);
    } on ApiException catch (e) {
      // The offer may have expired meanwhile: nothing to decline.
      if (e.code != 'OFFER_NO_LONGER_AVAILABLE' && mounted) {
        setState(() => _error = workErrorText(context, e));
      }
    }
  }

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final offer = _offer;
    final left = offer?.expiresAt.difference(DateTime.now()).inSeconds;
    return Scaffold(
      appBar: AppBar(title: Text(l10n.workTitle)),
      body: Listener(
        onPointerDown: (_) => _touchedAt = _now(),
        child: ListView(
          padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
          children: [
            if (_idleAskedAt != null)
              Card(
                key: const Key('idle-prompt'),
                child: ListTile(
                  title: Text(AppLocalizations.of(context).stillWorking),
                  trailing: TextButton(
                    key: const Key('still-here'),
                    onPressed: _stillHere,
                    child: Text(AppLocalizations.of(context).stillHere),
                  ),
                ),
              ),
            Card(
              child: SwitchListTile(
                key: const Key('online'),
                value: _online,
                onChanged: _busy ? null : _toggle,
                title: Text(_online ? l10n.youAreOnline : l10n.youAreOffline),
                subtitle: Text(_online ? l10n.onlineHelp : l10n.offlineHelp),
              ),
            ),
            if (_online) ...[
              const SizedBox(height: TelalakiSpacing.sm),
              Text(l10n.trackingWhileOnline, style: text.bodySmall),
            ],
            if (_notice != null) Text(_notice!, key: const Key('work-notice')),
            if (_gpsProblem != null) ErrorMessage(_gpsProblem!),
            if (_reasons.isNotEmpty) ...[
              const SizedBox(height: TelalakiSpacing.md),
              Text(l10n.cannotGoOnline, style: text.titleSmall),
              for (final r in _reasons)
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.block, color: TelalakiColors.error),
                  title: Text(_ineligible(l10n, r)),
                ),
            ],
            if (_error != null) ErrorMessage(_error!),
            const SizedBox(height: TelalakiSpacing.lg),
            if (offer != null && left != null && left > 0)
              _OfferCard(
                offer: offer,
                secondsLeft: left,
                busy: _busy,
                onAccept: () => _accept(offer),
                onDecline: () => _decline(offer),
              )
            else if (_online)
              Center(
                child: Padding(
                  padding: const EdgeInsets.all(TelalakiSpacing.lg),
                  child: Text(l10n.waitingForJobs, key: const Key('waiting')),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

class _OfferCard extends StatelessWidget {
  const _OfferCard({
    required this.offer,
    required this.secondsLeft,
    required this.busy,
    required this.onAccept,
    required this.onDecline,
  });

  final Offer offer;
  final int secondsLeft;
  final bool busy;
  final VoidCallback onAccept, onDecline;

  @override
  Widget build(BuildContext context) {
    final l10n = AppLocalizations.of(context);
    final text = Theme.of(context).textTheme;
    final size = offer.largestCm.isEmpty ? null : offer.largestCm.join(' × ');
    return Card(
      key: const Key('offer'),
      color: TelalakiColors.primaryContainer,
      child: Padding(
        padding: const EdgeInsets.all(TelalakiSpacing.md),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(l10n.newJob, style: text.titleMedium)),
                Text(
                  l10n.secondsLeft(secondsLeft),
                  key: const Key('offer-countdown'),
                ),
              ],
            ),
            const SizedBox(height: TelalakiSpacing.sm),
            Text(
              formatEtb(offer.earningSantim),
              key: const Key('offer-earning'),
              style: text.headlineSmall,
            ),
            Text(l10n.youEarnOf(formatEtb(offer.fareSantim))),
            const Divider(),
            Text(
              l10n.offerPickup(
                offer.pickupArea,
                formatKm(offer.pickupDistanceM),
              ),
            ),
            Text(
              l10n.offerDropoff(
                offer.dropoffArea,
                formatKm(offer.tripDistanceM),
              ),
            ),
            const SizedBox(height: TelalakiSpacing.sm),
            Text(
              [
                l10n.pieces(offer.pieces),
                '${(offer.weightG / 1000).toStringAsFixed(1)} kg',
                if (size != null) '$size cm',
                if (offer.helpers > 0) l10n.helpersCount(offer.helpers),
                offer.paymentMethod == 'CASH' ? l10n.payCash : l10n.payDigital,
              ].join(' · '),
            ),
            if (offer.handling.isNotEmpty)
              Text(
                offer.handling.map((h) => handlingLabel(l10n, h)).join(', '),
              ),
            if (offer.orderReference != null)
              Text(l10n.orderRef(offer.orderReference!)),
            if (offer.upgrade)
              Text(l10n.categoryUpgrade, style: text.bodySmall),
            const SizedBox(height: TelalakiSpacing.md),
            PrimaryButton(
              key: const Key('accept'),
              label: l10n.accept,
              busy: busy,
              onPressed: onAccept,
            ),
            const SizedBox(height: TelalakiSpacing.sm),
            Center(
              child: TextButton(
                key: const Key('decline'),
                onPressed: busy ? null : onDecline,
                child: Text(l10n.decline),
              ),
            ),
          ],
        ),
      ),
    );
  }
}

String handlingLabel(AppLocalizations l10n, String code) => switch (code) {
  'FRAGILE' => l10n.handlingFragile,
  'KEEP_UPRIGHT' => l10n.handlingUpright,
  'TWO_PERSON_LIFT' => l10n.handlingTwoPerson,
  'KEEP_DRY' => l10n.handlingDry,
  _ => code,
};
