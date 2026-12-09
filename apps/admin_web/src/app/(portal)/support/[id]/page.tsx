import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound, redirect } from "next/navigation";

import { IncidentForm, TicketControls, TicketReply } from "@/components/admin/support-actions";
import { Denied, Facts, PageHeader, Panel, ProblemPanel, StatusChip, formatDateTime, formatMoney } from "@/components/admin/ui";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { AdminTicketOut } from "@/lib/shared/finance-types";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** AS-26 ticket (API-301…305): thread, controls and the incident investigation. */
export default async function TicketPage({ params }: PageProps<"/support/[id]">) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("support.view")) return <Denied />;
  const t = await getTranslations("ticket");
  const result = await adminGet<AdminTicketOut>(`/support/tickets/${id}`);
  if (!result.ok) {
    return (
      <div>
        <PageHeader title={t("title")} />
        <ProblemPanel problem={result.problem} />
      </div>
    );
  }
  const k = result.data;
  const can = (p: string) => admin.permissions.includes(p);
  const incident = k.incident ?? null;
  return (
    <div className="max-w-6xl">
      <p className="mb-2 text-sm">
        <Link href="/support" className="text-primary underline">
          {t("back")}
        </Link>
      </p>
      <PageHeader title={`${k.reference} · ${k.subject}`}>
        <StatusChip status={k.status} />
      </PageHeader>
      <div className="grid gap-6 md:grid-cols-2">
        <Panel title={t("details")}>
          <Facts
            rows={[
              [t("requester"), `${k.requester_name ?? "—"} · ${k.requester_phone} · ${k.requester_role}`],
              [
                t("trip"),
                k.trip_id ? (
                  <Link href={`/trips/${k.trip_id}`} className="font-mono text-primary underline">
                    {k.trip_reference ?? k.trip_id}
                  </Link>
                ) : null,
              ],
              [t("type"), `${k.ticket_type} · ${k.category}`],
              [t("priority"), k.priority],
              [t("assignee"), k.assignee_id ? (k.assignee_id === admin.id ? t("you") : k.assignee_id) : t("nobody")],
              [t("sla"), `${formatDateTime(k.sla_due_at)}${k.sla_breached ? ` · ${t("breached")}` : ""}`],
              [t("resolution"), k.resolution_code ? `${k.resolution_code}${k.resolution_note ? ` · ${k.resolution_note}` : ""}` : null],
              [t("created"), formatDateTime(k.created_at)],
            ]}
          />
        </Panel>
        {can("support.manage") && (
          <Panel title={t("controls")}>
            <TicketControls ticketId={k.id} status={k.status} priority={k.priority} assigneeId={k.assignee_id} adminId={admin.id} />
          </Panel>
        )}
      </div>

      {incident && (
        <Panel title={t("incident")}>
          <Facts
            rows={[
              [t("incidentType"), `${incident.incident_type} · ${incident.severity}`],
              [t("occurred"), formatDateTime(incident.occurred_at)],
              [t("description"), incident.description],
              [t("evidence"), incident.evidence_file_ids.length ? t("files", { count: incident.evidence_file_ids.length }) : null],
              [t("outcome"), incident.outcome],
              [t("compensation"), incident.compensation_santim !== null ? formatMoney(incident.compensation_santim) : null],
              [t("driverAction"), incident.driver_action],
              [t("closedAt"), formatDateTime(incident.closed_at)],
            ]}
          />
          {can("support.incidents") && <IncidentForm incident={incident} />}
        </Panel>
      )}

      <Panel title={t("thread")}>
        <ol className="space-y-3">
          {(k.messages ?? []).map((m) => (
            <li key={m.id} className={`rounded-md border p-3 text-sm ${m.is_internal ? "border-warning bg-amber-50" : "border-border"}`}>
              <p className="mb-1 text-xs text-text-secondary">
                {m.author_type}
                {m.is_internal && ` · ${t("internal")}`} · {formatDateTime(m.created_at)}
                {m.attachment_file_ids.length > 0 && ` · ${t("files", { count: m.attachment_file_ids.length })}`}
              </p>
              <p className="whitespace-pre-wrap">{m.body}</p>
            </li>
          ))}
        </ol>
        {can("support.manage") && k.status !== "CLOSED" && (
          <div className="mt-4">
            <TicketReply ticketId={k.id} />
          </div>
        )}
      </Panel>
    </div>
  );
}
