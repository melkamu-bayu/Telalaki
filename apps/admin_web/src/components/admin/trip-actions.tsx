"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { adminWrite } from "@/lib/client/admin";
import type { CancellationOptionsOut } from "@/lib/shared/ops-types";
import type { Problem } from "@/lib/shared/problem";

import { ErrorText, MIN_REASON, dangerButton, input, plainButton, primaryButton, useAdminProblemText } from "./review-actions";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const REASON_CODE = /^[A-Z][A-Z_]{2,39}$/;
const OVERRIDABLE = new Set([
  "WEIGHT_EXCEEDED",
  "ITEM_TOO_HEAVY",
  "ITEM_TOO_LARGE",
  "VOLUME_EXCEEDED",
  "TOO_MANY_PIECES",
  "HANDLING_NOT_SUPPORTED",
]);

/**
 * One (I) write (DOC-10 §5). The Idempotency-Key is kept while the input stays the same, so a
 * retry after a network error cannot cancel or assign twice; any change to the input takes a
 * new key, since the backend refuses a key reused with another body.
 */
function useIdempotentWrite() {
  const router = useRouter();
  const problemText = useAdminProblemText();
  const [key, setKey] = useState(() => crypto.randomUUID());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const changed = () => {
    setKey(crypto.randomUUID());
    setError(null);
  };
  async function run(path: string, body: unknown): Promise<Problem | null> {
    setBusy(true);
    setError(null);
    const result = await adminWrite("POST", path, body, undefined, key);
    setBusy(false);
    if (result.ok) {
      setKey(crypto.randomUUID());
      router.refresh();
      return null;
    }
    if (result.problem.status === 401) router.replace("/login?reason=expired");
    else setError(problemText(result.problem));
    return result.problem;
  }
  return { busy, error, changed, run };
}

/** API-254: cancel on behalf of a party, with a fee from 0 to the C3 amount. */
export function CancelTrip({ tripId, options }: { tripId: string; options: CancellationOptionsOut }) {
  const t = useTranslations("tripActions");
  const w = useIdempotentWrite();
  const [open, setOpen] = useState(false);
  const [onBehalfOf, setOnBehalfOf] = useState(options.on_behalf_of[0] ?? "PLATFORM");
  const [reasonCode, setReasonCode] = useState("");
  const [note, setNote] = useState("");
  const [fee, setFee] = useState("0");
  const maxBirr = options.max_fee.amount / 100;
  const feeSantim = Math.round(Number(fee) * 100);
  const valid =
    REASON_CODE.test(reasonCode) && note.trim().length >= 5 && Number.isFinite(feeSantim) && feeSantim >= 0 && feeSantim <= options.max_fee.amount;

  if (!open) {
    return (
      <button type="button" className={dangerButton} onClick={() => setOpen(true)}>
        {t("cancel")}
      </button>
    );
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    const problem = await w.run(`trips/${tripId}/cancel`, {
      on_behalf_of: onBehalfOf,
      reason_code: reasonCode,
      note: note.trim(),
      fee: { amount: feeSantim, currency: "ETB" },
    });
    if (!problem) setOpen(false);
  }
  return (
    <form onSubmit={submit} onChange={w.changed} className="space-y-3 rounded-md border border-error p-4">
      <h3 className="font-medium">{t("cancelTitle")}</h3>
      <label className="block text-sm">
        {t("onBehalfOf")}
        <select className={`${input} ml-2`} value={onBehalfOf} onChange={(e) => setOnBehalfOf(e.target.value)}>
          {options.on_behalf_of.map((o) => (
            <option key={o} value={o}>
              {t(`party.${o}`)}
            </option>
          ))}
        </select>
      </label>
      <label className="block text-sm">
        {t("reasonCode")}
        <input
          className={`${input} ml-2 w-64 font-mono`}
          value={reasonCode}
          onChange={(e) => setReasonCode(e.target.value.toUpperCase())}
          placeholder="CUSTOMER_REQUEST"
          maxLength={40}
          required
        />
      </label>
      <label className="block text-sm">
        {t("note")}
        <textarea className={`${input} mt-1 block w-full`} value={note} onChange={(e) => setNote(e.target.value)} minLength={5} maxLength={500} required />
      </label>
      <label className="block text-sm">
        {t("fee", { max: maxBirr.toFixed(2) })}
        <input
          className={`${input} ml-2 w-32`}
          type="number"
          min={0}
          max={maxBirr}
          step="0.01"
          value={fee}
          onChange={(e) => setFee(e.target.value)}
          required
        />
      </label>
      <div className="flex gap-2">
        <button type="submit" className={dangerButton} disabled={!valid || w.busy}>
          {t("confirmCancel")}
        </button>
        <button type="button" className={plainButton} onClick={() => setOpen(false)}>
          {t("close")}
        </button>
      </div>
      <ErrorText>{w.error}</ErrorText>
    </form>
  );
}

/**
 * API-253: assign or reassign. When the goods do not fit the driver's vehicle the backend
 * names the failing rules; the admin may override F2-F7 by ticking each one, never F1.
 */
export function AssignTrip({ tripId, reassign }: { tripId: string; reassign: boolean }) {
  const t = useTranslations("tripActions");
  const w = useIdempotentWrite();
  const [open, setOpen] = useState(false);
  const [driverId, setDriverId] = useState("");
  const [reason, setReason] = useState("");
  const [failing, setFailing] = useState<string[]>([]);
  const [overrides, setOverrides] = useState<string[]>([]);
  const valid = UUID.test(driverId.trim()) && reason.trim().length >= MIN_REASON;

  if (!open) {
    return (
      <button type="button" className={plainButton} onClick={() => setOpen(true)}>
        {reassign ? t("reassign") : t("assign")}
      </button>
    );
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    const problem = await w.run(`trips/${tripId}/assign`, {
      driver_id: driverId.trim(),
      reason: reason.trim(),
      override_fit: overrides,
    });
    if (!problem) {
      setOpen(false);
      setFailing([]);
      setOverrides([]);
    } else if (problem.code === "FIT_OVERRIDE_REQUIRED") {
      setFailing(problem.fit_reasons ?? []);
    } else {
      setFailing([]);
    }
  }
  return (
    <form onSubmit={submit} onChange={w.changed} className="space-y-3 rounded-md border border-border p-4">
      <h3 className="font-medium">{reassign ? t("reassignTitle") : t("assignTitle")}</h3>
      <label className="block text-sm">
        {t("driverId")}
        <input
          className={`${input} ml-2 w-96 font-mono`}
          value={driverId}
          onChange={(e) => {
            setDriverId(e.target.value);
            setFailing([]);
            setOverrides([]);
          }}
          placeholder="00000000-0000-0000-0000-000000000000"
          required
        />
      </label>
      <p className="text-xs text-text-secondary">{t("driverIdHint")}</p>
      <label className="block text-sm">
        {t("reason")}
        <textarea className={`${input} mt-1 block w-full`} value={reason} onChange={(e) => setReason(e.target.value)} minLength={MIN_REASON} maxLength={500} required />
      </label>
      {failing.length > 0 && (
        <fieldset className="rounded-md border border-warning bg-amber-50 p-3 text-sm">
          <legend className="px-1 font-medium">{t("fitTitle")}</legend>
          <p className="mb-2">{t("fitBody")}</p>
          {failing.map((r) =>
            OVERRIDABLE.has(r) ? (
              <label key={r} className="block">
                <input
                  type="checkbox"
                  className="mr-2"
                  checked={overrides.includes(r)}
                  onChange={(e) => setOverrides(e.target.checked ? [...overrides, r] : overrides.filter((x) => x !== r))}
                />
                {t(`fit.${r}`)}
              </label>
            ) : (
              <p key={r} className="text-error">
                {t(`fit.${r}`)} — {t("neverOverride")}
              </p>
            ),
          )}
        </fieldset>
      )}
      <div className="flex gap-2">
        <button type="submit" className={primaryButton} disabled={!valid || w.busy}>
          {overrides.length ? t("assignOverride") : reassign ? t("reassign") : t("assign")}
        </button>
        <button type="button" className={plainButton} onClick={() => setOpen(false)}>
          {t("close")}
        </button>
      </div>
      <ErrorText>{w.error}</ErrorText>
    </form>
  );
}

/** API-255: delivered without the receiver's code, after support verified it. */
export function PodOverride({ tripId }: { tripId: string }) {
  const t = useTranslations("tripActions");
  const w = useIdempotentWrite();
  const [open, setOpen] = useState(false);
  const [receiver, setReceiver] = useState("");
  const [reason, setReason] = useState("");
  const valid = receiver.trim().length >= 2 && reason.trim().length >= 20;

  if (!open) {
    return (
      <button type="button" className={plainButton} onClick={() => setOpen(true)}>
        {t("pod")}
      </button>
    );
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    const problem = await w.run(`trips/${tripId}/pod-override`, { receiver_name: receiver.trim(), reason: reason.trim() });
    if (!problem) setOpen(false);
  }
  return (
    <form onSubmit={submit} onChange={w.changed} className="space-y-3 rounded-md border border-warning p-4">
      <h3 className="font-medium">{t("podTitle")}</h3>
      <p className="text-sm text-text-secondary">{t("podBody")}</p>
      <label className="block text-sm">
        {t("receiverName")}
        <input className={`${input} ml-2 w-64`} value={receiver} onChange={(e) => setReceiver(e.target.value)} minLength={2} maxLength={120} required />
      </label>
      <label className="block text-sm">
        {t("verification")}
        <textarea className={`${input} mt-1 block w-full`} value={reason} onChange={(e) => setReason(e.target.value)} minLength={20} maxLength={1000} required />
      </label>
      <div className="flex gap-2">
        <button type="submit" className={primaryButton} disabled={!valid || w.busy}>
          {t("confirmPod")}
        </button>
        <button type="button" className={plainButton} onClick={() => setOpen(false)}>
          {t("close")}
        </button>
      </div>
      <ErrorText>{w.error}</ErrorText>
    </form>
  );
}
