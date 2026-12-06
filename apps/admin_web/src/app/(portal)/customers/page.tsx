import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { Denied, Pagination, PageHeader, ProblemPanel, StatusChip, formatDateTime, offsetParam, param } from "@/components/admin/ui";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { CustomersOut } from "@/lib/shared/ops-types";

const LIMIT = 50;
const TABS = { all: undefined, active: "ACTIVE", suspended: "SUSPENDED" } as const;
type Tab = keyof typeof TABS;

/** AS-16 customers (API-220): search by phone or name, filter by status or unpaid balance. */
export default async function CustomersPage({ searchParams }: PageProps<"/customers">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("customers.view")) return <Denied />;
  const t = await getTranslations("customers");
  const sp = await searchParams;
  const tabParam = param(sp.tab);
  const tab: Tab = tabParam && Object.hasOwn(TABS, tabParam) ? (tabParam as Tab) : "all";
  const rawQ = param(sp.q)?.trim();
  const q = rawQ && rawQ.length >= 2 ? rawQ.slice(0, 100) : undefined;
  const owing = param(sp.owing) === "1" ? "1" : undefined;
  const offset = offsetParam(sp.offset);
  const result = await adminGet<CustomersOut>("/customers", {
    status: TABS[tab],
    q,
    has_balance: owing ? "true" : undefined,
    limit: LIMIT,
    offset,
  });

  return (
    <div>
      <PageHeader title={t("title")}>
        <form action="/customers" className="flex flex-wrap items-center gap-2" role="search">
          <input type="hidden" name="tab" value={tab} />
          <label className="sr-only" htmlFor="customer-search">
            {t("search")}
          </label>
          <input
            id="customer-search"
            name="q"
            defaultValue={q ?? ""}
            minLength={2}
            maxLength={100}
            placeholder={t("searchPlaceholder")}
            className="w-72 rounded-md border border-border px-3 py-1.5 text-sm"
          />
          <label className="text-sm">
            <input type="checkbox" name="owing" value="1" defaultChecked={owing === "1"} className="mr-1" />
            {t("owing")}
          </label>
          <button type="submit" className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-primary-container">
            {t("search")}
          </button>
        </form>
      </PageHeader>
      <nav aria-label={t("tabs")} className="mb-4 flex gap-1 border-b border-border">
        {(Object.keys(TABS) as Tab[]).map((key) => (
          <Link
            key={key}
            href={`/customers?tab=${key}`}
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
                <th className="p-2">{t("status")}</th>
                <th className="p-2 text-right">{t("trips")}</th>
                <th className="p-2 text-right">{t("rating")}</th>
                <th className="p-2">{t("registered")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((c) => (
                <tr key={c.user_id} className="border-b border-border hover:bg-primary-container">
                  <td className="p-2">
                    <Link href={`/customers/${c.user_id}`} className="text-primary underline">
                      {c.full_name ?? t("noName")}
                    </Link>
                  </td>
                  <td className="p-2 font-mono">{c.phone_e164}</td>
                  <td className="p-2">
                    <StatusChip status={c.status} />
                  </td>
                  <td className="p-2 text-right">{c.completed_trips}</td>
                  <td className="p-2 text-right">{c.rating_avg?.toFixed(2) ?? "—"}</td>
                  <td className="p-2">{formatDateTime(c.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination basePath="/customers" query={{ tab, q, owing }} offset={offset} limit={LIMIT} total={result.data.total} />
        </>
      )}
    </div>
  );
}
