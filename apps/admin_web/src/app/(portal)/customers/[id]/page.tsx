import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound, redirect } from "next/navigation";

import { CustomerStatusAction } from "@/components/admin/customer-actions";
import { Denied, Facts, PageHeader, Panel, ProblemPanel, StatusChip, formatDateTime, formatMoney } from "@/components/admin/ui";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { CustomerDetailOut } from "@/lib/shared/ops-types";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** AS-17 customer detail (API-221…223). */
export default async function CustomerPage({ params }: PageProps<"/customers/[id]">) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("customers.view")) return <Denied />;
  const t = await getTranslations("customer");
  const result = await adminGet<CustomerDetailOut>(`/customers/${id}`);
  if (!result.ok) {
    return (
      <div>
        <PageHeader title={t("title")} />
        <ProblemPanel problem={result.problem} />
      </div>
    );
  }
  const d = result.data;
  const c = d.customer;
  return (
    <div className="max-w-6xl">
      <p className="mb-2 text-sm">
        <Link href="/customers" className="text-primary underline">
          {t("back")}
        </Link>
      </p>
      <PageHeader title={c.full_name ?? t("noName")}>
        <div className="flex items-center gap-3">
          <StatusChip status={c.status} />
          {admin.permissions.includes("customers.suspend") && <CustomerStatusAction customerId={c.user_id} status={c.status} />}
        </div>
      </PageHeader>
      <div className="grid gap-6 md:grid-cols-2">
        <Panel title={t("profile")}>
          <Facts
            rows={[
              [t("phone"), c.phone_e164],
              [t("email"), c.email],
              [t("language"), c.language_code],
              [t("type"), c.customer_type],
              [t("account"), c.account_status],
              [t("suspendedReason"), c.suspended_reason],
              [t("lastLogin"), formatDateTime(c.last_login_at)],
              [t("registered"), formatDateTime(c.created_at)],
            ]}
          />
        </Panel>
        <Panel title={t("summary")}>
          <Facts
            rows={[
              [t("balanceOwed"), formatMoney(d.balance_owed.amount)],
              [t("completedTrips"), c.completed_trips],
              [t("rating"), c.rating_avg !== null ? `${c.rating_avg.toFixed(2)} (${c.rating_count})` : "—"],
            ]}
          />
        </Panel>
      </div>
      <Panel title={t("trips")}>
        {d.trips.items.length === 0 ? (
          <p className="text-sm text-text-secondary">{t("none")}</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {d.trips.items.map((trip) => (
              <li key={trip.id}>
                <Link href={`/trips/${trip.id}`} className="font-mono text-primary underline">
                  {trip.reference}
                </Link>{" "}
                · {trip.status} · {trip.vehicle_category} · {formatMoney(trip.total.amount)} · {formatDateTime(trip.requested_at)}
              </li>
            ))}
          </ul>
        )}
      </Panel>
      <div className="grid gap-6 md:grid-cols-2">
        <Panel title={t("payments")}>
          {d.payments.length === 0 ? (
            <p className="text-sm text-text-secondary">{t("none")}</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {d.payments.map((p) => (
                <li key={p.id}>
                  {p.purpose} · {p.method} · {formatMoney(p.amount_santim)} · {p.status}
                </li>
              ))}
            </ul>
          )}
        </Panel>
        <Panel title={t("tickets")}>
          {d.tickets.length === 0 ? (
            <p className="text-sm text-text-secondary">{t("none")}</p>
          ) : (
            <ul className="space-y-1 text-sm">
              {d.tickets.map((k) => (
                <li key={k.id}>
                  <span className="font-mono">{k.reference}</span> · {k.priority} · {k.status} · {k.subject}
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>
      <Panel title={t("ratings")}>
        {d.ratings_given.length + d.ratings_received.length === 0 ? (
          <p className="text-sm text-text-secondary">{t("none")}</p>
        ) : (
          <ul className="space-y-1 text-sm">
            {[...d.ratings_given.map((r) => ({ r, dir: t("given") })), ...d.ratings_received.map((r) => ({ r, dir: t("received") }))].map(({ r, dir }) => (
              <li key={r.id}>
                {dir}: {"★".repeat(r.stars)} {r.tags.join(", ")} {r.comment ? `· ${r.comment}` : ""}
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </div>
  );
}
