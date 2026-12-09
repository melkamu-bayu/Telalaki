import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { Denied, Pagination, PageHeader, ProblemPanel, StatusChip, formatDateTime, offsetParam, param } from "@/components/admin/ui";
import { activeCities, adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { DriverRow, Page } from "@/lib/shared/admin-types";

const LIMIT = 50;
const TABS = {
  applications: "PENDING_REVIEW",
  changes: "CHANGES_REQUESTED",
  active: "ACTIVE",
  suspended: "SUSPENDED",
  all: undefined,
} as const;
type Tab = keyof typeof TABS;

/** Applications past their 48-hour review deadline (OBJ-7), as of this request. */
function overdueIds(items: DriverRow[]): Set<string> {
  const now = Date.now();
  return new Set(items.filter((d) => d.sla_due_at !== null && new Date(d.sla_due_at).getTime() < now).map((d) => d.id));
}

/** AS-08 drivers list with the application queue first (oldest first, 48-hour SLA). */
export default async function DriversPage({ searchParams }: PageProps<"/drivers">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("drivers.view")) return <Denied />;
  const t = await getTranslations("drivers");
  const sp = await searchParams;
  const tabParam = param(sp.tab);
  const tab: Tab = tabParam && Object.hasOwn(TABS, tabParam) ? (tabParam as Tab) : "applications";
  const rawQ = param(sp.q)?.trim();
  const q = rawQ && rawQ.length >= 2 ? rawQ.slice(0, 100) : undefined;
  const offset = offsetParam(sp.offset);
  const [result, cities] = await Promise.all([
    adminGet<Page<DriverRow>>("/drivers", { status: TABS[tab], q, limit: LIMIT, offset }),
    activeCities(),
  ]);
  const cityName = new Map(cities.map((c) => [c.id, c.name_en]));
  const overdue = overdueIds(result.ok ? result.data.items : []);

  return (
    <div>
      <PageHeader title={t("title")}>
        <form action="/drivers" className="flex gap-2" role="search">
          <input type="hidden" name="tab" value={tab} />
          <label htmlFor="driver-search" className="sr-only">
            {t("search")}
          </label>
          <input
            id="driver-search"
            name="q"
            defaultValue={q ?? ""}
            minLength={2}
            maxLength={100}
            placeholder={t("searchPlaceholder")}
            className="w-72 rounded-md border border-border px-3 py-1.5 text-sm"
          />
          <button type="submit" className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-primary-container">
            {t("search")}
          </button>
        </form>
      </PageHeader>
      <nav aria-label={t("tabs")} className="mb-4 flex gap-1 border-b border-border">
        {(Object.keys(TABS) as Tab[]).map((key) => (
          <Link
            key={key}
            href={`/drivers?tab=${key}${q ? `&q=${encodeURIComponent(q)}` : ""}`}
            aria-current={key === tab ? "page" : undefined}
            className="-mb-px border-b-2 border-transparent px-3 py-2 text-sm aria-[current=page]:border-primary aria-[current=page]:font-medium"
          >
            {t(`tab.${key}`)}
          </Link>
        ))}
      </nav>
      {!result.ok ? (
        <ProblemPanel problem={result.problem} />
      ) : result.data.items.length === 0 ? (
        <p className="text-text-secondary">{t("empty")}</p>
      ) : (
        <>
          <table className="w-full border-collapse bg-white text-sm">
            <thead>
              <tr className="border-b border-border text-left">
                <th className="p-2">{t("name")}</th>
                <th className="p-2">{t("phone")}</th>
                <th className="p-2">{t("city")}</th>
                <th className="p-2">{t("status")}</th>
                <th className="p-2">{t("submitted")}</th>
                <th className="p-2">{t("slaDue")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((d) => {
                return (
                  <tr key={d.id} className="border-b border-border hover:bg-primary-container">
                    <td className="p-2">
                      <Link href={`/drivers/${d.id}`} className="text-primary underline">
                        {d.full_name ?? t("noName")}
                      </Link>
                    </td>
                    <td className="p-2 font-mono">{d.phone_masked}</td>
                    <td className="p-2">{cityName.get(d.city_id) ?? "—"}</td>
                    <td className="p-2">
                      <StatusChip status={d.status} />
                    </td>
                    <td className="p-2">{formatDateTime(d.submitted_at)}</td>
                    <td className={`p-2 ${overdue.has(d.id) ? "font-medium text-error" : ""}`}>
                      {formatDateTime(d.sla_due_at)}
                      {overdue.has(d.id) && ` · ${t("overdue")}`}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
          <Pagination basePath="/drivers" query={{ tab, q }} offset={offset} limit={LIMIT} total={result.data.total} />
        </>
      )}
    </div>
  );
}
