"use client";

import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import type { IncidentOut } from "@/lib/shared/finance-types";

import { ErrorText, dangerButton, input, plainButton, primaryButton, useWrite } from "./review-actions";

/** What an agent may move a ticket to (DOC-15 §17); the backend enforces the same table. */
const MOVES: Record<string, string[]> = {
  OPEN: ["IN_PROGRESS", "ESCALATED"],
  IN_PROGRESS: ["WAITING_ON_USER", "ESCALATED", "RESOLVED"],
  WAITING_ON_USER: ["IN_PROGRESS", "CLOSED"],
  ESCALATED: ["IN_PROGRESS"],
  RESOLVED: ["CLOSED", "REOPENED"],
  REOPENED: ["IN_PROGRESS"],
  CLOSED: [],
};
const RESOLUTIONS = [
  "NO_CHANGE",
  "FARE_ADJUSTED",
  "REFUNDED",
  "FEE_WAIVED",
  "DRIVER_WARNED",
  "CUSTOMER_WARNED",
  "INFORMATION_PROVIDED",
  "DUPLICATE",
  "OTHER",
];
const PRIORITIES = ["LOW", "NORMAL", "HIGH", "URGENT"];

/** API-302: reply to the requester, or an internal note only staff see. */
export function TicketReply({ ticketId }: { ticketId: string }) {
  const t = useTranslations("ticket");
  const w = useWrite();
  const [body, setBody] = useState("");
  const [internal, setInternal] = useState(false);
  async function submit(e: FormEvent) {
    e.preventDefault();
    if (!body.trim()) return;
    if (await w.run("POST", `support/tickets/${ticketId}/messages`, { body: body.trim(), is_internal: internal })) setBody("");
  }
  return (
    <form onSubmit={submit} className="space-y-2">
      <label className="block text-sm">
        {internal ? t("internalNote") : t("reply")}
        <textarea
          className={`${input} mt-1 block w-full ${internal ? "bg-amber-50" : ""}`}
          rows={4}
          value={body}
          onChange={(e) => setBody(e.target.value)}
          maxLength={4000}
          required
        />
      </label>
      <div className="flex items-center gap-4">
        <label className="text-sm">
          <input type="checkbox" className="mr-1" checked={internal} onChange={(e) => setInternal(e.target.checked)} />
          {t("internalOnly")}
        </label>
        <button type="submit" className={primaryButton} disabled={w.busy || !body.trim()}>
          {internal ? t("addNote") : t("send")}
        </button>
      </div>
      <ErrorText>{w.error}</ErrorText>
    </form>
  );
}

/** API-301: status (with a resolution when resolving), priority and assignment. */
export function TicketControls({
  ticketId,
  status,
  priority,
  assigneeId,
  adminId,
}: {
  ticketId: string;
  status: string;
  priority: string;
  assigneeId: string | null;
  adminId: string;
}) {
  const t = useTranslations("ticket");
  const w = useWrite();
  const [next, setNext] = useState("");
  const [code, setCode] = useState("");
  const [note, setNote] = useState("");
  const moves = MOVES[status] ?? [];
  const resolving = next === "RESOLVED";
  const valid = next !== "" && (!resolving || code !== "");
  async function move(e: FormEvent) {
    e.preventDefault();
    if (!valid) return;
    const body = resolving ? { status: next, resolution_code: code, resolution_note: note.trim() || null } : { status: next };
    if (await w.run("PATCH", `support/tickets/${ticketId}`, body)) {
      setNext("");
      setCode("");
      setNote("");
    }
  }
  return (
    <div className="space-y-3 text-sm">
      <div className="flex flex-wrap items-center gap-2">
        {assigneeId !== adminId && status !== "CLOSED" && (
          <button type="button" className={plainButton} disabled={w.busy} onClick={() => w.run("PATCH", `support/tickets/${ticketId}`, { assignee_id: adminId })}>
            {t("assignMe")}
          </button>
        )}
        {assigneeId && (
          <button type="button" className={plainButton} disabled={w.busy} onClick={() => w.run("PATCH", `support/tickets/${ticketId}`, { unassign: true })}>
            {t("unassign")}
          </button>
        )}
        <label>
          {t("priority")}
          <select
            className={`${input} ml-2`}
            value={priority}
            disabled={w.busy || status === "CLOSED"}
            onChange={(e) => w.run("PATCH", `support/tickets/${ticketId}`, { priority: e.target.value })}
          >
            {PRIORITIES.map((p) => (
              <option key={p} value={p}>
                {t(`priorities.${p}`)}
              </option>
            ))}
          </select>
        </label>
      </div>
      {moves.length > 0 && (
        <form onSubmit={move} className="space-y-2">
          <label>
            {t("moveTo")}
            <select className={`${input} ml-2`} value={next} onChange={(e) => setNext(e.target.value)}>
              <option value="">—</option>
              {moves.map((m) => (
                <option key={m} value={m}>
                  {t(`statuses.${m}`)}
                </option>
              ))}
            </select>
          </label>
          {resolving && (
            <>
              <label className="block">
                {t("resolution")}
                <select className={`${input} ml-2`} value={code} onChange={(e) => setCode(e.target.value)} required>
                  <option value="">—</option>
                  {RESOLUTIONS.map((r) => (
                    <option key={r} value={r}>
                      {t(`resolutions.${r}`)}
                    </option>
                  ))}
                </select>
              </label>
              <label className="block">
                {t("resolutionNote")}
                <textarea className={`${input} mt-1 block w-full`} value={note} onChange={(e) => setNote(e.target.value)} maxLength={2000} />
              </label>
            </>
          )}
          <button type="submit" className={primaryButton} disabled={!valid || w.busy}>
            {t("apply")}
          </button>
        </form>
      )}
      <ErrorText>{w.error}</ErrorText>
    </div>
  );
}

/** API-305: investigation notes, outcome, compensation and driver action; then close. */
export function IncidentForm({ incident }: { incident: IncidentOut }) {
  const t = useTranslations("ticket");
  const w = useWrite();
  const [notes, setNotes] = useState(incident.investigation_notes ?? "");
  const [outcome, setOutcome] = useState(incident.outcome ?? "");
  const [compensation, setCompensation] = useState(incident.compensation_santim !== null ? String(incident.compensation_santim / 100) : "");
  const [action, setAction] = useState(incident.driver_action ?? "");
  const closed = incident.closed_at !== null;
  const santim = compensation.trim() === "" ? null : Math.round(Number(compensation) * 100);
  const validAmount = santim === null || (Number.isFinite(santim) && santim >= 0 && santim <= 100_000_000);
  const body = (close: boolean) => ({
    investigation_notes: notes.trim() || null,
    outcome: outcome || null,
    compensation_santim: santim,
    driver_action: action || null,
    close,
  });
  if (closed) return null;
  return (
    <form
      className="mt-4 space-y-2 text-sm"
      onSubmit={(e) => {
        e.preventDefault();
        if (validAmount) void w.run("PATCH", `support/incidents/${incident.id}`, body(false));
      }}
    >
      <label className="block">
        {t("investigation")}
        <textarea className={`${input} mt-1 block w-full`} rows={4} value={notes} onChange={(e) => setNotes(e.target.value)} maxLength={8000} />
      </label>
      <div className="flex flex-wrap gap-4">
        <label>
          {t("outcome")}
          <select className={`${input} ml-2`} value={outcome} onChange={(e) => setOutcome(e.target.value)}>
            <option value="">—</option>
            {["NO_FAULT", "DRIVER_FAULT", "CUSTOMER_FAULT", "THIRD_PARTY", "INCONCLUSIVE"].map((o) => (
              <option key={o} value={o}>
                {t(`outcomes.${o}`)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("driverAction")}
          <select className={`${input} ml-2`} value={action} onChange={(e) => setAction(e.target.value)}>
            <option value="">—</option>
            {["NONE", "WARNING", "SUSPENSION", "DEACTIVATION"].map((o) => (
              <option key={o} value={o}>
                {t(`driverActions.${o}`)}
              </option>
            ))}
          </select>
        </label>
        <label>
          {t("compensation")}
          <input className={`${input} ml-2 w-32`} type="number" min={0} step="0.01" value={compensation} onChange={(e) => setCompensation(e.target.value)} />
        </label>
      </div>
      <p className="text-xs text-text-secondary">{t("compensationHint")}</p>
      <div className="flex gap-2">
        <button type="submit" className={primaryButton} disabled={w.busy || !validAmount}>
          {t("saveIncident")}
        </button>
        <button
          type="button"
          className={dangerButton}
          disabled={w.busy || !validAmount || !outcome}
          onClick={() => w.run("PATCH", `support/incidents/${incident.id}`, body(true))}
        >
          {t("closeIncident")}
        </button>
      </div>
      <ErrorText>{w.error}</ErrorText>
    </form>
  );
}
