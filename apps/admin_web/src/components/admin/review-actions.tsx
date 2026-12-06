"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, type FormEvent, type ReactNode } from "react";

import { adminWrite } from "@/lib/client/admin";
import { formatWait } from "@/lib/client/bff";
import { REASON_CODES, type AdminVehicle, type ReviewDocument } from "@/lib/shared/admin-types";
import type { Problem } from "@/lib/shared/problem";

/** DOC-13 §3: sensitive actions need a reason of at least 10 characters. */
export const MIN_REASON = 10;

export function useAdminProblemText() {
  const t = useTranslations("common");
  return (problem: Problem): string => {
    switch (problem.code) {
      case "NETWORK_ERROR":
      case "SERVICE_UNAVAILABLE":
        return t("errors.offline");
      case "RATE_LIMITED":
        return t("errors.rateLimited", { time: formatWait(problem.retry_after ?? 60) });
      case "CSRF_REJECTED":
      case "UNAUTHENTICATED":
        return t("errors.sessionEnded");
      default: {
        // English-only portal (DOC-13 §1): the Admin API titles and field messages are
        // written for staff and are shown as they are.
        const fields = (problem.errors ?? [])
          .map((e) => (e.message ? `${e.field}: ${e.message}` : e.field))
          .join("; ");
        const text = [problem.title, problem.detail, fields].filter(Boolean).join(" — ") || t("errors.generic");
        return problem.request_id ? `${text} ${t("requestId", { id: problem.request_id })}` : text;
      }
    }
  };
}

/** Runs one write, then reloads the server-rendered page so every panel shows the new state. */
export function useWrite() {
  const router = useRouter();
  const problemText = useAdminProblemText();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  async function run(method: "POST" | "PATCH" | "PUT", path: string, body: unknown): Promise<boolean> {
    setBusy(true);
    setError(null);
    const result = await adminWrite(method, path, body);
    setBusy(false);
    if (!result.ok) {
      if (result.problem.status === 401) {
        router.replace("/login?reason=expired");
        return false;
      }
      setError(problemText(result.problem));
      return false;
    }
    router.refresh();
    return true;
  }
  return { busy, error, setError, run };
}

export function ErrorText({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="mt-2 text-sm text-error">
      {children}
    </p>
  );
}

export const input =
  "rounded-md border border-border px-2 py-1.5 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary-container";
export const primaryButton =
  "rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-white hover:bg-primary-pressed disabled:opacity-50";
export const dangerButton =
  "rounded-md bg-error px-3 py-1.5 text-sm font-medium text-white hover:opacity-90 disabled:opacity-50";
export const plainButton = "rounded-md border border-border px-3 py-1.5 text-sm hover:bg-primary-container disabled:opacity-50";

function Labelled({ label, children }: { label: string; children: ReactNode }) {
  return (
    <label className="flex flex-col gap-1 text-sm">
      <span className="font-medium">{label}</span>
      {children}
    </label>
  );
}

/** Reason code and note of a rejection (DOC-15 §4); the note is required with OTHER. */
function RejectionFields({ idPrefix }: { idPrefix: string }) {
  const t = useTranslations("review");
  const tr = useTranslations("reasons");
  return (
    <div className="flex flex-col gap-2">
      <Labelled label={t("reasonCode")}>
        <select name="reason_code" required className={input} id={`${idPrefix}-code`} defaultValue="">
          <option value="" disabled>
            {t("chooseReason")}
          </option>
          {REASON_CODES.map((code) => (
            <option key={code} value={code}>
              {tr(code)}
            </option>
          ))}
        </select>
      </Labelled>
      <Labelled label={t("noteToDriver")}>
        <textarea name="note" maxLength={500} rows={2} className={input} />
      </Labelled>
    </div>
  );
}

function text(form: FormData, name: string): string | undefined {
  const value = form.get(name);
  return typeof value === "string" && value.trim() ? value.trim() : undefined;
}

function rejection(form: FormData): { reason_code: string; note?: string } | string {
  const code = text(form, "reason_code");
  const note = text(form, "note");
  if (!code) return "chooseReason";
  if (code === "OTHER" && !note) return "noteRequired";
  return { reason_code: code, ...(note ? { note } : {}) };
}

/** Per-document Approve / Reject (API-232, API-243). */
export function DocumentReviewForm({
  basePath,
  document,
  licence = false,
}: {
  basePath: string;
  document: ReviewDocument;
  licence?: boolean;
}) {
  const t = useTranslations("review");
  const { busy, error, setError, run } = useWrite();
  const [mode, setMode] = useState<"approve" | "reject" | null>(null);
  const path = `${basePath}/documents/${document.id}/review`;

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (mode === "approve") {
      const body: Record<string, string> = { decision: "APPROVE" };
      const expires = text(form, "expires_on");
      if (expires) body.expires_on = expires;
      if (licence) {
        const number = text(form, "document_number");
        const cls = text(form, "licence_class");
        if (number) body.document_number = number;
        if (cls) body.licence_class = cls;
      }
      if (await run("POST", path, body)) setMode(null);
    } else {
      const r = rejection(form);
      if (typeof r === "string") return setError(t(r));
      if (await run("POST", path, { decision: "REJECT", ...r })) setMode(null);
    }
  }

  if (document.status !== "PENDING") return null;
  return (
    <div className="mt-3">
      <div className="flex gap-2">
        <button type="button" className={plainButton} aria-pressed={mode === "approve"} onClick={() => setMode("approve")}>
          {t("approve")}
        </button>
        <button type="button" className={plainButton} aria-pressed={mode === "reject"} onClick={() => setMode("reject")}>
          {t("reject")}
        </button>
      </div>
      {mode && (
        <form onSubmit={submit} className="mt-3 flex flex-col gap-2 rounded-md border border-border p-3" noValidate>
          {mode === "approve" ? (
            <>
              <p className="text-sm text-text-secondary">{t("confirmData")}</p>
              {licence && (
                <>
                  <Labelled label={t("licenceNumber")}>
                    <input name="document_number" defaultValue={document.document_number ?? ""} maxLength={40} className={input} />
                  </Labelled>
                  <Labelled label={t("licenceClass")}>
                    <input name="licence_class" maxLength={10} className={input} />
                  </Labelled>
                </>
              )}
              <Labelled label={t("expiresOn")}>
                <input type="date" name="expires_on" defaultValue={document.expires_on ?? ""} className={input} />
              </Labelled>
            </>
          ) : (
            <RejectionFields idPrefix={`doc-${document.id}`} />
          )}
          <ErrorText>{error}</ErrorText>
          <div className="flex gap-2">
            <button type="submit" disabled={busy} aria-busy={busy} className={mode === "approve" ? primaryButton : dangerButton}>
              {mode === "approve" ? t("confirmApprove") : t("confirmReject")}
            </button>
            <button type="button" className={plainButton} onClick={() => setMode(null)}>
              {t("cancel")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

const CORRECTIONS = [
  ["capacity_kg", "capacityKg"],
  ["cargo_length_cm", "lengthCm"],
  ["cargo_width_cm", "widthCm"],
  ["cargo_height_cm", "heightCm"],
] as const;

/** Vehicle Approve (with corrections to the declared cargo space) / Reject (API-242). */
export function VehicleReviewForm({ vehicle }: { vehicle: AdminVehicle }) {
  const t = useTranslations("review");
  const { busy, error, setError, run } = useWrite();
  const [mode, setMode] = useState<"approve" | "reject" | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const path = `vehicles/${vehicle.id}/review`;
    if (mode === "approve") {
      const body: Record<string, unknown> = { decision: "APPROVE" };
      for (const [field] of CORRECTIONS) {
        const raw = text(form, field);
        if (raw === undefined) continue;
        const value = Number(raw);
        if (!Number.isInteger(value) || value <= 0) return setError(t("positiveWhole"));
        if (value !== vehicle[field]) body[field] = value;
      }
      const cover = form.get("has_weather_cover") === "on";
      if (cover !== vehicle.has_weather_cover) body.has_weather_cover = cover;
      if (await run("POST", path, body)) setMode(null);
    } else {
      const r = rejection(form);
      if (typeof r === "string") return setError(t(r));
      if (await run("POST", path, { decision: "REJECT", ...r })) setMode(null);
    }
  }

  if (vehicle.status !== "PENDING" && vehicle.status !== "SUSPENDED") return null;
  return (
    <div className="mt-4">
      <div className="flex gap-2">
        <button type="button" className={plainButton} onClick={() => setMode("approve")} aria-pressed={mode === "approve"}>
          {vehicle.status === "SUSPENDED" ? t("approveLiftSuspension") : t("approveVehicle")}
        </button>
        <button type="button" className={plainButton} onClick={() => setMode("reject")} aria-pressed={mode === "reject"}>
          {t("rejectVehicle")}
        </button>
      </div>
      {mode && (
        <form onSubmit={submit} className="mt-3 flex flex-col gap-2 rounded-md border border-border p-3" noValidate>
          {mode === "approve" ? (
            <>
              <p className="text-sm text-text-secondary">{t("correctDeclared")}</p>
              <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
                {CORRECTIONS.map(([field, label]) => (
                  <Labelled key={field} label={t(label)}>
                    <input
                      type="number"
                      inputMode="numeric"
                      min={1}
                      name={field}
                      defaultValue={vehicle[field]}
                      className={input}
                    />
                  </Labelled>
                ))}
              </div>
              <label className="flex items-center gap-2 text-sm">
                <input type="checkbox" name="has_weather_cover" defaultChecked={vehicle.has_weather_cover} />
                {t("weatherCover")}
              </label>
            </>
          ) : (
            <RejectionFields idPrefix={`vehicle-${vehicle.id}`} />
          )}
          <ErrorText>{error}</ErrorText>
          <div className="flex gap-2">
            <button type="submit" disabled={busy} aria-busy={busy} className={mode === "approve" ? primaryButton : dangerButton}>
              {mode === "approve" ? t("confirmApprove") : t("confirmReject")}
            </button>
            <button type="button" className={plainButton} onClick={() => setMode(null)}>
              {t("cancel")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

/** A collapsible action form with a mandatory reason (DOC-13 §3). */
function ReasonAction({
  label,
  confirm,
  danger = false,
  minReason = MIN_REASON,
  extra,
  onSubmit,
  busy,
  error,
  setError,
}: {
  label: string;
  confirm: string;
  danger?: boolean;
  minReason?: number;
  extra?: ReactNode;
  onSubmit: (reason: string, form: FormData) => Promise<boolean>;
  busy: boolean;
  error: string | null;
  setError: (e: string | null) => void;
}) {
  const t = useTranslations("review");
  const [open, setOpen] = useState(false);
  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const reason = text(form, "reason") ?? "";
    if (reason.length < minReason) return setError(t("reasonTooShort", { min: minReason }));
    if (await onSubmit(reason, form)) setOpen(false);
  }
  return (
    <div>
      <button type="button" className={danger ? dangerButton : plainButton} onClick={() => setOpen(!open)} aria-expanded={open}>
        {label}
      </button>
      {open && (
        <form onSubmit={submit} className="mt-3 flex max-w-lg flex-col gap-2 rounded-md border border-border p-3" noValidate>
          {extra}
          <Labelled label={t("reason")}>
            <textarea name="reason" required minLength={minReason} maxLength={500} rows={3} className={input} />
          </Labelled>
          <ErrorText>{error}</ErrorText>
          <div className="flex gap-2">
            <button type="submit" disabled={busy} aria-busy={busy} className={danger ? dangerButton : primaryButton}>
              {confirm}
            </button>
            <button type="button" className={plainButton} onClick={() => setOpen(false)}>
              {t("cancel")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

/** AS-09 footer: Approve driver, Request changes, Reject application (API-233…235). */
export function ApplicationDecision({
  driverId,
  canApprove,
  mayApprove,
  mayVerify,
}: {
  driverId: string;
  canApprove: boolean;
  mayApprove: boolean;
  mayVerify: boolean;
}) {
  const t = useTranslations("review");
  const { busy, error, setError, run } = useWrite();
  const [mode, setMode] = useState<"changes" | "reject" | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    if (mode === "changes") {
      const note = text(form, "note");
      if (await run("POST", `drivers/${driverId}/request-changes`, note ? { note } : {})) setMode(null);
    } else {
      const r = rejection(form);
      if (typeof r === "string") return setError(t(r));
      if (await run("POST", `drivers/${driverId}/reject`, r)) setMode(null);
    }
  }

  return (
    <div>
      <div className="flex flex-wrap items-center gap-2">
        {mayVerify && (
          <button type="button" className={plainButton} onClick={() => setMode("changes")} aria-pressed={mode === "changes"}>
            {t("requestChanges")}
          </button>
        )}
        {mayApprove && (
          <button type="button" className={plainButton} onClick={() => setMode("reject")} aria-pressed={mode === "reject"}>
            {t("rejectApplication")}
          </button>
        )}
        {mayApprove && (
          <button
            type="button"
            className={primaryButton}
            disabled={!canApprove || busy}
            aria-busy={busy}
            onClick={() => run("POST", `drivers/${driverId}/approve`, {})}
          >
            {t("approveDriver")}
          </button>
        )}
      </div>
      {mayApprove && !canApprove && <p className="mt-2 text-sm text-text-secondary">{t("approveDisabled")}</p>}
      {mode && (
        <form onSubmit={submit} className="mt-3 flex max-w-lg flex-col gap-2 rounded-md border border-border p-3" noValidate>
          {mode === "changes" ? (
            <>
              <p className="text-sm text-text-secondary">{t("requestChangesHelp")}</p>
              <Labelled label={t("noteToDriver")}>
                <textarea name="note" maxLength={500} rows={2} className={input} />
              </Labelled>
            </>
          ) : (
            <RejectionFields idPrefix={`driver-${driverId}`} />
          )}
          <ErrorText>{error}</ErrorText>
          <div className="flex gap-2">
            <button type="submit" disabled={busy} aria-busy={busy} className={mode === "reject" ? dangerButton : primaryButton}>
              {mode === "reject" ? t("confirmReject") : t("sendToDriver")}
            </button>
            <button type="button" className={plainButton} onClick={() => setMode(null)}>
              {t("cancel")}
            </button>
          </div>
        </form>
      )}
      {!mode && <ErrorText>{error}</ErrorText>}
    </div>
  );
}

/** AS-10 account actions: suspend (temporary or indefinite), reactivate, deactivate (API-236…238). */
export function AccountActions({ driverId, status }: { driverId: string; status: string }) {
  const t = useTranslations("review");
  const suspend = useWrite();
  const reactivate = useWrite();
  const deactivate = useWrite();
  return (
    <div className="flex flex-col gap-3">
      {status === "ACTIVE" && (
        <ReasonAction
          label={t("suspend")}
          confirm={t("confirmSuspend")}
          danger
          {...suspend}
          extra={
            <Labelled label={t("suspendUntil")}>
              <input type="datetime-local" name="until" className={input} />
            </Labelled>
          }
          onSubmit={(reason, form) => {
            const until = text(form, "until");
            // datetime-local has no zone: the browser's local time is the admin's time.
            return suspend.run("POST", `drivers/${driverId}/suspend`, {
              reason,
              ...(until ? { until: new Date(until).toISOString() } : {}),
            });
          }}
        />
      )}
      {status === "SUSPENDED" && (
        <ReasonAction
          label={t("reactivate")}
          confirm={t("confirmReactivate")}
          {...reactivate}
          onSubmit={(reason) => reactivate.run("POST", `drivers/${driverId}/reactivate`, { reason })}
        />
      )}
      {status !== "DEACTIVATED" && (
        <ReasonAction
          label={t("deactivate")}
          confirm={t("confirmDeactivate")}
          danger
          {...deactivate}
          onSubmit={(reason) => deactivate.run("POST", `drivers/${driverId}/deactivate`, { reason })}
        />
      )}
    </div>
  );
}

/** Suspends an approved vehicle (API-244). */
export function VehicleSuspend({ vehicleId }: { vehicleId: string }) {
  const t = useTranslations("review");
  const write = useWrite();
  return (
    <ReasonAction
      label={t("suspendVehicle")}
      confirm={t("confirmSuspend")}
      danger
      {...write}
      onSubmit={(reason) => write.run("POST", `vehicles/${vehicleId}/suspend`, { reason })}
    />
  );
}

/** Document image viewer with zoom and rotate (AS-09 centre panel). */
export function ImageViewer({ images }: { images: { label: string; url: string | null }[] }) {
  const t = useTranslations("review");
  const [zoom, setZoom] = useState(1);
  const [rotation, setRotation] = useState(0);
  return (
    <div>
      <div className="mb-2 flex gap-2" role="group" aria-label={t("viewerControls")}>
        <button type="button" className={plainButton} onClick={() => setZoom((z) => Math.min(4, z + 0.5))}>
          {t("zoomIn")}
        </button>
        <button type="button" className={plainButton} onClick={() => setZoom((z) => Math.max(1, z - 0.5))}>
          {t("zoomOut")}
        </button>
        <button type="button" className={plainButton} onClick={() => setRotation((r) => (r + 90) % 360)}>
          {t("rotate")}
        </button>
      </div>
      <div className="flex flex-wrap gap-3">
        {images.map((image) => (
          <figure key={image.label} className="w-72">
            <div className="flex h-56 items-center justify-center overflow-auto rounded border border-border bg-gray-50">
              {image.url ? (
                // Signed object-store links valid for 5 minutes; next/image would cache them.
                // eslint-disable-next-line @next/next/no-img-element
                <img
                  src={image.url}
                  alt={image.label}
                  referrerPolicy="no-referrer"
                  style={{ transform: `scale(${zoom}) rotate(${rotation}deg)` }}
                  className="max-h-full max-w-full origin-center transition-transform"
                />
              ) : (
                <span className="px-3 text-center text-sm text-text-secondary">{t("imageUnavailable")}</span>
              )}
            </div>
            <figcaption className="mt-1 text-sm text-text-secondary">{image.label}</figcaption>
          </figure>
        ))}
      </div>
    </div>
  );
}
