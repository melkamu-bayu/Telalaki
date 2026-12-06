import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { Denied, Pagination, PageHeader, ProblemPanel, StatusChip, formatDateTime, formatMoney, offsetParam, param } from "@/components/admin/ui";
import { activeCities, adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { AdminTripsOut } from "@/lib/shared/ops-types";

const LIMIT = 50;
const TABS = {
  active: "ACTIVE",
  searching: "SEARCHING",
  delivered: "DELIVERED",
  completed: "COMPLETED",
  cancelled: "CANCELLED",
  noDriver: "NO_DRIVER_FOUND",
  all: undefined,
} as const;
type Tab = keyof typeof TABS;

/** AS-13 trip desk (API-250): filters by status, reference and customer; newest first. */
export default async function TripsPage({ searchParams }: PageProps<"/trips">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("trips.view")) return <Denied />;
  const t = await getTranslations("trips");
  const sp = await searchParams;
  const tabParam = param(sp.tab);
  const tab: Tab = tabParam && Object.hasOwn(TABS, tabParam) ? (tabParam as Tab) : "active";
  const reference = param(sp.reference)?.trim().slice(0, 40) || undefined;
  const rawCustomer = param(sp.customer)?.trim();
  const customer = rawCustomer && rawCustomer.length >= 2 ? rawCustomer.slice(0, 100) : undefined;
  const offset = offsetParam(sp.offset);
  const [result, cities] = await Promise.all([
    adminGet<AdminTripsOut>("/trips", { status: TABS[tab], reference, customer, limit: LIMIT, offset }),
    activeCities(),
  ]);
  const cityName = new Map(cities.map((c) => [c.id, c.name_en]));
  const query = { tab, reference, customer };

  return (
    <div>
      <PageHeader title={t("title")}>
        <form action="/trips" className="flex flex-wrap gap-2" role="search">
          <input type="hidden" name="tab" value={tab} />
          <label className="sr-only" htmlFor="trip-reference">
            {t("reference")}
          </label>
          <input
            id="trip-reference"
            name="reference"
            defaultValue={reference ?? ""}
            maxLength={40}
            placeholder={t("referencePlaceholder")}
            className="w-48 rounded-md border border-border px-3 py-1.5 text-sm"
          />
          <label className="sr-only" htmlFor="trip-customer">
            {t("customer")}
          </label>
          <input
            id="trip-customer"
            name="customer"
            defaultValue={customer ?? ""}
            minLength={2}
            maxLength={100}
            placeholder={t("customerPlaceholder")}
            className="w-56 rounded-md border border-border px-3 py-1.5 text-sm"
          />
          <button type="submit" className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-primary-container">
            {t("search")}
          </button>
        </form>
      </PageHeader>
      <nav aria-label={t("tabs")} className="mb-4 flex flex-wrap gap-1 border-b border-border">
        {(Object.keys(TABS) as Tab[]).map((key) => (
          <Link
            key={key}
            href={`/trips?tab=${key}`}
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
                <th className="p-2">{t("reference")}</th>
                <th className="p-2">{t("status")}</th>
                <th className="p-2">{t("city")}</th>
                <th className="p-2">{t("vehicle")}</th>
                <th className="p-2">{t("customer")}</th>
                <th className="p-2">{t("driver")}</th>
                <th className="p-2">{t("payment")}</th>
                <th className="p-2 text-right">{t("total")}</th>
                <th className="p-2">{t("requested")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((trip) => (
                <tr key={trip.id} className="border-b border-border hover:bg-primary-container">
                  <td className="p-2">
                    <Link href={`/trips/${trip.id}`} className="font-mono text-primary underline">
                      {trip.reference}
                    </Link>
                  </td>
                  <td className="p-2">
                    <StatusChip status={trip.status} />
                  </td>
                  <td className="p-2">{cityName.get(trip.city_id) ?? "—"}</td>
                  <td className="p-2">{trip.vehicle_category}</td>
                  <td className="p-2">{trip.customer.full_name ?? trip.customer.phone}</td>
                  <td className="p-2">{trip.driver ? (trip.driver.full_name ?? trip.driver.phone) : "—"}</td>
                  <td className="p-2">
                    {trip.payment_method} · {trip.payment_status}
                  </td>
                  <td className="p-2 text-right">{formatMoney(trip.total.amount)}</td>
                  <td className="p-2">{formatDateTime(trip.requested_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination basePath="/trips" query={query} offset={offset} limit={LIMIT} total={result.data.total} />
        </>
      )}
    </div>
  );
}
