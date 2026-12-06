import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { CommissionForm, CreateDraftButton } from "@/components/admin/pricing-forms";
import { PlaceholderBanner } from "@/components/admin/pricing-banner";
import { Denied, PageHeader, Panel, ProblemPanel, StatusChip, formatDateTime, param } from "@/components/admin/ui";
import { activeCities, adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { CommissionRule, RuleSetSummary } from "@/lib/shared/admin-types";

type Reference = { vehicle_categories: { code: string }[] };

/** AS-37 pricing (FR-ADM-PRC-01/02): versions per city and commission rules. */
export default async function PricingPage({ searchParams }: PageProps<"/pricing">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("pricing.view")) return <Denied />;
  const t = await getTranslations("pricing");
  const cities = await activeCities();
  const cityId = param((await searchParams).city) ?? cities[0]?.id;
  if (!cityId) return <ProblemPanel problem={{ status: 503, code: "SERVICE_UNAVAILABLE" }} />;

  const [sets, commissions, reference] = await Promise.all([
    adminGet<{ items: RuleSetSummary[]; production: boolean }>("/pricing/rule-sets", { city_id: cityId }),
    adminGet<{ items: CommissionRule[] }>("/pricing/commission-rules", { city_id: cityId }),
    adminGet<Reference>("/pricing/reference", { city_id: cityId }),
  ]);
  if (!sets.ok) return <ProblemPanel problem={sets.problem} />;
  const active = sets.data.items.find((s) => s.status === "ACTIVE");

  return (
    <div>
      <PageHeader title={t("title")}>
        {cities.length > 1 && (
          <nav aria-label={t("cities")} className="flex gap-2 text-sm">
            {cities.map((c) => (
              <Link
                key={c.id}
                href={`/pricing?city=${c.id}`}
                aria-current={c.id === cityId ? "page" : undefined}
                className={c.id === cityId ? "font-semibold underline" : "text-primary underline"}
              >
                {c.name_en}
              </Link>
            ))}
          </nav>
        )}
      </PageHeader>
      <PlaceholderBanner production={sets.data.production} active={active} />

      <Panel title={t("versions")} id="versions">
        {admin.permissions.includes("pricing.edit") && (
          <div className="mb-4">
            <CreateDraftButton cityId={cityId} />
          </div>
        )}
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left">
              <th scope="col">{t("version")}</th>
              <th scope="col">{t("status")}</th>
              <th scope="col">{t("prices")}</th>
              <th scope="col">{t("effective")}</th>
              <th scope="col">{t("notes")}</th>
            </tr>
          </thead>
          <tbody>
            {sets.data.items.map((s) => (
              <tr key={s.id} className="border-t border-border">
                <td className="py-1">
                  <Link className="text-primary underline" href={`/pricing/${s.id}`}>
                    v{s.version}
                  </Link>
                </td>
                <td>
                  <StatusChip status={s.status} />
                </td>
                <td className={s.is_placeholder ? "font-medium text-error" : "text-success"}>
                  {s.is_placeholder ? t("placeholder") : t("approved")}
                </td>
                <td>
                  {formatDateTime(s.effective_from)} – {formatDateTime(s.effective_to)}
                </td>
                <td className="text-text-secondary">{s.notes ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>

      <Panel title={t("commission")} id="commission">
        {!commissions.ok ? (
          <ProblemPanel problem={commissions.problem} />
        ) : (
          <table className="mb-4 w-full text-sm">
            <thead>
              <tr className="text-left">
                <th scope="col">{t("commissionScope")}</th>
                <th scope="col">{t("commissionPct")}</th>
                <th scope="col">{t("serviceFee")}</th>
                <th scope="col">{t("effective")}</th>
              </tr>
            </thead>
            <tbody>
              {commissions.data.items.map((c) => (
                <tr key={c.id} className="border-t border-border">
                  <td className="py-1">{c.vehicle_category ?? t("cityDefault")}</td>
                  <td>{(c.commission_bps / 100).toFixed(2)} %</td>
                  <td>{(c.service_fee_santim / 100).toFixed(2)} ETB</td>
                  <td>
                    {formatDateTime(c.effective_from)} – {c.effective_to ? formatDateTime(c.effective_to) : t("now")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
        {admin.permissions.includes("pricing.approve") && reference.ok && (
          <CommissionForm cityId={cityId} categories={reference.data.vehicle_categories.map((v) => v.code)} />
        )}
      </Panel>
    </div>
  );
}
