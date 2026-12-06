import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { Denied, PageHeader, ProblemPanel, StatusChip, formatDateTime, param } from "@/components/admin/ui";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { AdminTicketsOut } from "@/lib/shared/finance-types";

const VIEWS = { open: undefined, mine: "mine", unassigned: "unassigned", breaching: "breaching", resolved: undefined, closed: undefined } as const;
type View = keyof typeof VIEWS;
const PRIORITIES = ["LOW", "NORMAL", "HIGH", "URGENT"] as const;
const CURSOR = /^[A-Za-z0-9_=-]{1,200}$/;

/** AS-25 support queue (API-300): open tickets first by SLA; cursor pages. */
export default async function SupportPage({ searchParams }: PageProps<"/support">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("support.view")) return <Denied />;
  const t = await getTranslations("support");
  const sp = await searchParams;
  const viewParam = param(sp.view);
  const view: View = viewParam && Object.hasOwn(VIEWS, viewParam) ? (viewParam as View) : "open";
  const priority = PRIORITIES.find((p) => p === param(sp.priority));
  const cursorParam = param(sp.cursor);
  const cursor = cursorParam && CURSOR.test(cursorParam) ? cursorParam : undefined;
  const status = view === "resolved" ? "RESOLVED" : view === "closed" ? "CLOSED" : "open";
  const result = await adminGet<AdminTicketsOut>("/support/tickets", { status, view: VIEWS[view], priority, cursor, limit: 50 });

  return (
    <div>
      <PageHeader title={t("title")}>
        <form action="/support" className="flex gap-2 text-sm">
          <input type="hidden" name="view" value={view} />
          <select name="priority" defaultValue={priority ?? ""} className="rounded-md border border-border px-2 py-1.5" aria-label={t("priority")}>
            <option value="">{t("anyPriority")}</option>
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {p}
              </option>
            ))}
          </select>
          <button type="submit" className="rounded-md border border-border px-3 py-1.5 hover:bg-primary-container">
            {t("filter")}
          </button>
        </form>
      </PageHeader>
      <nav aria-label={t("views")} className="mb-4 flex flex-wrap gap-1 border-b border-border">
        {(Object.keys(VIEWS) as View[]).map((key) => (
          <Link
            key={key}
            href={`/support?view=${key}`}
            aria-current={key === view ? "page" : undefined}
            className="-mb-px border-b-2 border-transparent px-3 py-2 text-sm aria-[current=page]:border-primary aria-[current=page]:font-medium"
          >
            {t(`view.${key}`)}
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
                <th className="p-2">{t("subject")}</th>
                <th className="p-2">{t("requester")}</th>
                <th className="p-2">{t("type")}</th>
                <th className="p-2">{t("priority")}</th>
                <th className="p-2">{t("status")}</th>
                <th className="p-2">{t("sla")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((k) => (
                <tr key={k.id} className="border-b border-border hover:bg-primary-container">
                  <td className="p-2">
                    <Link href={`/support/${k.id}`} className="font-mono text-primary underline">
                      {k.reference}
                    </Link>
                  </td>
                  <td className="p-2">{k.subject}</td>
                  <td className="p-2">
                    {k.requester_name ?? k.requester_phone} · {k.requester_role}
                  </td>
                  <td className="p-2">{k.ticket_type}</td>
                  <td className="p-2">{k.priority}</td>
                  <td className="p-2">
                    <StatusChip status={k.status} />
                  </td>
                  <td className={`p-2 ${k.sla_breached ? "font-medium text-error" : ""}`}>
                    {formatDateTime(k.sla_due_at)}
                    {k.sla_breached && ` · ${t("breached")}`}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {result.data.next_cursor && (
            <p className="mt-4 text-sm">
              <Link
                className="text-primary underline"
                href={`/support?${new URLSearchParams({ view, ...(priority ? { priority } : {}), cursor: result.data.next_cursor })}`}
              >
                {t("more")}
              </Link>
            </p>
          )}
        </>
      )}
    </div>
  );
}
