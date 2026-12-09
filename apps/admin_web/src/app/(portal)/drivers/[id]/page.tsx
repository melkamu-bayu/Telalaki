import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound, redirect } from "next/navigation";

import { AccountActions, ApplicationDecision, ImageViewer } from "@/components/admin/review-actions";
import { Denied, Facts, PageHeader, Panel, ProblemPanel, StatusChip, formatDate, formatDateTime } from "@/components/admin/ui";
import { DocumentCard, VehiclePanel } from "@/components/admin/vehicle-panel";
import { activeCities, adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { DriverDetail } from "@/lib/shared/admin-types";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const IDENTITY = new Set(["NATIONAL_ID", "PASSPORT"]);

/** AS-09 application review and AS-10 driver detail (API-231…238). */
export default async function DriverPage({ params }: PageProps<"/drivers/[id]">) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("drivers.view")) return <Denied />;
  const t = await getTranslations("driver");
  const tc = await getTranslations("checklist");
  const tr = await getTranslations("reasons");
  const ta = await getTranslations("actor");
  const [result, cities] = await Promise.all([adminGet<DriverDetail>(`/drivers/${id}`), activeCities()]);
  if (!result.ok) {
    return (
      <div>
        <PageHeader title={t("title")} />
        <ProblemPanel problem={result.problem} />
      </div>
    );
  }
  const d = result.data;
  const can = (p: string) => admin.permissions.includes(p);
  const underReview = d.status === "PENDING_REVIEW";
  const selfieImage = { label: t("selfie"), url: d.selfie?.url ?? null };
  const checklistLabel = (key: string) => {
    const [kind, detail] = key.split(":");
    const base = tc.has(kind) ? tc(kind) : kind;
    return detail ? `${base}: ${detail}` : base;
  };

  return (
    <div className="max-w-6xl">
      <p className="mb-2 text-sm">
        <Link href="/drivers" className="text-primary underline">
          {t("back")}
        </Link>
      </p>
      <PageHeader title={d.full_name ?? t("noName")}>
        <div className="flex items-center gap-3">
          <StatusChip status={d.status} />
          {d.sla_due_at && underReview && (
            <span className="text-sm text-text-secondary">{t("slaDue", { date: formatDateTime(d.sla_due_at) })}</span>
          )}
        </div>
      </PageHeader>
      {d.reason_code && (
        <p className="mb-4 rounded-md border-l-4 border-warning bg-white px-3 py-2 text-sm">
          {[tr.has(d.reason_code) ? tr(d.reason_code) : d.reason_code, d.reason_note].filter(Boolean).join(" — ")}
        </p>
      )}

      {(underReview || d.status === "CHANGES_REQUESTED") && (
        <Panel title={t("application")} id="application">
          <ul className="mb-4 grid gap-1 text-sm md:grid-cols-2">
            {d.checklist.map((item) => (
              <li key={item.key} className="flex items-center gap-2">
                <StatusChip status={item.status} />
                <span>
                  {checklistLabel(item.key)}
                  {!item.required && ` (${t("optional")})`}
                </span>
              </li>
            ))}
          </ul>
          {underReview && (
            <ApplicationDecision
              driverId={d.id}
              canApprove={d.can_approve}
              mayApprove={can("drivers.approve")}
              mayVerify={can("drivers.verify")}
            />
          )}
        </Panel>
      )}

      <Panel title={t("profile")} id="profile">
        <div className="flex flex-wrap gap-8">
          <ImageViewer images={[selfieImage]} />
          <Facts
            rows={[
              [t("phone"), <span key="phone" className="font-mono">{d.phone_masked}</span>],
              [t("city"), cities.find((c) => c.id === d.city_id)?.name_en ?? "—"],
              [t("dateOfBirth"), formatDate(d.date_of_birth)],
              [t("gender"), d.gender ?? "—"],
              [t("emergencyContact"), [d.emergency_contact_name, d.emergency_contact_phone_masked].filter(Boolean).join(" · ") || "—"],
              [t("licence"), [d.licence_number, d.licence_class].filter(Boolean).join(" · ") || "—"],
              [t("licenceExpiry"), formatDate(d.licence_expiry)],
              [t("registered"), formatDateTime(d.created_at)],
              [t("submitted"), formatDateTime(d.submitted_at)],
              [t("approved"), formatDateTime(d.approved_at)],
              [t("online"), d.is_online ? t("yes") : t("no")],
              ...(d.suspended_until ? ([[t("suspendedUntil"), formatDateTime(d.suspended_until)]] as [string, string][]) : []),
            ]}
          />
        </div>
      </Panel>

      <Panel title={t("documents")} id="documents">
        {d.restricted_hidden && <p className="mb-3 text-sm text-text-secondary">{t("restrictedHidden")}</p>}
        {d.documents.length === 0 && <p className="text-sm text-text-secondary">{t("noDocuments")}</p>}
        {d.documents.map((doc) => (
          <DocumentCard
            key={doc.id}
            basePath={`drivers/${d.id}`}
            document={doc}
            mayReview={underReview && can("drivers.verify")}
            licence={doc.doc_type === "DRIVING_LICENCE"}
            // Identity documents side by side with the selfie (AS-09).
            extraImages={IDENTITY.has(doc.doc_type) && d.selfie ? [selfieImage] : []}
          />
        ))}
      </Panel>

      <Panel title={t("vehicles")} id="vehicles">
        {d.vehicles.length === 0 && <p className="text-sm text-text-secondary">{t("noVehicles")}</p>}
        {d.vehicles.map((v) => (
          <VehiclePanel key={v.id} vehicle={v} mayVerify={can("vehicles.verify")} />
        ))}
      </Panel>

      {can("drivers.suspend") && d.status !== "REGISTERED" && (
        <Panel title={t("accountActions")} id="account">
          <AccountActions driverId={d.id} status={d.status} />
        </Panel>
      )}

      <Panel title={t("history")} id="history">
        <ol className="flex flex-col gap-2 text-sm">
          {d.history.map((h, i) => (
            <li key={`${h.created_at}-${i}`} className="flex flex-wrap gap-2">
              <span className="text-text-secondary">{formatDateTime(h.created_at)}</span>
              <span>
                {h.from_status ? `${h.from_status} → ` : ""}
                {h.to_status}
              </span>
              <span className="text-text-secondary">({ta.has(h.actor_type) ? ta(h.actor_type) : h.actor_type})</span>
              {h.reason && <span>— {h.reason}</span>}
            </li>
          ))}
        </ol>
      </Panel>
    </div>
  );
}
