import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { Denied, Pagination, PageHeader, ProblemPanel, StatusChip, formatDate, offsetParam, param } from "@/components/admin/ui";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { AdminVehicle, Page } from "@/lib/shared/admin-types";

const LIMIT = 50;
const STATUSES = ["PENDING", "APPROVED", "REJECTED", "SUSPENDED", "RETIRED"] as const;

/** AS-11 vehicles list by status, category, plate and expiring documents (API-240). */
export default async function VehiclesPage({ searchParams }: PageProps<"/vehicles">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("vehicles.view")) return <Denied />;
  const t = await getTranslations("vehicles");
  const sp = await searchParams;
  const statusParam = param(sp.status);
  const status = STATUSES.find((s) => s === statusParam);
  const category = param(sp.category)?.trim().toUpperCase().slice(0, 40) || undefined;
  const rawPlate = param(sp.plate)?.trim();
  const plate = rawPlate && rawPlate.length >= 2 ? rawPlate.slice(0, 20) : undefined;
  const expiringRaw = Number(param(sp.expiring));
  const expiring = Number.isInteger(expiringRaw) && expiringRaw >= 0 && expiringRaw <= 365 && param(sp.expiring) ? expiringRaw : undefined;
  const offset = offsetParam(sp.offset);
  const result = await adminGet<Page<AdminVehicle>>("/vehicles", {
    status,
    category_code: category,
    plate,
    expiring_within_days: expiring,
    limit: LIMIT,
    offset,
  });

  return (
    <div>
      <PageHeader title={t("title")} />
      <form action="/vehicles" className="mb-4 flex flex-wrap items-end gap-3 text-sm" role="search">
        <label className="flex flex-col gap-1">
          {t("status")}
          <select name="status" defaultValue={status ?? ""} className="rounded-md border border-border px-2 py-1.5">
            <option value="">{t("any")}</option>
            {STATUSES.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          {t("category")}
          <input name="category" defaultValue={category ?? ""} maxLength={40} className="rounded-md border border-border px-2 py-1.5" />
        </label>
        <label className="flex flex-col gap-1">
          {t("plate")}
          <input name="plate" defaultValue={plate ?? ""} maxLength={20} className="rounded-md border border-border px-2 py-1.5" />
        </label>
        <label className="flex flex-col gap-1">
          {t("expiringWithin")}
          <input
            type="number"
            name="expiring"
            min={0}
            max={365}
            defaultValue={expiring ?? ""}
            className="w-28 rounded-md border border-border px-2 py-1.5"
          />
        </label>
        <button type="submit" className="rounded-md border border-border px-3 py-1.5 hover:bg-primary-container">
          {t("filter")}
        </button>
      </form>
      {!result.ok ? (
        <ProblemPanel problem={result.problem} />
      ) : result.data.items.length === 0 ? (
        <p className="text-text-secondary">{t("empty")}</p>
      ) : (
        <>
          <table className="w-full border-collapse bg-white text-sm">
            <thead>
              <tr className="border-b border-border text-left">
                <th className="p-2">{t("plate")}</th>
                <th className="p-2">{t("vehicle")}</th>
                <th className="p-2">{t("category")}</th>
                <th className="p-2">{t("status")}</th>
                <th className="p-2">{t("nextExpiry")}</th>
                <th className="p-2">{t("driver")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((v) => (
                <tr key={v.id} className="border-b border-border hover:bg-primary-container">
                  <td className="p-2">
                    <Link href={`/vehicles/${v.id}`} className="font-mono text-primary underline">
                      {v.plate_region} {v.plate_code} {v.plate_number}
                    </Link>
                  </td>
                  <td className="p-2">
                    {v.make} {v.model}
                  </td>
                  <td className="p-2">{v.category_code}</td>
                  <td className="p-2">
                    <StatusChip status={v.status} />
                  </td>
                  <td className="p-2">{formatDate(v.next_expiry)}</td>
                  <td className="p-2">
                    {admin.permissions.includes("drivers.view") ? (
                      <Link href={`/drivers/${v.driver_id}`} className="text-primary underline">
                        {t("openDriver")}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination
            basePath="/vehicles"
            query={{ status, category, plate, expiring: expiring === undefined ? undefined : String(expiring) }}
            offset={offset}
            limit={LIMIT}
            total={result.data.total}
          />
        </>
      )}
    </div>
  );
}
