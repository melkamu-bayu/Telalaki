import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { AdjustmentDecision, GenerateBatch, ProposeAdjustment } from "@/components/admin/finance-actions";
import { Denied, Pagination, PageHeader, ProblemPanel, StatusChip, formatDate, formatDateTime, formatMoney, offsetParam, param } from "@/components/admin/ui";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { AdjustmentsOut, BatchesOut, CashReconciliationOut, PaymentsOut } from "@/lib/shared/finance-types";

const TABS = ["payouts", "adjustments", "payments", "cash"] as const;
type Tab = (typeof TABS)[number];
const LIMIT = 50;
const DATE = /^\d{4}-\d{2}-\d{2}$/;
const CODE = /^[A-Z_]{3,20}$/;

/** AS-20…24 finance (API-270…284): global finance roles only; the backend enforces it. */
export default async function FinancePage({ searchParams }: PageProps<"/finance">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("finance.view")) return <Denied />;
  const t = await getTranslations("finance");
  const sp = await searchParams;
  const tabParam = param(sp.tab);
  const tab: Tab = TABS.includes(tabParam as Tab) ? (tabParam as Tab) : "payouts";
  const offset = offsetParam(sp.offset);
  const can = (p: string) => admin.permissions.includes(p);

  return (
    <div>
      <PageHeader title={t("title")} />
      <nav aria-label={t("tabs")} className="mb-4 flex gap-1 border-b border-border">
        {TABS.map((key) => (
          <Link
            key={key}
            href={`/finance?tab=${key}`}
            aria-current={key === tab ? "page" : undefined}
            className="-mb-px border-b-2 border-transparent px-3 py-2 text-sm aria-[current=page]:border-primary aria-[current=page]:font-medium"
          >
            {t(`tab.${key}`)}
          </Link>
        ))}
      </nav>
      {tab === "payouts" && <Batches offset={offset} canGenerate={can("finance.payouts")} />}
      {tab === "adjustments" && (
        <Adjustments
          offset={offset}
          status={param(sp.status)}
          canPropose={can("finance.adjust")}
          canDecide={can("finance.approve")}
          adminId={admin.id}
        />
      )}
      {tab === "payments" && (
        <Payments
          offset={offset}
          method={CODE.test(param(sp.method) ?? "") ? param(sp.method) : undefined}
          status={CODE.test(param(sp.status) ?? "") ? param(sp.status) : undefined}
        />
      )}
      {tab === "cash" && (
        <Cash
          offset={offset}
          from={DATE.test(param(sp.from) ?? "") ? param(sp.from) : undefined}
          to={DATE.test(param(sp.to) ?? "") ? param(sp.to) : undefined}
          state={["OK", "WARNING", "BLOCKED"].find((s) => s === param(sp.state))}
        />
      )}
    </div>
  );
}

async function Batches({ offset, canGenerate }: { offset: number; canGenerate: boolean }) {
  const t = await getTranslations("finance");
  const result = await adminGet<BatchesOut>("/finance/payout-batches", { limit: LIMIT, offset });
  return (
    <>
      <div className="mb-4 flex items-start justify-between gap-4">
        <p className="max-w-3xl text-sm text-text-secondary">{t("manualBank")}</p>
        {canGenerate && <GenerateBatch />}
      </div>
      {!result.ok ? (
        <ProblemPanel problem={result.problem} />
      ) : result.data.items.length === 0 ? (
        <p className="text-text-secondary">{t("noBatches")}</p>
      ) : (
        <>
          <table className="w-full border-collapse bg-white text-sm">
            <thead>
              <tr className="border-b border-border text-left">
                <th className="p-2">{t("period")}</th>
                <th className="p-2">{t("status")}</th>
                <th className="p-2 text-right">{t("payouts")}</th>
                <th className="p-2 text-right">{t("total")}</th>
                <th className="p-2">{t("created")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((b) => (
                <tr key={b.id} className="border-b border-border hover:bg-primary-container">
                  <td className="p-2">
                    <Link href={`/finance/batches/${b.id}`} className="text-primary underline">
                      {formatDate(b.period_start)} – {formatDate(b.period_end)}
                    </Link>
                  </td>
                  <td className="p-2">
                    <StatusChip status={b.status} />
                  </td>
                  <td className="p-2 text-right">{b.payout_count}</td>
                  <td className="p-2 text-right">{formatMoney(b.total.amount)}</td>
                  <td className="p-2">{formatDateTime(b.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination basePath="/finance" query={{ tab: "payouts" }} offset={offset} limit={LIMIT} total={result.data.total} />
        </>
      )}
    </>
  );
}

async function Adjustments({
  offset,
  status,
  canPropose,
  canDecide,
  adminId,
}: {
  offset: number;
  status?: string;
  canPropose: boolean;
  canDecide: boolean;
  adminId: string;
}) {
  const t = await getTranslations("finance");
  const s = ["PROPOSED", "APPROVED", "REJECTED"].find((x) => x === status);
  const result = await adminGet<AdjustmentsOut>("/finance/adjustments", { status: s, limit: LIMIT, offset });
  return (
    <>
      <div className="mb-4 flex flex-wrap items-start justify-between gap-4">
        <nav aria-label={t("status")} className="flex gap-2 text-sm">
          {[undefined, "PROPOSED", "APPROVED", "REJECTED"].map((x) => (
            <Link
              key={x ?? "all"}
              href={x ? `/finance?tab=adjustments&status=${x}` : "/finance?tab=adjustments"}
              aria-current={x === s ? "page" : undefined}
              className="rounded-md border border-border px-2 py-1 aria-[current=page]:bg-primary aria-[current=page]:text-white"
            >
              {x ? t(`adjustmentStatus.${x}`) : t("all")}
            </Link>
          ))}
        </nav>
        {canPropose && <ProposeAdjustment />}
      </div>
      <p className="mb-3 text-sm text-text-secondary">{t("makerChecker")}</p>
      {!result.ok ? (
        <ProblemPanel problem={result.problem} />
      ) : result.data.items.length === 0 ? (
        <p className="text-text-secondary">{t("noAdjustments")}</p>
      ) : (
        <>
          <table className="w-full border-collapse bg-white text-sm">
            <thead>
              <tr className="border-b border-border text-left">
                <th className="p-2">{t("created")}</th>
                <th className="p-2">{t("account")}</th>
                <th className="p-2">{t("userId")}</th>
                <th className="p-2 text-right">{t("amount")}</th>
                <th className="p-2">{t("reason")}</th>
                <th className="p-2">{t("status")}</th>
                <th className="p-2">{t("decision")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((a) => (
                <tr key={a.id} className="border-b border-border align-top">
                  <td className="p-2">{formatDateTime(a.created_at)}</td>
                  <td className="p-2">{t(`accounts.${a.account_type}`)}</td>
                  <td className="p-2 font-mono text-xs">{a.user_id}</td>
                  <td className="p-2 text-right">{formatMoney(a.amount)}</td>
                  <td className="p-2">
                    {a.reason}
                    {a.trip_id && (
                      <Link href={`/trips/${a.trip_id}`} className="ml-1 text-primary underline">
                        {t("trip")}
                      </Link>
                    )}
                  </td>
                  <td className="p-2">{t(`adjustmentStatus.${a.status}`)}</td>
                  <td className="p-2">
                    {a.status === "PROPOSED" && canDecide && a.requested_by !== adminId ? (
                      <AdjustmentDecision adjustmentId={a.id} />
                    ) : a.status === "PROPOSED" ? (
                      <span className="text-text-secondary">{a.requested_by === adminId ? t("yoursAwaiting") : t("awaiting")}</span>
                    ) : (
                      <span className="text-text-secondary">
                        {formatDateTime(a.decided_at)}
                        {a.decision_note ? ` · ${a.decision_note}` : ""}
                      </span>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination basePath="/finance" query={{ tab: "adjustments", status: s }} offset={offset} limit={LIMIT} total={result.data.total} />
        </>
      )}
    </>
  );
}

async function Payments({ offset, method, status }: { offset: number; method?: string; status?: string }) {
  const t = await getTranslations("finance");
  const result = await adminGet<PaymentsOut>("/finance/payments", { method, status, limit: LIMIT, offset });
  return (
    <>
      <form action="/finance" className="mb-4 flex flex-wrap gap-2 text-sm" role="search">
        <input type="hidden" name="tab" value="payments" />
        <select name="method" defaultValue={method ?? ""} className="rounded-md border border-border px-2 py-1.5" aria-label={t("method")}>
          <option value="">{t("anyMethod")}</option>
          {["CASH", "CHAPA", "TELEBIRR", "MPESA"].map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <select name="status" defaultValue={status ?? ""} className="rounded-md border border-border px-2 py-1.5" aria-label={t("status")}>
          <option value="">{t("anyStatus")}</option>
          {["PENDING", "PROCESSING", "SUCCEEDED", "FAILED", "CANCELLED", "EXPIRED"].map((m) => (
            <option key={m} value={m}>
              {m}
            </option>
          ))}
        </select>
        <button type="submit" className="rounded-md border border-border px-3 py-1.5 hover:bg-primary-container">
          {t("filter")}
        </button>
      </form>
      {!result.ok ? (
        <ProblemPanel problem={result.problem} />
      ) : result.data.items.length === 0 ? (
        <p className="text-text-secondary">{t("noPayments")}</p>
      ) : (
        <>
          <table className="w-full border-collapse bg-white text-sm">
            <thead>
              <tr className="border-b border-border text-left">
                <th className="p-2">{t("created")}</th>
                <th className="p-2">{t("purpose")}</th>
                <th className="p-2">{t("method")}</th>
                <th className="p-2 text-right">{t("amount")}</th>
                <th className="p-2">{t("status")}</th>
                <th className="p-2">{t("trip")}</th>
              </tr>
            </thead>
            <tbody>
              {result.data.items.map((p) => (
                <tr key={p.id} className="border-b border-border">
                  <td className="p-2">{formatDateTime(p.created_at)}</td>
                  <td className="p-2">{p.purpose}</td>
                  <td className="p-2">{p.method}</td>
                  <td className="p-2 text-right">{formatMoney(p.amount_santim)}</td>
                  <td className="p-2">
                    {p.status}
                    {p.failure_code ? ` · ${p.failure_code}` : ""}
                  </td>
                  <td className="p-2">
                    {p.trip_id ? (
                      <Link href={`/trips/${p.trip_id}`} className="text-primary underline">
                        {t("open")}
                      </Link>
                    ) : (
                      "—"
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          <Pagination basePath="/finance" query={{ tab: "payments", method, status }} offset={offset} limit={LIMIT} total={result.data.total} />
        </>
      )}
    </>
  );
}

async function Cash({ offset, from, to, state }: { offset: number; from?: string; to?: string; state?: string }) {
  const t = await getTranslations("finance");
  const result = await adminGet<CashReconciliationOut>("/finance/cash-reconciliation", { from, to, state, limit: 100, offset });
  return (
    <>
      <form action="/finance" className="mb-4 flex flex-wrap items-center gap-2 text-sm" role="search">
        <input type="hidden" name="tab" value="cash" />
        <label>
          {t("from")} <input type="date" name="from" defaultValue={from ?? ""} className="rounded-md border border-border px-2 py-1" />
        </label>
        <label>
          {t("to")} <input type="date" name="to" defaultValue={to ?? ""} className="rounded-md border border-border px-2 py-1" />
        </label>
        <select name="state" defaultValue={state ?? ""} className="rounded-md border border-border px-2 py-1.5" aria-label={t("walletState")}>
          <option value="">{t("anyState")}</option>
          {["OK", "WARNING", "BLOCKED"].map((s) => (
            <option key={s} value={s}>
              {t(`walletStates.${s}`)}
            </option>
          ))}
        </select>
        <button type="submit" className="rounded-md border border-border px-3 py-1.5 hover:bg-primary-container">
          {t("filter")}
        </button>
      </form>
      {!result.ok ? (
        <ProblemPanel problem={result.problem} />
      ) : (
        <>
          <p className="mb-2 text-sm text-text-secondary">
            {t("cashRange", { from: formatDateTime(result.data.start), to: formatDateTime(result.data.end) })}
          </p>
          {result.data.items.length === 0 ? (
            <p className="text-text-secondary">{t("noCash")}</p>
          ) : (
            <>
              <div className="overflow-x-auto">
                <table className="w-full border-collapse bg-white text-sm">
                  <thead>
                    <tr className="border-b border-border text-left">
                      <th className="p-2">{t("driver")}</th>
                      <th className="p-2 text-right">{t("cashTrips")}</th>
                      <th className="p-2 text-right">{t("cashCollected")}</th>
                      <th className="p-2 text-right">{t("commissionOnCash")}</th>
                      <th className="p-2 text-right">{t("digitalEarnings")}</th>
                      <th className="p-2 text-right">{t("payouts")}</th>
                      <th className="p-2 text-right">{t("adjustments")}</th>
                      <th className="p-2 text-right">{t("balance")}</th>
                      <th className="p-2">{t("walletState")}</th>
                    </tr>
                  </thead>
                  <tbody>
                    {result.data.items.map((r) => (
                      <tr key={r.driver_id} className="border-b border-border">
                        <td className="p-2">
                          <Link href={`/drivers/${r.driver_id}`} className="text-primary underline">
                            {r.full_name ?? r.phone}
                          </Link>
                        </td>
                        <td className="p-2 text-right">{r.cash_trips}</td>
                        <td className="p-2 text-right">{formatMoney(r.cash_collected.amount)}</td>
                        <td className="p-2 text-right">{formatMoney(r.commission_on_cash_trips.amount)}</td>
                        <td className="p-2 text-right">{formatMoney(r.digital_earnings.amount)}</td>
                        <td className="p-2 text-right">{formatMoney(r.payouts.amount)}</td>
                        <td className="p-2 text-right">{formatMoney(r.adjustments.amount)}</td>
                        <td className={`p-2 text-right font-medium ${r.balance.amount < 0 ? "text-error" : ""}`}>{formatMoney(r.balance.amount)}</td>
                        <td className="p-2">{t(`walletStates.${r.wallet_state}`)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
              <Pagination basePath="/finance" query={{ tab: "cash", from, to, state }} offset={offset} limit={100} total={result.data.total} />
            </>
          )}
        </>
      )}
    </>
  );
}
