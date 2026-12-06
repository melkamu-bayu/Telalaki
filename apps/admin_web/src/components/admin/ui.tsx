import Link from "next/link";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import type { Problem } from "@/lib/shared/problem";

const TZ = "Africa/Addis_Ababa";

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "—";
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeStyle: "short", timeZone: TZ }).format(
    new Date(value),
  );
}

export function formatDate(value: string | null | undefined): string {
  if (!value) return "—";
  // Plain dates (YYYY-MM-DD) are calendar dates: format them without a time-zone shift.
  const date = /^\d{4}-\d{2}-\d{2}$/.test(value) ? new Date(`${value}T12:00:00Z`) : new Date(value);
  return new Intl.DateTimeFormat("en-GB", { dateStyle: "medium", timeZone: TZ }).format(date);
}

const TONES: Record<string, string> = {
  ACTIVE: "bg-green-50 text-success border-success",
  APPROVED: "bg-green-50 text-success border-success",
  PROVIDED: "bg-green-50 text-success border-success",
  PENDING: "bg-amber-50 text-warning border-warning",
  PENDING_REVIEW: "bg-amber-50 text-warning border-warning",
  CHANGES_REQUESTED: "bg-amber-50 text-warning border-warning",
  REJECTED: "bg-red-50 text-error border-error",
  SUSPENDED: "bg-red-50 text-error border-error",
  EXPIRED: "bg-red-50 text-error border-error",
  MISSING: "bg-white text-text-secondary border-border",
};

export async function StatusChip({ status }: { status: string }) {
  const t = await getTranslations("status");
  const label = t.has(status) ? t(status) : status;
  return (
    <span
      className={`inline-block rounded-full border px-2 py-0.5 text-xs font-medium ${TONES[status] ?? "border-border bg-white text-text-secondary"}`}
    >
      {label}
    </span>
  );
}

export async function Denied() {
  const t = await getTranslations("portal");
  return (
    <div role="alert" className="max-w-xl">
      <h1 className="mb-2 text-2xl font-semibold">{t("denied")}</h1>
      <p>{t("deniedBody")}</p>
    </div>
  );
}

/** Error panel with the request ID (DOC-13 §3). */
export async function ProblemPanel({ problem }: { problem: Problem }) {
  const t = await getTranslations("common");
  const message =
    problem.status === 404
      ? t("errors.notFound")
      : problem.status === 403
        ? t("errors.forbidden")
        : problem.status === 503
          ? t("errors.offline")
          : t("errors.generic");
  return (
    <div role="alert" className="max-w-xl rounded-md border-l-4 border-error bg-white px-4 py-3">
      <p>{message}</p>
      {problem.request_id && <p className="text-sm text-text-secondary">{t("requestId", { id: problem.request_id })}</p>}
    </div>
  );
}

export function PageHeader({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-center justify-between gap-4">
      <h1 className="text-2xl font-semibold">{title}</h1>
      {children}
    </div>
  );
}

export function Panel({ title, children, id }: { title: string; children: ReactNode; id?: string }) {
  return (
    <section id={id} aria-labelledby={id ? `${id}-title` : undefined} className="mb-6 rounded-lg border border-border bg-white p-5">
      <h2 id={id ? `${id}-title` : undefined} className="mb-4 text-lg font-semibold">
        {title}
      </h2>
      {children}
    </section>
  );
}

export function Facts({ rows }: { rows: [string, ReactNode][] }) {
  return (
    <dl className="grid grid-cols-[max-content_1fr] gap-x-6 gap-y-1 text-sm">
      {rows.map(([label, value]) => (
        <div key={label} className="contents">
          <dt className="text-text-secondary">{label}</dt>
          <dd>{value ?? "—"}</dd>
        </div>
      ))}
    </dl>
  );
}

/** Server-side pagination links keeping the other query parameters. */
export async function Pagination({
  basePath,
  query,
  offset,
  limit,
  total,
}: {
  basePath: string;
  query: Record<string, string | undefined>;
  offset: number;
  limit: number;
  total: number;
}) {
  const t = await getTranslations("table");
  const href = (nextOffset: number) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(query)) if (v) params.set(k, v);
    if (nextOffset > 0) params.set("offset", String(nextOffset));
    const s = params.toString();
    return s ? `${basePath}?${s}` : basePath;
  };
  const from = total === 0 ? 0 : offset + 1;
  const to = Math.min(offset + limit, total);
  return (
    <nav aria-label={t("pages")} className="mt-4 flex items-center gap-4 text-sm">
      <span>{t("range", { from, to, total })}</span>
      {offset > 0 && (
        <Link className="text-primary underline" href={href(Math.max(0, offset - limit))}>
          {t("previous")}
        </Link>
      )}
      {to < total && (
        <Link className="text-primary underline" href={href(offset + limit)}>
          {t("next")}
        </Link>
      )}
    </nav>
  );
}

/** First value of a search parameter. */
export function param(value: string | string[] | undefined): string | undefined {
  return Array.isArray(value) ? value[0] : value;
}

/** Non-negative integer offset from the query, defaulting to 0. */
export function offsetParam(value: string | string[] | undefined): number {
  const n = Number(param(value));
  return Number.isInteger(n) && n >= 0 && n <= 1_000_000 ? n : 0;
}

/** Santim as birr, e.g. "1,234.50 ETB" (all amounts are integer santim, DOC-16). */
export function formatMoney(santim: number | null | undefined): string {
  if (santim === null || santim === undefined) return "—";
  const birr = new Intl.NumberFormat("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 }).format(santim / 100);
  return `${birr} ETB`;
}

/** A labelled figure on the dashboard. */
export function Tile({ label, value, hint }: { label: string; value: ReactNode; hint?: ReactNode }) {
  return (
    <div className="rounded-lg border border-border bg-white p-4">
      <p className="text-sm text-text-secondary">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {hint && <p className="mt-1 text-xs text-text-secondary">{hint}</p>}
    </div>
  );
}
