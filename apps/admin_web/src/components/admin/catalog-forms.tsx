"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { adminWrite } from "@/lib/client/admin";
import type { FitMatrix } from "@/lib/shared/admin-types";

import { useAdminProblemText } from "./review-actions";

export type FieldSpec =
  | { name: string; label: string; kind: "text"; max: number }
  | { name: string; label: string; kind: "int"; min: number; max: number }
  | { name: string; label: string; kind: "decimal"; min: number; max: number }
  | { name: string; label: string; kind: "bool" }
  | { name: string; label: string; kind: "multi"; options: string[] }
  | { name: string; label: string; kind: "cities"; cities: { id: string; name: string }[] }
  | { name: string; label: string; kind: "minutes"; keys: string[] };

type Values = Record<string, unknown>;

const input =
  "rounded-md border border-border px-2 py-1.5 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary-container";

function same(a: unknown, b: unknown): boolean {
  return JSON.stringify(a) === JSON.stringify(b);
}

/** Reads one field from the form; returns an error key when the value is invalid. */
function read(spec: FieldSpec, form: FormData, original: Values): { value?: unknown; error?: string } {
  const raw = (n: string) => {
    const v = form.get(n);
    return typeof v === "string" ? v.trim() : "";
  };
  switch (spec.kind) {
    case "text": {
      const v = raw(spec.name);
      if (!v && original[spec.name] === null) return { value: null };
      if (!v) return { error: "required" };
      return { value: v };
    }
    case "int": {
      const v = raw(spec.name);
      if (!v && original[spec.name] === null) return { value: null };
      const n = Number(v);
      if (!Number.isInteger(n) || n < spec.min || n > spec.max) return { error: "range" };
      return { value: n };
    }
    case "decimal": {
      const n = Number(raw(spec.name));
      if (!Number.isFinite(n) || n < spec.min || n > spec.max || !/^\d+(\.\d{1,2})?$/.test(raw(spec.name))) {
        return { error: "range" };
      }
      return { value: raw(spec.name) };
    }
    case "bool":
      return { value: form.get(spec.name) === "on" };
    case "multi":
      return { value: spec.options.filter((o) => form.get(`${spec.name}:${o}`) === "on") };
    case "cities": {
      const before = (original[spec.name] ?? {}) as Record<string, boolean>;
      const after: Record<string, boolean> = { ...before };
      for (const c of spec.cities) after[c.id] = form.get(`${spec.name}:${c.id}`) === "on";
      return { value: after };
    }
    case "minutes": {
      const out: Record<string, number> = {};
      for (const key of spec.keys) {
        const v = raw(`${spec.name}:${key}`);
        if (!v) continue;
        const n = Number(v);
        if (!Number.isInteger(n) || n < 1 || n > 1440) return { error: "range" };
        out[key] = n;
      }
      return { value: out };
    }
  }
}

/**
 * Edits one catalog definition with PATCH, sending only the changed fields and the reason
 * for the audit log (API-292/293/298). The backend checks permissions and city scope.
 */
export function PatchForm({
  path,
  original,
  fields,
  warning,
}: {
  path: string;
  original: Values;
  fields: FieldSpec[];
  warning?: string;
}) {
  const t = useTranslations("catalog");
  const router = useRouter();
  const problemText = useAdminProblemText();
  const [open, setOpen] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const body: Values = {};
    for (const spec of fields) {
      const r = read(spec, form, original);
      if (r.error) return setError(t(`error.${r.error}`, { field: spec.label }));
      if (spec.kind === "cities") {
        // Only the cities whose switch changed.
        const before = (original[spec.name] ?? {}) as Record<string, boolean>;
        const changed = Object.fromEntries(
          Object.entries(r.value as Record<string, boolean>).filter(([id, on]) => (before[id] ?? false) !== on),
        );
        if (Object.keys(changed).length) body[spec.name] = changed;
      } else if (!same(r.value, original[spec.name])) {
        body[spec.name] = r.value;
      }
    }
    if (Object.keys(body).length === 0) return setError(t("noChanges"));
    const reason = (form.get("reason") as string | null)?.trim() ?? "";
    if (reason.length < 10) return setError(t("reasonTooShort"));
    setBusy(true);
    setError(null);
    const result = await adminWrite("PATCH", path, { ...body, reason });
    setBusy(false);
    if (!result.ok) {
      if (result.problem.status === 401) return router.replace("/login?reason=expired");
      return setError(problemText(result.problem));
    }
    setDone(true);
    setOpen(false);
    router.refresh();
  }

  return (
    <div>
      <button
        type="button"
        aria-expanded={open}
        onClick={() => {
          setOpen(!open);
          setDone(false);
        }}
        className="rounded-md border border-border px-3 py-1 text-sm hover:bg-primary-container"
      >
        {open ? t("close") : t("edit")}
      </button>
      {done && (
        <span role="status" className="ml-2 text-sm text-success">
          {t("saved")}
        </span>
      )}
      {open && (
        <form onSubmit={submit} noValidate className="mt-3 grid gap-3 rounded-md border border-border bg-white p-4 md:grid-cols-2">
          {warning && <p className="text-sm text-warning md:col-span-2">{warning}</p>}
          {fields.map((spec) => (
            <Field key={spec.name} spec={spec} original={original} />
          ))}
          <label className="flex flex-col gap-1 text-sm md:col-span-2">
            <span className="font-medium">{t("reason")}</span>
            <textarea name="reason" required minLength={10} maxLength={500} rows={2} className={input} />
          </label>
          {error && (
            <p role="alert" className="text-sm text-error md:col-span-2">
              {error}
            </p>
          )}
          <div className="md:col-span-2">
            <button
              type="submit"
              disabled={busy}
              aria-busy={busy}
              className="rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-white hover:bg-primary-pressed disabled:opacity-50"
            >
              {t("save")}
            </button>
          </div>
        </form>
      )}
    </div>
  );
}

function Field({ spec, original }: { spec: FieldSpec; original: Values }) {
  const value = original[spec.name];
  switch (spec.kind) {
    case "text":
      return (
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{spec.label}</span>
          <input name={spec.name} defaultValue={(value as string | null) ?? ""} maxLength={spec.max} className={input} />
        </label>
      );
    case "int":
    case "decimal":
      return (
        <label className="flex flex-col gap-1 text-sm">
          <span className="font-medium">{spec.label}</span>
          <input
            name={spec.name}
            type="number"
            step={spec.kind === "int" ? 1 : 0.01}
            min={spec.min}
            max={spec.max}
            defaultValue={value === null || value === undefined ? "" : String(value)}
            className={input}
          />
        </label>
      );
    case "bool":
      return (
        <label className="flex items-center gap-2 text-sm">
          <input type="checkbox" name={spec.name} defaultChecked={Boolean(value)} />
          {spec.label}
        </label>
      );
    case "multi": {
      const selected = new Set((value as string[]) ?? []);
      return (
        <fieldset className="text-sm md:col-span-2">
          <legend className="mb-1 font-medium">{spec.label}</legend>
          <div className="flex flex-wrap gap-3">
            {spec.options.map((o) => (
              <label key={o} className="flex items-center gap-1">
                <input type="checkbox" name={`${spec.name}:${o}`} defaultChecked={selected.has(o)} />
                {o}
              </label>
            ))}
          </div>
        </fieldset>
      );
    }
    case "cities": {
      const on = (value ?? {}) as Record<string, boolean>;
      return (
        <fieldset className="text-sm md:col-span-2">
          <legend className="mb-1 font-medium">{spec.label}</legend>
          <div className="flex flex-wrap gap-3">
            {spec.cities.map((c) => (
              <label key={c.id} className="flex items-center gap-1">
                <input type="checkbox" name={`${spec.name}:${c.id}`} defaultChecked={on[c.id] ?? false} />
                {c.name}
              </label>
            ))}
          </div>
        </fieldset>
      );
    }
    case "minutes": {
      const minutes = (value ?? {}) as Record<string, number>;
      return (
        <fieldset className="text-sm md:col-span-2">
          <legend className="mb-1 font-medium">{spec.label}</legend>
          <div className="grid grid-cols-2 gap-2 md:grid-cols-5">
            {spec.keys.map((k) => (
              <label key={k} className="flex flex-col gap-1">
                <span className="text-xs">{k}</span>
                <input
                  type="number"
                  min={1}
                  max={1440}
                  name={`${spec.name}:${k}`}
                  defaultValue={minutes[k] ?? ""}
                  className={input}
                />
              </label>
            ))}
          </div>
        </fieldset>
      );
    }
  }
}

/** AS-36 fit matrix: vehicle categories × cargo categories, saved whole with a reason (API-299). */
export function FitMatrixEditor({ matrix }: { matrix: FitMatrix }) {
  const t = useTranslations("catalog");
  const router = useRouter();
  const problemText = useAdminProblemText();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [saved, setSaved] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const allowed: Record<string, string[]> = {};
    for (const v of matrix.vehicle_categories) {
      allowed[v] = matrix.cargo_categories.filter((c) => form.get(`${v}|${c}`) === "on");
    }
    const reason = (form.get("reason") as string | null)?.trim() ?? "";
    if (reason.length < 10) return setError(t("reasonTooShort"));
    setBusy(true);
    setError(null);
    setSaved(false);
    const result = await adminWrite("PUT", "fit-matrix", { allowed, reason });
    setBusy(false);
    if (!result.ok) {
      if (result.problem.status === 401) return router.replace("/login?reason=expired");
      return setError(problemText(result.problem));
    }
    setSaved(true);
    router.refresh();
  }

  return (
    <form onSubmit={submit} noValidate>
      <div className="overflow-auto">
        <table className="border-collapse bg-white text-xs">
          <caption className="sr-only">{t("fitCaption")}</caption>
          <thead>
            <tr>
              <th scope="col" className="sticky left-0 border border-border bg-white p-2 text-left">
                {t("vehicleCategory")}
              </th>
              {matrix.cargo_categories.map((c) => (
                <th key={c} scope="col" className="border border-border p-2 [writing-mode:vertical-rl]">
                  {c}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {matrix.vehicle_categories.map((v) => {
              const allowed = new Set(matrix.allowed[v] ?? []);
              return (
                <tr key={v}>
                  <th scope="row" className="sticky left-0 border border-border bg-white p-2 text-left">
                    {v}
                  </th>
                  {matrix.cargo_categories.map((c) => (
                    <td key={c} className="border border-border p-2 text-center">
                      <input
                        type="checkbox"
                        name={`${v}|${c}`}
                        defaultChecked={allowed.has(c)}
                        aria-label={t("fitCell", { vehicle: v, cargo: c })}
                      />
                    </td>
                  ))}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
      <p className="mt-2 text-sm text-text-secondary">{t("fillFactorLater")}</p>
      <label className="mt-4 flex max-w-xl flex-col gap-1 text-sm">
        <span className="font-medium">{t("reason")}</span>
        <textarea name="reason" required minLength={10} maxLength={500} rows={2} className={input} />
      </label>
      {error && (
        <p role="alert" className="mt-2 text-sm text-error">
          {error}
        </p>
      )}
      {saved && (
        <p role="status" className="mt-2 text-sm text-success">
          {t("saved")}
        </p>
      )}
      <button
        type="submit"
        disabled={busy}
        aria-busy={busy}
        className="mt-3 rounded-md bg-primary px-3 py-1.5 text-sm font-medium text-white hover:bg-primary-pressed disabled:opacity-50"
      >
        {t("saveMatrix")}
      </button>
    </form>
  );
}
