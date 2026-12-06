import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { PageHeader, Panel, ProblemPanel, Tile, formatDateTime, formatMoney, param } from "@/components/admin/ui";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { AlertOut, AlertsOut, DashboardOut } from "@/lib/shared/ops-types";

const PERIODS = ["today", "7d", "30d", "12m"] as const;
type Period = (typeof PERIODS)[number];

const SEVERITY: Record<AlertOut["severity"], string> = {
  CRITICAL: "border-error bg-red-50",
  HIGH: "border-warning bg-amber-50",
  MEDIUM: "border-border bg-white",
  LOW: "border-border bg-white",
};

function percent(value: number | null): string {
  return value === null ? "—" : `${Math.round(value * 1000) / 10} %`;
}

function minutes(seconds: number | null): string {
  return seconds === null ? "—" : `${Math.round(seconds / 6) / 10} min`;
}

function alertHref(a: AlertOut): string | null {
  if (a.trip_id) return `/trips/${a.trip_id}`;
  if (a.driver_id) return `/drivers/${a.driver_id}`;
  return null;
}

/** AS-04 dashboard (API-210/211): figures for a period and live alerts, most urgent first. */
export default async function HomePage({ searchParams }: PageProps<"/">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  const t = await getTranslations("dashboard");
  if (!admin.permissions.includes("dashboard.view")) {
    const tp = await getTranslations("portal");
    return (
      <div className="max-w-2xl">
        <h1 className="mb-2 text-2xl font-semibold">{tp("welcome", { name: admin.full_name })}</h1>
      </div>
    );
  }
  const p = param((await searchParams).period);
  const period: Period = PERIODS.includes(p as Period) ? (p as Period) : "today";
  const [summary, alerts] = await Promise.all([
    adminGet<DashboardOut>("/dashboard/summary", { period }),
    adminGet<AlertsOut>("/dashboard/alerts"),
  ]);

  return (
    <div className="max-w-6xl">
      <PageHeader title={t("title")}>
        <nav aria-label={t("period")} className="flex gap-1">
          {PERIODS.map((key) => (
            <Link
              key={key}
              href={key === "today" ? "/" : `/?period=${key}`}
              aria-current={key === period ? "page" : undefined}
              className="rounded-md border border-border px-3 py-1.5 text-sm aria-[current=page]:bg-primary aria-[current=page]:text-white"
            >
              {t(`periods.${key}`)}
            </Link>
          ))}
        </nav>
      </PageHeader>

      <Panel title={t("alerts")} id="alerts">
        {!alerts.ok ? (
          <ProblemPanel problem={alerts.problem} />
        ) : alerts.data.items.length === 0 ? (
          <p className="text-text-secondary">{t("noAlerts")}</p>
        ) : (
          <ul className="space-y-2">
            {alerts.data.items.map((a, i) => {
              const href = alertHref(a);
              return (
                <li key={`${a.kind}-${a.trip_id ?? a.driver_id ?? a.payment_id ?? i}`} className={`rounded-md border-l-4 px-3 py-2 text-sm ${SEVERITY[a.severity]}`}>
                  <span className="mr-2 font-medium">{t(`alertKinds.${a.kind}`)}</span>
                  {href ? (
                    <Link href={href} className="text-primary underline">
                      {a.message}
                    </Link>
                  ) : (
                    a.message
                  )}
                  <span className="ml-2 text-text-secondary">{formatDateTime(a.at)}</span>
                </li>
              );
            })}
          </ul>
        )}
      </Panel>

      {!summary.ok ? (
        <ProblemPanel problem={summary.problem} />
      ) : (
        <>
          <p className="mb-3 text-sm text-text-secondary">
            {t("range", { from: formatDateTime(summary.data.period.start), to: formatDateTime(summary.data.period.end) })}
          </p>
          <div className="mb-6 grid grid-cols-2 gap-3 md:grid-cols-4">
            <Tile label={t("activeTrips")} value={summary.data.trips.active} />
            <Tile label={t("onlineDrivers")} value={summary.data.online_drivers} />
            <Tile label={t("completed")} value={summary.data.trips.completed} />
            <Tile label={t("noDriverFound")} value={summary.data.trips.no_driver_found} />
            <Tile label={t("matchRate")} value={percent(summary.data.trips.match_rate)} />
            <Tile label={t("timeToMatch")} value={minutes(summary.data.trips.median_time_to_match_s)} hint={t("median")} />
            <Tile label={t("gmv")} value={formatMoney(summary.data.gmv.amount)} />
            <Tile label={t("commission")} value={formatMoney(summary.data.commission.amount)} hint={t("commissionHint")} />
            <Tile label={t("digitalShare")} value={percent(summary.data.trips.digital_share)} />
            <Tile label={t("driverRating")} value={summary.data.average_driver_rating?.toFixed(2) ?? "—"} />
            <Tile label={t("customers")} value={summary.data.customers.total} />
            <Tile label={t("drivers")} value={summary.data.drivers.total} />
          </div>
          <div className="grid gap-6 md:grid-cols-2">
            <Panel title={t("cancelledBy")}>
              <ByKey data={summary.data.trips.cancelled_by} empty={t("none")} />
            </Panel>
            <Panel title={t("openTickets")}>
              <ByKey data={summary.data.open_tickets_by_priority} empty={t("none")} />
            </Panel>
          </div>
          <Panel title={t("daily")}>
            <table className="w-full border-collapse text-sm">
              <thead>
                <tr className="border-b border-border text-left">
                  <th className="p-2">{t("day")}</th>
                  <th className="p-2 text-right">{t("completed")}</th>
                  <th className="p-2 text-right">{t("cancelled")}</th>
                  <th className="p-2 text-right">{t("noDriverFound")}</th>
                  <th className="p-2 text-right">{t("gmv")}</th>
                </tr>
              </thead>
              <tbody>
                {summary.data.days.map((d) => (
                  <tr key={d.date} className="border-b border-border">
                    <td className="p-2">{d.date}</td>
                    <td className="p-2 text-right">{d.completed}</td>
                    <td className="p-2 text-right">{d.cancelled}</td>
                    <td className="p-2 text-right">{d.no_driver_found}</td>
                    <td className="p-2 text-right">{formatMoney(d.gmv.amount)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </Panel>
        </>
      )}
    </div>
  );
}

function ByKey({ data, empty }: { data: Record<string, number>; empty: string }) {
  const entries = Object.entries(data).filter(([, n]) => n > 0);
  if (entries.length === 0) return <p className="text-sm text-text-secondary">{empty}</p>;
  return (
    <dl className="grid grid-cols-[1fr_max-content] gap-x-6 gap-y-1 text-sm">
      {entries.map(([k, n]) => (
        <div key={k} className="contents">
          <dt>{k}</dt>
          <dd className="text-right font-medium">{n}</dd>
        </div>
      ))}
    </dl>
  );
}
