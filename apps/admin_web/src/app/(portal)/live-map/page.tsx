import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { Denied, PageHeader, ProblemPanel, formatDateTime } from "@/components/admin/ui";
import { activeCities, adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { LiveDriversOut } from "@/lib/shared/ops-types";

/**
 * AS-12 live operations (API-212) as a list. The map view needs the Maps JavaScript API key
 * (DOC-17 §2), which is not configured; DOC-17's fallback is a list. Reload for fresh data.
 */
export default async function LivePage() {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("trips.monitor")) return <Denied />;
  const t = await getTranslations("live");
  const [result, cities] = await Promise.all([adminGet<LiveDriversOut>("/live/drivers"), activeCities()]);
  const cityName = new Map(cities.map((c) => [c.id, c.name_en]));
  return (
    <div>
      <PageHeader title={t("title")}>
        <Link href="/live-map" className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-primary-container">
          {t("refresh")}
        </Link>
      </PageHeader>
      <p className="mb-4 text-sm text-text-secondary">{t("noMap")}</p>
      {!result.ok ? (
        <ProblemPanel problem={result.problem} />
      ) : result.data.items.length === 0 ? (
        <p className="text-text-secondary">{t("empty")}</p>
      ) : (
        <>
          <p className="mb-2 text-sm">{t("asOf", { at: formatDateTime(result.data.at), count: result.data.items.length })}</p>
          <table className="w-full border-collapse bg-white text-sm">
            <thead>
              <tr className="border-b border-border text-left">
                <th className="p-2">{t("driver")}</th>
                <th className="p-2">{t("driverId")}</th>
                <th className="p-2">{t("city")}</th>
                <th className="p-2">{t("state")}</th>
                <th className="p-2">{t("plate")}</th>
                <th className="p-2">{t("position")}</th>
                <th className="p-2">{t("lastFix")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((d) => (
                <tr key={d.driver_id} className={`border-b border-border ${d.stale ? "text-text-secondary" : ""}`}>
                  <td className="p-2">
                    <Link href={`/drivers/${d.driver_id}`} className="text-primary underline">
                      {d.full_name ?? d.phone}
                    </Link>
                  </td>
                  <td className="p-2 font-mono text-xs">{d.driver_id}</td>
                  <td className="p-2">{cityName.get(d.city_id) ?? "—"}</td>
                  <td className="p-2">
                    {t(`states.${d.state}`)}
                    {d.current_trip_id && (
                      <>
                        {" · "}
                        <Link href={`/trips/${d.current_trip_id}`} className="text-primary underline">
                          {t("trip")}
                        </Link>
                      </>
                    )}
                  </td>
                  <td className="p-2">{d.plate ?? "—"}</td>
                  <td className="p-2 font-mono text-xs">{d.lat !== null && d.lng !== null ? `${d.lat.toFixed(5)}, ${d.lng.toFixed(5)}` : "—"}</td>
                  <td className="p-2">
                    {formatDateTime(d.recorded_at)}
                    {d.stale && ` · ${t("stale")}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </>
      )}
    </div>
  );
}
