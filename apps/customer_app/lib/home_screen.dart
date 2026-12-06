import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:intl/intl.dart';
import 'package:material_ui/material_ui.dart';
import 'package:telalaki_auth/telalaki_auth.dart';
import 'package:telalaki_ui/telalaki_ui.dart';

import 'booking/booking_api.dart';
import 'booking/common.dart';
import 'booking/draft.dart';
import 'booking/models.dart';
import 'booking/place_screen.dart';
import 'booking/trip_screen.dart';
import 'l10n/app_localizations.dart';

/// Home (CS-06 without the map) and Trips (CS-18) tabs.
class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> {
  int _tab = 0;

  @override
  Widget build(BuildContext context) {
    final controller = ref.watch(authControllerProvider);
    final l10n = AppLocalizations.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(l10n.appTitle),
        actions: [
          IconButton(
            tooltip: AuthLocalizations.of(context).logout,
            icon: const Icon(Icons.logout),
            onPressed: controller.logout,
          ),
        ],
      ),
      body: _tab == 0 ? const _Book() : const _Trips(),
      bottomNavigationBar: NavigationBar(
        selectedIndex: _tab,
        onDestinationSelected: (i) => setState(() => _tab = i),
        destinations: [
          NavigationDestination(
            icon: const Icon(Icons.home_outlined),
            label: l10n.tabHome,
          ),
          NavigationDestination(
            icon: const Icon(Icons.receipt_long_outlined),
            label: l10n.tabTrips,
          ),
        ],
      ),
    );
  }
}

Future<void> openTrip(BuildContext context, String id) =>
    Navigator.of(context)
        .push(MaterialPageRoute<void>(builder: (_) => TripScreen(tripId: id)));

class _Book extends ConsumerWidget {
  const _Book();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final lang = appLanguage(context);
    final name = ref.watch(authControllerProvider).account?.user.fullName;
    final api = ref.read(bookingApiProvider);
    return Loader<(List<ServiceType>, List<TripSummary>)>(
      load: (_) async =>
          (await api.serviceTypes(), await api.trips(status: 'active')),
      builder: (context, data, reload) {
        final (services, active) = data;
        return RefreshIndicator(
          onRefresh: () async => reload(),
          child: ListView(
            padding: const EdgeInsets.all(TelalakiSpacing.screenMargin),
            children: [
              if (name != null)
                Text(
                  l10n.homeGreeting(name),
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              for (final t in active)
                Card(
                  color: TelalakiColors.primaryContainer,
                  child: ListTile(
                    key: Key('active-${t.id}'),
                    title: Text(statusLabel(l10n, t.status)),
                    subtitle: Text('${t.reference} · ${t.dropoff}'),
                    trailing: const Icon(Icons.chevron_right),
                    onTap: () async {
                      await openTrip(context, t.id);
                      reload();
                    },
                  ),
                ),
              const SizedBox(height: TelalakiSpacing.md),
              Text(
                l10n.whatSending,
                style: Theme.of(context).textTheme.headlineSmall,
              ),
              const SizedBox(height: TelalakiSpacing.md),
              GridView.count(
                crossAxisCount: 2,
                shrinkWrap: true,
                physics: const NeverScrollableScrollPhysics(),
                mainAxisSpacing: TelalakiSpacing.sm,
                crossAxisSpacing: TelalakiSpacing.sm,
                childAspectRatio: 1.6,
                children: [
                  for (final s in services)
                    Card(
                      key: Key('service-${s.code}'),
                      child: InkWell(
                        borderRadius: BorderRadius.circular(
                          TelalakiRadius.card,
                        ),
                        onTap: () async {
                          await Navigator.of(context).push(
                            MaterialPageRoute<void>(
                              builder: (_) => PlaceScreen(
                                draft: BookingDraft(s),
                                pickup: true,
                              ),
                            ),
                          );
                          reload();
                        },
                        child: Padding(
                          padding: const EdgeInsets.all(TelalakiSpacing.md),
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(
                                s.name(lang),
                                style: Theme.of(context).textTheme.titleSmall,
                              ),
                              if (s.description(lang) != null)
                                Expanded(
                                  child: Text(
                                    s.description(lang)!,
                                    style: Theme.of(context)
                                        .textTheme
                                        .bodySmall,
                                    overflow: TextOverflow.fade,
                                  ),
                                ),
                            ],
                          ),
                        ),
                      ),
                    ),
                ],
              ),
            ],
          ),
        );
      },
    );
  }
}

class _Trips extends ConsumerWidget {
  const _Trips();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final l10n = AppLocalizations.of(context);
    final lang = appLanguage(context);
    final date = DateFormat.yMMMd(lang);
    return Loader<List<TripSummary>>(
      load: (r) => r.read(bookingApiProvider).trips(),
      builder: (context, trips, reload) => trips.isEmpty
          ? Center(child: Text(l10n.noTrips))
          : RefreshIndicator(
              onRefresh: () async => reload(),
              child: ListView.separated(
                itemCount: trips.length,
                separatorBuilder: (_, _) => const Divider(height: 1),
                itemBuilder: (context, i) {
                  final t = trips[i];
                  return ListTile(
                    key: Key('trip-${t.id}'),
                    title: Text(
                      '${t.dropoff} · ${statusLabel(l10n, t.status)}',
                    ),
                    subtitle: Text(
                      [
                        t.reference,
                        date.format(t.createdAt.toLocal()),
                        localName(lang, t.vehicleEn, t.vehicleAm),
                        if (t.orderReference != null) t.orderReference!,
                      ].join(' · '),
                    ),
                    trailing: Text(formatEtb(t.totalSantim)),
                    onTap: () async {
                      await openTrip(context, t.id);
                      reload();
                    },
                  );
                },
              ),
            ),
    );
  }
}
