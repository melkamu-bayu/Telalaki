"use client";

import { useTranslations } from "next-intl";
import type { ComponentProps, ReactNode } from "react";

import { formatWait } from "@/lib/client/bff";
import type { Problem } from "@/lib/shared/problem";

export function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="w-full max-w-md rounded-xl border border-border bg-white p-8 shadow-sm">
      <h1 className="mb-6 text-2xl font-semibold">{title}</h1>
      {children}
    </section>
  );
}

type FieldProps = ComponentProps<"input"> & { label: string; error?: string | null; hint?: string };

export function Field({ label, error, hint, id, ...input }: FieldProps) {
  const describedBy = [hint ? `${id}-hint` : null, error ? `${id}-error` : null].filter(Boolean).join(" ");
  return (
    <div className="mb-4 flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      <input
        id={id}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy || undefined}
        className="rounded-md border border-border px-3 py-2 outline-none focus:border-primary focus:ring-2 focus:ring-primary-container aria-[invalid=true]:border-error"
        {...input}
      />
      {hint && (
        <p id={`${id}-hint`} className="text-sm text-text-secondary">
          {hint}
        </p>
      )}
      {error && (
        <p id={`${id}-error`} className="text-sm text-error">
          {error}
        </p>
      )}
    </div>
  );
}

export function SubmitButton({ busy, children, disabled }: { busy: boolean; children: ReactNode; disabled?: boolean }) {
  return (
    <button
      type="submit"
      disabled={busy || disabled}
      aria-busy={busy}
      className="w-full rounded-md bg-primary px-4 py-2.5 font-medium text-white hover:bg-primary-pressed disabled:opacity-50"
    >
      {children}
    </button>
  );
}

export function Alert({ children, tone = "error" }: { children: ReactNode; tone?: "error" | "info" }) {
  if (!children) return null;
  const style = tone === "error" ? "border-error text-error" : "border-info text-info";
  return (
    <div role={tone === "error" ? "alert" : "status"} className={`mb-4 rounded-md border-l-4 bg-white px-3 py-2 text-sm ${style}`}>
      {children}
    </div>
  );
}

/** Message for problems every auth screen handles the same way. */
export function useProblemText() {
  const t = useTranslations("common");
  const tp = useTranslations("password");
  return (problem: Problem): string => {
    switch (problem.code) {
      case "NETWORK_ERROR":
      case "SERVICE_UNAVAILABLE":
        return t("errors.offline");
      case "RATE_LIMITED":
        return t("errors.rateLimited", { time: formatWait(problem.retry_after ?? 60) });
      case "VALIDATION_ERROR": {
        const messages = (problem.errors ?? []).map((e) => e.message).filter(Boolean);
        return problem.errors?.some((e) => e.field === "password" && e.message)
          ? tp("problems", { problems: messages.join("; ") })
          : t("errors.validation");
      }
      default:
        return problem.request_id
          ? `${t("errors.generic")} ${t("requestId", { id: problem.request_id })}`
          : t("errors.generic");
    }
  };
}
