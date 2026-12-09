import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound, redirect } from "next/navigation";

import { AssignTrip, CancelTrip, PodOverride } from "@/components/admin/trip-actions";
import { Denied, Facts, PageHeader, Panel, ProblemPanel, StatusChip, formatDateTime, formatMoney } from "@/components/admin/ui";
import { activeCities, adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { AdminTripDetailOut, CancellationOptionsOut, MoneyOut } from "@/lib/shared/ops-types";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const ASSIGNABLE = new Set(["SEARCHING", "DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP"]);
const POD_OVERRIDABLE = new Set(["ARRIVED_AT_DROPOFF", "DELIVERY_FAILED"]);

const money = (m: MoneyOut | null | undefined) => formatMoney(m?.amount);

/** AS-14 trip detail (API-251) with the operations actions (API-253…255). */
export default async function TripPage({ params }: PageProps<"/trips/[id]">) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("trips.view")) return <Denied />;
  const t = await getTranslations("trip");
  const can = (p: string) => admin.permissions.includes(p);
  const [result, cities] = await Promise.all([adminGet<AdminTripDetailOut>(`/trips/${id}`), activeCities()]);
  if (!result.ok) {
    return (
      <div>
        <PageHeader title={t("title")} />
        <ProblemPanel problem={result.problem} />
      </div>
    );
  }
  const d = result.data;
  const trip = d.trip;
  const options = can("trips.cancel") ? await adminGet<CancellationOptionsOut>(`/trips/${id}/cancellation`) : null;
  const cityName = cities.find((c) => c.id === d.city_id)?.name_en ?? "—";
  const person = (p: { full_name: string | null; phone: string } | null) => (p ? `${p.full_name ?? "—"} · ${p.phone}` : "—");

  return (
    <div className="max-w-6xl">
      <p className="mb-2 text-sm">
        <Link href="/trips" className="text-primary underline">
          {t("back")}
        </Link>
      </p>
      <PageHeader title={trip.reference}>
        <StatusChip status={trip.status} />
      </PageHeader>

      {(can("trips.cancel") || can("trips.dispatch") || can("trips.pod_override")) && (
        <Panel title={t("actions")}>
          <div className="flex flex-wrap items-start gap-3">
            {can("trips.dispatch") && ASSIGNABLE.has(trip.status) && <AssignTrip tripId={id} reassign={trip.status !== "SEARCHING"} />}
            {can("trips.pod_override") && POD_OVERRIDABLE.has(trip.status) && <PodOverride tripId={id} />}
            {options?.ok && options.data.allowed && <CancelTrip tripId={id} options={options.data} />}
          </div>
          {d.fit_override_by && (
            <p className="mt-3 rounded-md bg-amber-50 p-2 text-sm">{t("fitOverridden", { reason: d.fit_override_reason ?? "" })}</p>
          )}
        </Panel>
      )}

      <div className="grid gap-6 md:grid-cols-2">
        <Panel title={t("summary")}>
          <Facts
            rows={[
              [t("city"), cityName],
              [t("service"), trip.service_type.name_en],
              [t("vehicle"), trip.vehicle_category.name_en],
              [t("orderReference"), trip.customer_order_reference],
              [t("pickup"), `${trip.pickup.address_text}${trip.pickup.landmark_note ? ` (${trip.pickup.landmark_note})` : ""}`],
              [t("dropoff"), `${trip.dropoff.address_text}${trip.dropoff.landmark_note ? ` (${trip.dropoff.landmark_note})` : ""}`],
              [t("helpers"), trip.helpers_count],
              [t("payment"), `${trip.payment.method} · ${trip.payment.status}`],
            ]}
          />
        </Panel>
        <Panel title={t("parties")}>
          <Facts
            rows={[
              [
                t("customer"),
                can("customers.view") ? (
                  <Link href={`/customers/${d.customer.id}`} className="text-primary underline">
                    {person(d.customer)}
                  </Link>
                ) : (
                  person(d.customer)
                ),
              ],
              [
                t("driver"),
                d.driver ? (
                  <Link href={`/drivers/${d.driver.id}`} className="text-primary underline">
                    {person(d.driver)}
                  </Link>
                ) : (
                  "—"
                ),
              ],
              [t("receiver"), `${trip.receiver.name} · ${trip.receiver.phone}`],
              [t("cancelledBy"), d.cancelled_by ? `${d.cancelled_by} · ${d.cancel_reason_code ?? ""} ${d.cancel_reason_note ?? ""}` : null],
            ]}
          />
        </Panel>
      </div>

      <Panel title={t("money")}>
        <Facts
          rows={[
            [t("quoted"), money(d.money.quoted_total)],
            [t("waitingFee"), money(d.money.waiting_fee)],
            [t("adjustment"), money(d.money.adjustment)],
            [t("discount"), money(d.money.discount)],
            [t("cancellationFee"), money(d.money.cancellation_fee)],
            [t("priorBalance"), money(d.money.prior_balance)],
            [t("finalTotal"), money(d.money.final_total)],
            [t("commission"), money(d.money.commission)],
            [t("driverEarning"), money(d.money.driver_earning)],
          ]}
        />
      </Panel>

      <Panel title={t("timeline")}>
        <table className="w-full border-collapse text-sm">
          <thead>
            <tr className="border-b border-border text-left">
              <th className="p-2">{t("at")}</th>
              <th className="p-2">{t("status")}</th>
              <th className="p-2">{t("actor")}</th>
              <th className="p-2">{t("reason")}</th>
            </tr>
          </thead>
          <tbody>
            {d.timeline.map((e, i) => (
              <tr key={`${e.at}-${i}`} className="border-b border-border">
                <td className="p-2">{formatDateTime(e.at)}</td>
                <td className="p-2">
                  {e.from_status ?? "—"} → {e.to_status}
                </td>
                <td className="p-2">{e.actor_type}</td>
                <td className="p-2">{[e.reason_code, e.note].filter(Boolean).join(" · ") || "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Panel>

      {d.proofs.length > 0 && (
        <Panel title={t("proofs")}>
          <ul className="space-y-1 text-sm">
            {d.proofs.map((p) => (
              <li key={`${p.proof_type}-${p.at}`}>
                <span className="font-medium">{p.proof_type}</span> · {p.method} · {p.receiver_name ?? "—"} · {formatDateTime(p.at)}
                {p.distance_to_stop_m !== null && ` · ${p.distance_to_stop_m} m`}
                {p.override_reason && <span className="block text-text-secondary">{t("override", { reason: p.override_reason })}</span>}
              </li>
            ))}
          </ul>
        </Panel>
      )}

      <Panel title={t("offers")}>
        {d.offers.length === 0 ? (
          <p className="text-sm text-text-secondary">{t("none")}</p>
        ) : (
          <table className="w-full border-collapse text-sm">
            <thead>
              <tr className="border-b border-border text-left">
                <th className="p-2">{t("round")}</th>
                <th className="p-2">{t("driver")}</th>
                <th className="p-2 text-right">{t("distance")}</th>
                <th className="p-2">{t("status")}</th>
                <th className="p-2">{t("sent")}</th>
              </tr>
            </thead>
            <tbody>
              {d.offers.map((o) => (
                <tr key={o.id} className="border-b border-border">
                  <td className="p-2">
                    {o.round}.{o.rank_in_round}
                  </td>
                  <td className="p-2">
                    <Link href={`/drivers/${o.driver_id}`} className="font-mono text-primary underline">
                      {o.driver_id.slice(0, 8)}
                    </Link>
                  </td>
                  <td className="p-2 text-right">{(o.pickup_distance_m / 1000).toFixed(1)} km</td>
                  <td className="p-2">
                    {o.status}
                    {o.decline_reason ? ` · ${o.decline_reason}` : ""}
                  </td>
                  <td className="p-2">{formatDateTime(o.sent_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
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
                  {p.purpose} · {p.method} · {formatMoney(p.amount_santim)} · {p.status} · {formatDateTime(p.created_at)}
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
                  <span className="font-mono">{k.reference}</span> · {k.ticket_type} · {k.priority} · {k.status} · {k.subject}
                </li>
              ))}
            </ul>
          )}
        </Panel>
      </div>

      {d.postings.length > 0 && (
        <Panel title={t("postings")}>
          <ul className="space-y-2 text-sm">
            {d.postings.map((p) => (
              <li key={p.transaction_id}>
                <span className="font-medium">{p.tx_type}</span> · {p.description}
                <ul className="ml-4 text-text-secondary">
                  {p.lines.map((l, i) => (
                    <li key={i}>
                      {l.account_type}: {formatMoney(l.amount)}
                    </li>
                  ))}
                </ul>
              </li>
            ))}
          </ul>
        </Panel>
      )}
    </div>
  );
}
