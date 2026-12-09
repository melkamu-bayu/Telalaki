"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { ErrorText, MIN_REASON, dangerButton, input, plainButton, primaryButton, useWrite } from "./review-actions";

/** API-222/223: suspend (no new quotes or bookings) or reactivate, with a reason. */
export function CustomerStatusAction({ customerId, status }: { customerId: string; status: string }) {
  const t = useTranslations("customer");
  const w = useWrite();
  const [open, setOpen] = useState(false);
  const [reason, setReason] = useState("");
  const suspend = status === "ACTIVE";
  const valid = reason.trim().length >= MIN_REASON;
  if (!open) {
    return (
      <button type="button" className={suspend ? dangerButton : plainButton} onClick={() => setOpen(true)}>
        {suspend ? t("suspend") : t("reactivate")}
      </button>
    );
  }
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    const ok = await w.run("POST", `customers/${customerId}/${suspend ? "suspend" : "reactivate"}`, { reason: reason.trim() });
    if (ok) setOpen(false);
  }
  return (
    <form onSubmit={submit} className="space-y-2 rounded-md border border-border p-3">
      <label className="block text-sm">
        {t("reason")}
        <textarea className={`${input} mt-1 block w-full`} value={reason} onChange={(e) => setReason(e.target.value)} minLength={MIN_REASON} maxLength={500} required />
      </label>
      {suspend && <p className="text-xs text-text-secondary">{t("suspendHint")}</p>}
      <div className="flex gap-2">
        <button type="submit" className={suspend ? dangerButton : primaryButton} disabled={!valid || w.busy}>
          {suspend ? t("confirmSuspend") : t("confirmReactivate")}
        </button>
        <button type="button" className={plainButton} onClick={() => setOpen(false)}>
          {t("close")}
        </button>
      </div>
      <ErrorText>{w.error}</ErrorText>
    </form>
  );
}
