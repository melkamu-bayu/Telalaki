import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { FeeItemsEditor, PublishForm, RuleSetEditor, Simulator } from "@/components/admin/pricing-forms";
import { PlaceholderBanner } from "@/components/admin/pricing-banner";
import { Denied, Facts, PageHeader, Panel, ProblemPanel, StatusChip, formatDateTime } from "@/components/admin/ui";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { RuleSet, RuleSetSummary } from "@/lib/shared/admin-types";

type Reference = {
  vehicle_categories: { code: string; active_in_city: boolean }[];
  service_types: { code: string; name_en: string; offers_helpers: boolean; active_in_city: boolean }[];
  cargo_categories: { id: string; code: string; name_en: string }[];
};

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/;

/** AS-37 rule set: grid editor, fee catalogue, maker-checker publish and simulator. */
export default async function RuleSetPage({ params }: PageProps<"/pricing/[id]">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("pricing.view")) return <Denied />;
  const { id } = await params;
  if (!UUID.test(id)) return <ProblemPanel problem={{ status: 404, code: "NOT_FOUND" }} />;
  const t = await getTranslations("pricing");

  const detail = await adminGet<RuleSet>(`/pricing/rule-sets/${id}`);
  if (!detail.ok) return <ProblemPanel problem={detail.problem} />;
  const rs = detail.data;
  const etag = detail.etag ?? "";
  const [list, reference] = await Promise.all([
    adminGet<{ items: RuleSetSummary[]; production: boolean }>("/pricing/rule-sets", { city_id: rs.city_id }),
    adminGet<Reference>("/pricing/reference", { city_id: rs.city_id }),
  ]);
  if (!list.ok) return <ProblemPanel problem={list.problem} />;
  if (!reference.ok) return <ProblemPanel problem={reference.problem} />;
  const activeSummary = list.data.items.find((s) => s.status === "ACTIVE");
  const active =
    activeSummary && activeSummary.id !== rs.id ? await adminGet<RuleSet>(`/pricing/rule-sets/${activeSummary.id}`) : null;
  const editable = rs.status === "DRAFT" && admin.permissions.includes("pricing.edit");
  const isMaker = rs.created_by === admin.id || rs.editors.includes(admin.id);

  return (
    <div>
      <p className="mb-2 text-sm">
        <Link className="text-primary underline" href={`/pricing?city=${rs.city_id}`}>
          {t("back")}
        </Link>
      </p>
      <PageHeader title={t("ruleSetTitle", { v: rs.version })}>
        <div className="flex items-center gap-3">
          <StatusChip status={rs.status} />
          <span className={rs.is_placeholder ? "font-medium text-error" : "text-success"}>
            {rs.is_placeholder ? t("placeholder") : t("approved")}
          </span>
        </div>
      </PageHeader>
      <PlaceholderBanner production={list.data.production} active={activeSummary} />

      <Panel title={t("summary")} id="summary">
        <Facts
          rows={[
            [t("effective"), `${formatDateTime(rs.effective_from)} – ${formatDateTime(rs.effective_to)}`],
            [t("editors"), rs.editors.length ? `${rs.editors.length}` : "—"],
            [t("publishedAt"), formatDateTime(rs.published_at)],
            [t("approvalReason"), rs.approval_reason ?? "—"],
            [t("notes"), rs.notes ?? "—"],
          ]}
        />
        {rs.status === "DRAFT" && active?.ok && <p className="mt-3 text-sm text-text-secondary">{t("diffHint")}</p>}
      </Panel>

      <Panel title={t("rules")} id="rules">
        <RuleSetEditor
          ruleSet={rs}
          etag={etag}
          active={rs.status === "DRAFT" && active?.ok ? active.data : null}
          categories={reference.data.vehicle_categories}
          editable={editable}
        />
      </Panel>

      <Panel title={t("fees")} id="fees">
        <FeeItemsEditor ruleSet={rs} etag={etag} editable={editable} />
      </Panel>

      {rs.status === "DRAFT" && (
        <Panel title={t("publishTitle")} id="publish">
          {rs.can_publish ? (
            <PublishForm ruleSetId={rs.id} etag={etag} production={list.data.production} />
          ) : (
            <p className="text-sm text-text-secondary">
              {isMaker ? t("makerCannotPublish") : t("needsApprovePermission")}
            </p>
          )}
        </Panel>
      )}

      <Panel title={t("simulator")} id="simulator">
        <p className="mb-3 text-sm text-text-secondary">{t("simulatorHint")}</p>
        <Simulator reference={reference.data} ruleSetId={rs.status === "ACTIVE" ? undefined : rs.id} />
      </Panel>
    </div>
  );
}
