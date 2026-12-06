"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, type FormEvent, type ReactNode } from "react";

import { adminWrite } from "@/lib/client/admin";
import type { Problem } from "@/lib/shared/problem";

import { ErrorText, MIN_REASON, dangerButton, input, plainButton, primaryButton, useAdminProblemText } from "./review-actions";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
type Attempt = () => Promise<{ ok: true } | { ok: false; problem: Problem }>;

/**
 * Runs finance writes. When the Admin API answers REAUTH_REQUIRED (DOC-10 §2) the admin
 * enters a current authenticator code; the action is retried once the code is accepted.
 */
function useFinanceWrite() {
  const router = useRouter();
  const t = useTranslations("finance");
  const problemText = useAdminProblemText();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [pending, setPending] = useState<Attempt | null>(null);
  const [code, setCode] = useState("");

  async function attempt(fn: Attempt): Promise<boolean> {
    setBusy(true);
    setError(null);
    const result = await fn();
    setBusy(false);
    if (result.ok) {
      setPending(null);
      router.refresh();
      return true;
    }
    if (result.problem.status === 401) router.replace("/login?reason=expired");
    else if (result.problem.code === "REAUTH_REQUIRED") setPending(() => fn);
    else setError(problemText(result.problem));
    return false;
  }

  async function confirm(e: FormEvent) {
    e.preventDefault();
    if (!pending || !/^\d{6}$/.test(code)) return;
    setBusy(true);
    setError(null);
    let ok = false;
    try {
      const res = await fetch("/bff/auth/step-up", {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-Telalaki-CSRF": "1" },
        body: JSON.stringify({ code }),
      });
      ok = res.ok;
      if (!ok) {
        const p = ((await res.json().catch(() => null)) ?? {}) as Partial<Problem>;
        setError(problemText({ ...p, status: res.status, code: typeof p.code === "string" ? p.code : "UNEXPECTED_RESPONSE" }));
      }
    } catch {
      setError(problemText({ status: 0, code: "NETWORK_ERROR" }));
    }
    setBusy(false);
    setCode("");
    if (ok) await attempt(pending);
  }

  const stepUp: ReactNode = pending ? (
    <form onSubmit={confirm} className="mt-2 flex flex-wrap items-end gap-2 rounded-md border border-warning bg-amber-50 p-3 text-sm">
      <label>
        {t("stepUp")}
        <input
          className={`${input} ml-2 w-28 font-mono`}
          inputMode="numeric"
          autoComplete="one-time-code"
          pattern="\d{6}"
          maxLength={6}
          value={code}
          onChange={(e) => setCode(e.target.value.replace(/\D/g, ""))}
          required
          autoFocus
        />
      </label>
      <button type="submit" className={primaryButton} disabled={busy || code.length !== 6}>
        {t("confirmCode")}
      </button>
      <button type="button" className={plainButton} onClick={() => setPending(null)}>
        {t("close")}
      </button>
    </form>
  ) : null;

  const write = (method: "POST" | "PATCH", path: string, body: unknown = {}) =>
    attempt(async () => {
      const r = await adminWrite(method, path, body);
      return r.ok ? { ok: true } : { ok: false, problem: r.problem };
    });
  return { busy, error, write, attempt, stepUp };
}

/** API-280: build the DRAFT batch for last week now (normally the Monday job does it). */
export function GenerateBatch() {
  const t = useTranslations("finance");
  const w = useFinanceWrite();
  return (
    <div>
      <button type="button" className={plainButton} disabled={w.busy} onClick={() => w.write("POST", "finance/payout-batches")}>
        {t("generate")}
      </button>
      <ErrorText>{w.error}</ErrorText>
    </div>
  );
}

/** API-282/283: approve (checker), cancel, execute (step-up) and the transfer file (step-up). */
export function BatchActions({
  batchId,
  status,
  canApprove,
  canPay,
}: {
  batchId: string;
  status: string;
  canApprove: boolean;
  canPay: boolean;
}) {
  const t = useTranslations("finance");
  const w = useFinanceWrite();
  const [cancelling, setCancelling] = useState(false);
  const [reason, setReason] = useState("");

  const download = () =>
    w.attempt(async () => {
      let res: Response;
      try {
        res = await fetch(`/bff/finance/transfer-file/${batchId}`, {
          method: "POST",
          credentials: "same-origin",
          headers: { "X-Telalaki-CSRF": "1" },
        });
      } catch {
        return { ok: false, problem: { status: 0, code: "NETWORK_ERROR" } };
      }
      if (!res.ok) {
        const p = ((await res.json().catch(() => null)) ?? {}) as Partial<Problem>;
        return { ok: false, problem: { ...p, status: res.status, code: typeof p.code === "string" ? p.code : "UNEXPECTED_RESPONSE" } };
      }
      const url = URL.createObjectURL(await res.blob());
      const a = document.createElement("a");
      a.href = url;
      a.download = `payouts-${batchId}.csv`;
      a.click();
      URL.revokeObjectURL(url);
      return { ok: true };
    });

  return (
    <div className="space-y-2">
      <div className="flex flex-wrap gap-2">
        {canApprove && status === "DRAFT" && (
          <button type="button" className={primaryButton} disabled={w.busy} onClick={() => w.write("POST", `finance/payout-batches/${batchId}/approve`)}>
            {t("approveBatch")}
          </button>
        )}
        {canPay && status === "APPROVED" && (
          <button type="button" className={primaryButton} disabled={w.busy} onClick={() => w.write("POST", `finance/payout-batches/${batchId}/execute`)}>
            {t("execute")}
          </button>
        )}
        {canPay && status === "PROCESSING" && (
          <button type="button" className={plainButton} disabled={w.busy} onClick={download}>
            {t("download")}
          </button>
        )}
        {canPay && (status === "DRAFT" || status === "APPROVED") && !cancelling && (
          <button type="button" className={dangerButton} onClick={() => setCancelling(true)}>
            {t("cancelBatch")}
          </button>
        )}
      </div>
      {cancelling && (
        <form
          className="space-y-2 rounded-md border border-error p-3"
          onSubmit={async (e) => {
            e.preventDefault();
            if (await w.write("POST", `finance/payout-batches/${batchId}/cancel`, { reason: reason.trim() })) setCancelling(false);
          }}
        >
          <label className="block text-sm">
            {t("cancelReason")}
            <textarea className={`${input} mt-1 block w-full`} value={reason} onChange={(e) => setReason(e.target.value)} minLength={5} maxLength={300} required />
          </label>
          <div className="flex gap-2">
            <button type="submit" className={dangerButton} disabled={w.busy || reason.trim().length < 5}>
              {t("confirmCancelBatch")}
            </button>
            <button type="button" className={plainButton} onClick={() => setCancelling(false)}>
              {t("close")}
            </button>
          </div>
        </form>
      )}
      {w.stepUp}
      <ErrorText>{w.error}</ErrorText>
    </div>
  );
}

/** API-284: what the bank did with one payout of a processing batch. */
export function PayoutResult({ payoutId }: { payoutId: string }) {
  const t = useTranslations("finance");
  const w = useFinanceWrite();
  const [outcome, setOutcome] = useState<"SUCCEEDED" | "FAILED" | null>(null);
  const [text, setText] = useState("");
  if (!outcome) {
    return (
      <div className="flex gap-2">
        <button type="button" className={plainButton} onClick={() => setOutcome("SUCCEEDED")}>
          {t("paid")}
        </button>
        <button type="button" className={plainButton} onClick={() => setOutcome("FAILED")}>
          {t("failed")}
        </button>
      </div>
    );
  }
  const succeeded = outcome === "SUCCEEDED";
  return (
    <form
      className="flex flex-wrap items-end gap-2"
      onSubmit={async (e) => {
        e.preventDefault();
        const body = succeeded ? { outcome, bank_reference: text.trim() } : { outcome, failure_reason: text.trim() };
        if (await w.write("POST", `finance/payouts/${payoutId}/result`, body)) setOutcome(null);
      }}
    >
      <label className="text-sm">
        {succeeded ? t("bankReference") : t("failureReason")}
        <input className={`${input} ml-2 w-56`} value={text} onChange={(e) => setText(e.target.value)} minLength={3} maxLength={succeeded ? 64 : 300} required />
      </label>
      <button type="submit" className={succeeded ? primaryButton : dangerButton} disabled={w.busy || text.trim().length < 3}>
        {succeeded ? t("confirmPaid") : t("confirmFailed")}
      </button>
      <button type="button" className={plainButton} onClick={() => setOutcome(null)}>
        {t("close")}
      </button>
      <ErrorText>{w.error}</ErrorText>
    </form>
  );
}

/** API-278 (maker): a signed amount in birr; positive is in the user's favour. */
export function ProposeAdjustment() {
  const t = useTranslations("finance");
  const w = useFinanceWrite();
  const [open, setOpen] = useState(false);
  const [accountType, setAccountType] = useState<"DRIVER_WALLET" | "CUSTOMER_RECEIVABLE">("DRIVER_WALLET");
  const [userId, setUserId] = useState("");
  const [amount, setAmount] = useState("");
  const [reason, setReason] = useState("");
  const [tripId, setTripId] = useState("");
  const santim = Math.round(Number(amount) * 100);
  const valid =
    UUID.test(userId.trim()) &&
    Number.isFinite(santim) &&
    santim !== 0 &&
    Math.abs(santim) <= 100_000_000 &&
    reason.trim().length >= MIN_REASON &&
    (tripId.trim() === "" || UUID.test(tripId.trim()));
  if (!open) {
    return (
      <button type="button" className={plainButton} onClick={() => setOpen(true)}>
        {t("propose")}
      </button>
    );
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    const body = {
      account_type: accountType,
      user_id: userId.trim(),
      amount: santim,
      reason: reason.trim(),
      ...(tripId.trim() ? { trip_id: tripId.trim() } : {}),
    };
    if (await w.write("POST", "finance/adjustments", body)) {
      setOpen(false);
      setUserId("");
      setAmount("");
      setReason("");
      setTripId("");
    }
  }
  return (
    <form onSubmit={submit} className="space-y-3 rounded-md border border-border bg-white p-4">
      <h3 className="font-medium">{t("proposeTitle")}</h3>
      <label className="block text-sm">
        {t("account")}
        <select className={`${input} ml-2`} value={accountType} onChange={(e) => setAccountType(e.target.value as typeof accountType)}>
          <option value="DRIVER_WALLET">{t("accounts.DRIVER_WALLET")}</option>
          <option value="CUSTOMER_RECEIVABLE">{t("accounts.CUSTOMER_RECEIVABLE")}</option>
        </select>
      </label>
      <label className="block text-sm">
        {t("userId")}
        <input className={`${input} ml-2 w-96 font-mono`} value={userId} onChange={(e) => setUserId(e.target.value)} required />
      </label>
      <label className="block text-sm">
        {t("amount")}
        <input className={`${input} ml-2 w-36`} type="number" step="0.01" value={amount} onChange={(e) => setAmount(e.target.value)} required />
      </label>
      <p className="text-xs text-text-secondary">{t("amountHint")}</p>
      <label className="block text-sm">
        {t("tripOptional")}
        <input className={`${input} ml-2 w-96 font-mono`} value={tripId} onChange={(e) => setTripId(e.target.value)} />
      </label>
      <label className="block text-sm">
        {t("reason")}
        <textarea className={`${input} mt-1 block w-full`} value={reason} onChange={(e) => setReason(e.target.value)} minLength={MIN_REASON} maxLength={500} required />
      </label>
      <div className="flex gap-2">
        <button type="submit" className={primaryButton} disabled={!valid || w.busy}>
          {t("submitProposal")}
        </button>
        <button type="button" className={plainButton} onClick={() => setOpen(false)}>
          {t("close")}
        </button>
      </div>
      <ErrorText>{w.error}</ErrorText>
    </form>
  );
}

/** API-279 (checker): another admin approves (posts) or rejects a proposal. */
export function AdjustmentDecision({ adjustmentId }: { adjustmentId: string }) {
  const t = useTranslations("finance");
  const w = useFinanceWrite();
  const [note, setNote] = useState("");
  const body = note.trim().length >= 3 ? { note: note.trim() } : {};
  return (
    <div className="space-y-1">
      <div className="flex flex-wrap items-center gap-2">
        <input
          className={`${input} w-48`}
          value={note}
          onChange={(e) => setNote(e.target.value)}
          maxLength={300}
          placeholder={t("noteOptional")}
          aria-label={t("noteOptional")}
        />
        <button type="button" className={primaryButton} disabled={w.busy} onClick={() => w.write("POST", `finance/adjustments/${adjustmentId}/approve`, body)}>
          {t("approve")}
        </button>
        <button type="button" className={dangerButton} disabled={w.busy} onClick={() => w.write("POST", `finance/adjustments/${adjustmentId}/reject`, body)}>
          {t("reject")}
        </button>
      </div>
      <ErrorText>{w.error}</ErrorText>
    </div>
  );
}
