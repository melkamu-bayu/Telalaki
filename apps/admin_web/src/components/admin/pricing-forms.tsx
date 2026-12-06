"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, type FormEvent, type ReactNode } from "react";

import { adminWrite } from "@/lib/client/admin";
import {
  etb,
  HANDLING_FLAGS,
  type FeeItem,
  type PriceRule,
  type QuoteOption,
  type RuleSet,
  type ServiceAdjustment,
  type Simulation,
} from "@/lib/shared/admin-types";
import type { Problem } from "@/lib/shared/problem";

import { useAdminProblemText } from "./review-actions";

const input =
  "rounded-md border border-border px-2 py-1 text-sm outline-none focus:border-primary focus:ring-2 focus:ring-primary-container";
const button =
  "rounded-md bg-primary px-4 py-2 text-sm font-medium text-on-primary disabled:opacity-50";
const secondary = "rounded-md border border-border px-3 py-1.5 text-sm disabled:opacity-50";

/** ETB text ("12.50") to santim; null when it is not a non-negative amount with ≤ 2 decimals. */
export function toSantim(text: string): number | null {
  const v = text.trim();
  if (!/^\d{1,7}(\.\d{1,2})?$/.test(v)) return null;
  const [whole, frac = ""] = v.split(".");
  return Number(whole) * 100 + Number(frac.padEnd(2, "0"));
}

const fromSantim = (n: number) => (n / 100).toFixed(2);

function useSubmit() {
  const router = useRouter();
  const problemText = useAdminProblemText();
  const t = useTranslations("pricing");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);
  async function run<T>(
    send: () => Promise<{ ok: true; data: T } | { ok: false; problem: Problem }>,
    after?: (data: T) => void,
  ) {
    setBusy(true);
    setError(null);
    setDone(null);
    const r = await send();
    setBusy(false);
    if (!r.ok) {
      setError(r.problem.code === "VERSION_CONFLICT" ? t("conflict") : problemText(r.problem));
      return;
    }
    setDone(t("saved"));
    if (after) after(r.data);
    else router.refresh();
  }
  return { busy, error, done, run, setError };
}

function Status({ error, done }: { error: string | null; done: string | null }) {
  if (error)
    return (
      <p role="alert" className="text-sm text-error">
        {error}
      </p>
    );
  if (done)
    return (
      <p role="status" className="text-sm text-success">
        {done}
      </p>
    );
  return null;
}

function ReasonField({ id, label }: { id: string; label: string }) {
  return (
    <label className="flex flex-col gap-1 text-sm" htmlFor={id}>
      {label}
      <textarea id={id} name="reason" required minLength={3} maxLength={500} rows={2} className={input} />
    </label>
  );
}

// ------------------------------------------------------------------------ create a draft
export function CreateDraftButton({ cityId }: { cityId: string }) {
  const t = useTranslations("pricing");
  const router = useRouter();
  const s = useSubmit();
  return (
    <div className="flex items-center gap-3">
      <button
        type="button"
        className={button}
        disabled={s.busy}
        onClick={() =>
          s.run(
            () => adminWrite<RuleSet>("POST", "pricing/rule-sets", { city_id: cityId }),
            (rs) => router.push(`/pricing/${rs.id}`),
          )
        }
      >
        {t("createDraft")}
      </button>
      <Status error={s.error} done={null} />
    </div>
  );
}

// ------------------------------------------------------------------------ rules editor
type MoneyKey =
  | "base_fare_santim"
  | "per_km_santim"
  | "minimum_fare_santim"
  | "per_minute_santim"
  | "per_extra_kg_santim"
  | "oversize_item_fee_santim"
  | "helper_fee_santim"
  | "floor_fee_santim"
  | "waiting_per_minute_santim"
  | "rounding_santim";
type IntKey = "included_weight_kg" | "oversize_threshold_cm" | "night_surcharge_bps";

const MONEY: MoneyKey[] = [
  "base_fare_santim",
  "per_km_santim",
  "minimum_fare_santim",
  "per_minute_santim",
  "per_extra_kg_santim",
  "oversize_item_fee_santim",
  "helper_fee_santim",
  "floor_fee_santim",
  "waiting_per_minute_santim",
  "rounding_santim",
];
const INTS: IntKey[] = ["included_weight_kg", "oversize_threshold_cm", "night_surcharge_bps"];

function blankRule(code: string): PriceRule {
  return {
    vehicle_category: code,
    base_fare_santim: 0,
    included_km: "0",
    per_km_santim: 0,
    per_minute_santim: 0,
    minimum_fare_santim: 0,
    included_weight_kg: 0,
    per_extra_kg_santim: 0,
    oversize_threshold_cm: null,
    oversize_item_fee_santim: 0,
    handling_fees: {},
    waiting_per_minute_santim: 0,
    helper_fee_santim: 0,
    floor_fee_santim: 0,
    night_surcharge_bps: 0,
    night_start: null,
    night_end: null,
    rounding_santim: 100,
  };
}

/** Reads the grid back into rules; returns the first invalid cell's label on error. */
function readRules(form: FormData, rules: PriceRule[]): PriceRule[] | string {
  const out: PriceRule[] = [];
  for (const r of rules) {
    const c = r.vehicle_category;
    const next: PriceRule = { ...r, handling_fees: { ...r.handling_fees } };
    for (const key of MONEY) {
      const v = toSantim(String(form.get(`${c}:${key}`) ?? ""));
      if (v === null || (key === "rounding_santim" && v < 1)) return `${c} ${key}`;
      next[key] = v;
    }
    for (const key of INTS) {
      const raw = String(form.get(`${c}:${key}`) ?? "").trim();
      if (key === "oversize_threshold_cm" && raw === "") {
        next.oversize_threshold_cm = null;
        continue;
      }
      const n = key === "night_surcharge_bps" ? Math.round(Number(raw) * 100) : Number(raw);
      if (!/^\d+(\.\d{1,2})?$/.test(raw) || !Number.isInteger(n) || n < 0) return `${c} ${key}`;
      next[key] = n;
    }
    const km = String(form.get(`${c}:included_km`) ?? "").trim();
    if (!/^\d{1,4}(\.\d{1,2})?$/.test(km)) return `${c} included_km`;
    next.included_km = km;
    for (const flag of HANDLING_FLAGS) {
      const raw = String(form.get(`${c}:handling:${flag}`) ?? "").trim();
      if (raw === "") {
        delete next.handling_fees[flag];
        continue;
      }
      const v = toSantim(raw);
      if (v === null) return `${c} ${flag}`;
      next.handling_fees[flag] = v;
    }
    out.push(next);
  }
  return out;
}

function Cell({
  name,
  value,
  active,
  label,
}: {
  name: string;
  value: string;
  active?: string;
  label: string;
}) {
  const changed = active !== undefined && active !== value;
  return (
    <td className={`px-1 py-1 align-top ${changed ? "bg-amber-50" : ""}`}>
      <input aria-label={label} name={name} defaultValue={value} className={`${input} w-20`} inputMode="decimal" />
      {changed && <div className="text-xs text-text-secondary">{active === "" ? "—" : active}</div>}
    </td>
  );
}

const display = {
  money: (r: PriceRule | undefined, k: MoneyKey) => (r ? fromSantim(r[k]) : undefined),
  int: (r: PriceRule | undefined, k: IntKey) =>
    r === undefined
      ? undefined
      : k === "night_surcharge_bps"
        ? String(r.night_surcharge_bps / 100)
        : r[k] === null
          ? ""
          : String(r[k]),
};

export function RuleSetEditor({
  ruleSet,
  etag,
  active,
  categories,
  editable,
}: {
  ruleSet: RuleSet;
  etag: string;
  active: RuleSet | null;
  categories: { code: string; active_in_city: boolean }[];
  editable: boolean;
}) {
  const t = useTranslations("pricing");
  const s = useSubmit();
  const [rules, setRules] = useState<PriceRule[]>(ruleSet.rules);
  const [adjustments] = useState<ServiceAdjustment[]>(ruleSet.adjustments);
  const activeRule = (code: string) => active?.rules.find((r) => r.vehicle_category === code);
  const activeAdj = (code: string) => active?.adjustments.find((a) => a.service_type === code);
  const missing = categories.filter((c) => c.active_in_city && !rules.some((r) => r.vehicle_category === c.code));

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const parsed = readRules(form, rules);
    if (typeof parsed === "string") {
      s.setError(t("invalidCell", { cell: parsed }));
      return;
    }
    const adj: ServiceAdjustment[] = [];
    for (const a of adjustments) {
      const pct = String(form.get(`${a.service_type}:adjustment`) ?? "").trim();
      const pick = Number(form.get(`${a.service_type}:pickup`));
      const drop = Number(form.get(`${a.service_type}:dropoff`));
      const bps = Math.round(Number(pct) * 100);
      if (!/^-?\d{1,3}(\.\d{1,2})?$/.test(pct) || bps < -5000 || bps > 10000) {
        s.setError(t("invalidCell", { cell: `${a.service_type} %` }));
        return;
      }
      if (![pick, drop].every((n) => Number.isInteger(n) && n >= 0 && n <= 240)) {
        s.setError(t("invalidCell", { cell: `${a.service_type} min` }));
        return;
      }
      adj.push({ ...a, adjustment_bps: bps, free_wait_pickup_min: pick, free_wait_dropoff_min: drop });
    }
    const reason = String(form.get("reason") ?? "").trim();
    await s.run(() =>
      adminWrite<RuleSet>(
        "PUT",
        `pricing/rule-sets/${ruleSet.id}`,
        { notes: String(form.get("notes") ?? "").trim() || null, rules: parsed, adjustments: adj, reason },
        etag,
      ),
    );
  }

  const headers: [string, string][] = [
    ["base_fare_santim", t("col.base")],
    ["per_km_santim", t("col.perKm")],
    ["included_km", t("col.includedKm")],
    ["minimum_fare_santim", t("col.minimum")],
    ["per_minute_santim", t("col.perMinute")],
    ["included_weight_kg", t("col.includedKg")],
    ["per_extra_kg_santim", t("col.perExtraKg")],
    ["oversize_threshold_cm", t("col.oversizeCm")],
    ["oversize_item_fee_santim", t("col.oversizeFee")],
    ...HANDLING_FLAGS.map((f): [string, string] => [`handling:${f}`, t(`flag.${f}`)]),
    ["helper_fee_santim", t("col.helper")],
    ["floor_fee_santim", t("col.floor")],
    ["waiting_per_minute_santim", t("col.waiting")],
    ["night_surcharge_bps", t("col.nightPct")],
    ["rounding_santim", t("col.rounding")],
  ];

  function value(r: PriceRule, key: string): string | undefined {
    if (key === "included_km") return r.included_km;
    if (key.startsWith("handling:")) {
      const v = r.handling_fees[key.slice(9) as keyof PriceRule["handling_fees"]];
      return v === undefined ? "" : fromSantim(v);
    }
    if ((MONEY as string[]).includes(key)) return display.money(r, key as MoneyKey);
    return display.int(r, key as IntKey);
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-4">
      <fieldset disabled={!editable || s.busy} className="flex flex-col gap-4">
        <p className="text-sm text-text-secondary">{t("gridHint")}</p>
        <div className="overflow-x-auto">
          <table className="text-sm">
            <thead>
              <tr>
                <th scope="col" className="px-1 text-left">
                  {t("col.category")}
                </th>
                {headers.map(([key, label]) => (
                  <th key={key} scope="col" className="px-1 text-left text-xs font-medium">
                    {label}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rules.map((r) => {
                const a = activeRule(r.vehicle_category);
                return (
                  <tr key={r.vehicle_category} className="border-t border-border">
                    <th scope="row" className="px-1 py-1 text-left align-top font-medium">
                      {r.vehicle_category}
                    </th>
                    {headers.map(([key, label]) => (
                      <Cell
                        key={key}
                        name={`${r.vehicle_category}:${key}`}
                        value={value(r, key) ?? ""}
                        active={a ? value(a, key) : undefined}
                        label={`${r.vehicle_category} ${label}`}
                      />
                    ))}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        {editable && missing.length > 0 && (
          <div className="flex flex-wrap items-center gap-2 text-sm">
            <span className="text-warning">{t("missingPrices")}</span>
            {missing.map((c) => (
              <button
                key={c.code}
                type="button"
                className={secondary}
                onClick={() => setRules((rs) => [...rs, blankRule(c.code)])}
              >
                {t("addCategory", { code: c.code })}
              </button>
            ))}
          </div>
        )}

        <h3 className="font-semibold">{t("adjustments")}</h3>
        <table className="text-sm">
          <thead>
            <tr>
              <th scope="col" className="px-1 text-left">
                {t("col.service")}
              </th>
              <th scope="col" className="px-1 text-left">
                {t("col.adjustmentPct")}
              </th>
              <th scope="col" className="px-1 text-left">
                {t("col.freePickup")}
              </th>
              <th scope="col" className="px-1 text-left">
                {t("col.freeDropoff")}
              </th>
            </tr>
          </thead>
          <tbody>
            {adjustments.map((a) => {
              const was = activeAdj(a.service_type);
              return (
                <tr key={a.service_type} className="border-t border-border">
                  <th scope="row" className="px-1 py-1 text-left font-medium">
                    {a.service_type}
                  </th>
                  <Cell
                    name={`${a.service_type}:adjustment`}
                    value={String(a.adjustment_bps / 100)}
                    active={was ? String(was.adjustment_bps / 100) : undefined}
                    label={`${a.service_type} ${t("col.adjustmentPct")}`}
                  />
                  <Cell
                    name={`${a.service_type}:pickup`}
                    value={String(a.free_wait_pickup_min)}
                    active={was ? String(was.free_wait_pickup_min) : undefined}
                    label={`${a.service_type} ${t("col.freePickup")}`}
                  />
                  <Cell
                    name={`${a.service_type}:dropoff`}
                    value={String(a.free_wait_dropoff_min)}
                    active={was ? String(was.free_wait_dropoff_min) : undefined}
                    label={`${a.service_type} ${t("col.freeDropoff")}`}
                  />
                </tr>
              );
            })}
          </tbody>
        </table>

        {editable && (
          <>
            <label className="flex flex-col gap-1 text-sm">
              {t("notes")}
              <input name="notes" defaultValue={ruleSet.notes ?? ""} maxLength={1000} className={input} />
            </label>
            <ReasonField id="rules-reason" label={t("reason")} />
            <div>
              <button type="submit" className={button}>
                {t("saveDraft")}
              </button>
            </div>
          </>
        )}
      </fieldset>
      <Status error={s.error} done={s.done} />
    </form>
  );
}

// ------------------------------------------------------------------------ fee catalogue
const codes = (text: string): string[] | null => {
  const list = text
    .split(",")
    .map((x) => x.trim().toUpperCase())
    .filter(Boolean);
  return list.length ? list : null;
};

export function FeeItemsEditor({ ruleSet, etag, editable }: { ruleSet: RuleSet; etag: string; editable: boolean }) {
  const t = useTranslations("pricing");
  const s = useSubmit();
  const [rows, setRows] = useState<FeeItem[]>(ruleSet.fee_items);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const items: FeeItem[] = [];
    for (let i = 0; i < rows.length; i++) {
      const get = (k: string) => String(form.get(`fee${i}:${k}`) ?? "").trim();
      const amount = toSantim(get("amount"));
      if (amount === null || !/^[A-Z][A-Z0-9_]{1,39}$/.test(get("code").toUpperCase())) {
        s.setError(t("invalidCell", { cell: `#${i + 1}` }));
        return;
      }
      items.push({
        code: get("code").toUpperCase(),
        label_en: get("label_en"),
        label_am: get("label_am"),
        amount_santim: amount,
        vehicle_categories: codes(get("vehicles")),
        service_types: codes(get("services")),
        commission_applicable: form.get(`fee${i}:commission`) === "on",
        is_active: form.get(`fee${i}:active`) === "on",
      });
    }
    const reason = String(form.get("reason") ?? "").trim();
    await s.run(() => adminWrite("PUT", `pricing/rule-sets/${ruleSet.id}/fee-items`, { items, reason }, etag));
  }

  return (
    <form onSubmit={submit} className="flex flex-col gap-3">
      <fieldset disabled={!editable || s.busy} className="flex flex-col gap-3">
        {rows.length === 0 && <p className="text-sm text-text-secondary">{t("noFees")}</p>}
        {rows.map((f, i) => (
          <div key={i} className="grid grid-cols-2 gap-2 rounded-md border border-border p-3 text-sm md:grid-cols-4">
            <label className="flex flex-col gap-1">
              {t("fee.code")}
              <input name={`fee${i}:code`} defaultValue={f.code} required className={input} />
            </label>
            <label className="flex flex-col gap-1">
              {t("fee.labelEn")}
              <input name={`fee${i}:label_en`} defaultValue={f.label_en} required maxLength={100} className={input} />
            </label>
            <label className="flex flex-col gap-1">
              {t("fee.labelAm")}
              <input name={`fee${i}:label_am`} defaultValue={f.label_am} required maxLength={100} className={input} />
            </label>
            <label className="flex flex-col gap-1">
              {t("fee.amount")}
              <input name={`fee${i}:amount`} defaultValue={fromSantim(f.amount_santim)} required className={input} />
            </label>
            <label className="flex flex-col gap-1 md:col-span-2">
              {t("fee.vehicles")}
              <input name={`fee${i}:vehicles`} defaultValue={f.vehicle_categories?.join(", ") ?? ""} className={input} />
            </label>
            <label className="flex flex-col gap-1 md:col-span-2">
              {t("fee.services")}
              <input name={`fee${i}:services`} defaultValue={f.service_types?.join(", ") ?? ""} className={input} />
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" name={`fee${i}:commission`} defaultChecked={f.commission_applicable} />
              {t("fee.commission")}
            </label>
            <label className="flex items-center gap-2">
              <input type="checkbox" name={`fee${i}:active`} defaultChecked={f.is_active} />
              {t("fee.active")}
            </label>
            {editable && (
              <button type="button" className={secondary} onClick={() => setRows((r) => r.filter((_, j) => j !== i))}>
                {t("fee.remove")}
              </button>
            )}
          </div>
        ))}
        {editable && (
          <>
            <div>
              <button
                type="button"
                className={secondary}
                onClick={() =>
                  setRows((r) => [
                    ...r,
                    {
                      code: "",
                      label_en: "",
                      label_am: "",
                      amount_santim: 0,
                      vehicle_categories: null,
                      service_types: null,
                      commission_applicable: true,
                      is_active: true,
                    },
                  ])
                }
              >
                {t("fee.add")}
              </button>
            </div>
            <p className="text-xs text-text-secondary">{t("fee.hint")}</p>
            <ReasonField id="fees-reason" label={t("reason")} />
            <div>
              <button type="submit" className={button}>
                {t("saveFees")}
              </button>
            </div>
          </>
        )}
      </fieldset>
      <Status error={s.error} done={s.done} />
    </form>
  );
}

// ------------------------------------------------------------------------ publish
export function PublishForm({ ruleSetId, etag, production }: { ruleSetId: string; etag: string; production: boolean }) {
  const t = useTranslations("pricing");
  const s = useSubmit();
  const [approve, setApprove] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const reason = String(new FormData(e.currentTarget).get("reason") ?? "").trim();
    if (!window.confirm(approve ? t("confirmApprove") : t("confirmPublish"))) return;
    await s.run(() =>
      adminWrite("POST", `pricing/rule-sets/${ruleSetId}/publish`, { approve_prices: approve, reason }, etag),
    );
  }

  return (
    <form onSubmit={submit} className="flex max-w-xl flex-col gap-3">
      <fieldset disabled={s.busy} className="flex flex-col gap-3">
        <label className="flex items-start gap-2 text-sm">
          <input type="checkbox" checked={approve} onChange={(e) => setApprove(e.target.checked)} className="mt-1" />
          <span>{t("approvePrices")}</span>
        </label>
        {production && !approve && <p className="text-sm text-warning">{t("productionNeedsApproval")}</p>}
        <ReasonField id="publish-reason" label={approve ? t("approvalReason") : t("reason")} />
        <div>
          <button type="submit" className={button}>
            {t("publish")}
          </button>
        </div>
      </fieldset>
      <Status error={s.error} done={s.done} />
    </form>
  );
}

// ------------------------------------------------------------------------ commission
export function CommissionForm({ cityId, categories }: { cityId: string; categories: string[] }) {
  const t = useTranslations("pricing");
  const s = useSubmit();

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const pct = String(form.get("pct") ?? "").trim();
    const fee = toSantim(String(form.get("fee") ?? "0"));
    const bps = Math.round(Number(pct) * 100);
    if (!/^\d{1,3}(\.\d{1,2})?$/.test(pct) || bps > 10000 || fee === null) {
      s.setError(t("invalidCell", { cell: t("commissionPct") }));
      return;
    }
    const category = String(form.get("category") ?? "");
    if (!window.confirm(t("confirmCommission", { pct }))) return;
    await s.run(() =>
      adminWrite("POST", `pricing/commission-rules?city_id=${encodeURIComponent(cityId)}`, {
        vehicle_category: category || null,
        commission_bps: bps,
        service_fee_santim: fee,
        reason: String(form.get("reason") ?? "").trim(),
      }),
    );
  }

  return (
    <form onSubmit={submit} className="flex max-w-xl flex-col gap-3">
      <fieldset disabled={s.busy} className="flex flex-col gap-3 text-sm">
        <label className="flex flex-col gap-1">
          {t("commissionScope")}
          <select name="category" className={input} defaultValue="">
            <option value="">{t("cityDefault")}</option>
            {categories.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <label className="flex flex-col gap-1">
          {t("commissionPct")}
          <input name="pct" required inputMode="decimal" className={input} />
        </label>
        <label className="flex flex-col gap-1">
          {t("serviceFee")}
          <input name="fee" defaultValue="0.00" required inputMode="decimal" className={input} />
        </label>
        <ReasonField id="commission-reason" label={t("reason")} />
        <div>
          <button type="submit" className={button}>
            {t("saveCommission")}
          </button>
        </div>
      </fieldset>
      <Status error={s.error} done={s.done} />
    </form>
  );
}

// ------------------------------------------------------------------------ simulator
type Ref = {
  service_types: { code: string; name_en: string; offers_helpers: boolean; active_in_city: boolean }[];
  cargo_categories: { id: string; code: string; name_en: string }[];
};

type SimItem = {
  cargo: string;
  description: string;
  quantity: string;
  kg: string;
  l: string;
  w: string;
  h: string;
  flags: string[];
};

function OptionCell({ option }: { option: QuoteOption | undefined }) {
  const t = useTranslations("pricing");
  if (!option) return <td className="px-2 py-1">—</td>;
  if (!option.suitable)
    return <td className="px-2 py-1 text-text-secondary">{(option.unsuitable_reasons ?? []).join(", ")}</td>;
  return (
    <td className="px-2 py-1 align-top">
      <details>
        <summary className="cursor-pointer font-medium">
          {etb(option.total?.amount ?? 0)} ETB {option.recommended && <span className="text-success">★</span>}
        </summary>
        <ul className="mt-1 text-xs">
          {(option.breakdown ?? []).map((line) => (
            <li key={line.code} className="flex justify-between gap-4">
              <span>{line.label}</span>
              <span>{etb(line.amount.amount)}</span>
            </li>
          ))}
        </ul>
      </details>
      <span className="sr-only">{t("simulatorTotal")}</span>
    </td>
  );
}

export function Simulator({ reference, ruleSetId }: { reference: Ref; ruleSetId?: string }) {
  const t = useTranslations("pricing");
  const problemText = useAdminProblemText();
  const services = reference.service_types.filter((x) => x.active_in_city);
  const [items, setItems] = useState<SimItem[]>([
    { cargo: reference.cargo_categories[0]?.id ?? "", description: "Item", quantity: "1", kg: "1", l: "30", w: "30", h: "30", flags: [] },
  ]);
  const [result, setResult] = useState<Simulation | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    const form = new FormData(e.currentTarget);
    const num = (k: string) => Number(String(form.get(k) ?? "").trim());
    const point = (p: string) => ({ lat: num(`${p}_lat`), lng: num(`${p}_lng`), address_text: p });
    const body = {
      pickup: point("pickup"),
      dropoff: point("dropoff"),
      service_type: String(form.get("service_type")),
      items: items.map((it) => ({
        cargo_category_id: it.cargo,
        description: it.description || "Item",
        quantity: Number(it.quantity),
        weight_per_piece_g: Math.round(Number(it.kg) * 1000),
        length_cm: Number(it.l),
        width_cm: Number(it.w),
        height_cm: Number(it.h),
        fragile: it.flags.includes("FRAGILE"),
        keep_upright: it.flags.includes("KEEP_UPRIGHT"),
        keep_dry: it.flags.includes("KEEP_DRY"),
        two_person_lift: it.flags.includes("TWO_PERSON_LIFT"),
      })),
      helpers_count: num("helpers"),
      floors: { pickup: num("floors_pickup"), dropoff: num("floors_dropoff") },
      ...(ruleSetId ? { rule_set_id: ruleSetId } : {}),
    };
    setBusy(true);
    setError(null);
    const r = await adminWrite<Simulation>("POST", "pricing/simulate", body);
    setBusy(false);
    if (r.ok) setResult(r.data);
    else {
      setResult(null);
      setError(problemText(r.problem));
    }
  }

  const update = (i: number, patch: Partial<SimItem>) =>
    setItems((xs) => xs.map((x, j) => (j === i ? { ...x, ...patch } : x)));
  const field = (label: string, node: ReactNode) => (
    <label className="flex flex-col gap-1 text-sm">
      {label}
      {node}
    </label>
  );
  const categories = Array.from(
    new Set([...(result?.active ?? []), ...(result?.draft ?? [])].map((o) => o.vehicle_category.code)),
  );

  return (
    <div className="flex flex-col gap-4">
      <form onSubmit={submit} className="flex flex-col gap-3">
        <fieldset disabled={busy} className="flex flex-col gap-3">
          <div className="grid grid-cols-2 gap-2 md:grid-cols-4">
            {field(t("sim.pickupLat"), <input name="pickup_lat" defaultValue="9.0108" className={input} />)}
            {field(t("sim.pickupLng"), <input name="pickup_lng" defaultValue="38.7613" className={input} />)}
            {field(t("sim.dropoffLat"), <input name="dropoff_lat" defaultValue="8.9806" className={input} />)}
            {field(t("sim.dropoffLng"), <input name="dropoff_lng" defaultValue="38.7578" className={input} />)}
            {field(
              t("sim.service"),
              <select name="service_type" className={input}>
                {services.map((x) => (
                  <option key={x.code} value={x.code}>
                    {x.name_en}
                  </option>
                ))}
              </select>,
            )}
            {field(t("sim.helpers"), <input name="helpers" type="number" min={0} max={10} defaultValue={0} className={input} />)}
            {field(t("sim.floorsPickup"), <input name="floors_pickup" type="number" min={0} max={50} defaultValue={0} className={input} />)}
            {field(t("sim.floorsDropoff"), <input name="floors_dropoff" type="number" min={0} max={50} defaultValue={0} className={input} />)}
          </div>
          {items.map((it, i) => (
            <div key={i} className="grid grid-cols-2 gap-2 rounded-md border border-border p-2 md:grid-cols-8">
              {field(
                t("sim.cargo"),
                <select value={it.cargo} onChange={(e) => update(i, { cargo: e.target.value })} className={input}>
                  {reference.cargo_categories.map((c) => (
                    <option key={c.id} value={c.id}>
                      {c.name_en}
                    </option>
                  ))}
                </select>,
              )}
              {field(t("sim.quantity"), <input value={it.quantity} onChange={(e) => update(i, { quantity: e.target.value })} className={input} />)}
              {field(t("sim.kg"), <input value={it.kg} onChange={(e) => update(i, { kg: e.target.value })} className={input} />)}
              {field(t("sim.length"), <input value={it.l} onChange={(e) => update(i, { l: e.target.value })} className={input} />)}
              {field(t("sim.width"), <input value={it.w} onChange={(e) => update(i, { w: e.target.value })} className={input} />)}
              {field(t("sim.height"), <input value={it.h} onChange={(e) => update(i, { h: e.target.value })} className={input} />)}
              <div className="flex flex-col gap-1 text-xs md:col-span-2">
                {HANDLING_FLAGS.map((flag) => (
                  <label key={flag} className="flex items-center gap-1">
                    <input
                      type="checkbox"
                      checked={it.flags.includes(flag)}
                      onChange={(e) =>
                        update(i, { flags: e.target.checked ? [...it.flags, flag] : it.flags.filter((f) => f !== flag) })
                      }
                    />
                    {t(`flag.${flag}`)}
                  </label>
                ))}
              </div>
            </div>
          ))}
          <div className="flex gap-2">
            <button
              type="button"
              className={secondary}
              onClick={() => setItems((xs) => [...xs, { ...xs[xs.length - 1], description: "Item" }])}
            >
              {t("sim.addItem")}
            </button>
            {items.length > 1 && (
              <button type="button" className={secondary} onClick={() => setItems((xs) => xs.slice(0, -1))}>
                {t("sim.removeItem")}
              </button>
            )}
            <button type="submit" className={button}>
              {t("sim.run")}
            </button>
          </div>
        </fieldset>
      </form>
      {error && (
        <p role="alert" className="text-sm text-error">
          {error}
        </p>
      )}
      {result && (
        <div aria-live="polite" className="flex flex-col gap-2">
          <p className="text-sm">
            {t("sim.route", {
              km: (result.route.distance_m / 1000).toFixed(1),
              min: Math.round(result.route.duration_s / 60),
              source: result.route.distance_source,
            })}
          </p>
          <table className="text-sm">
            <thead>
              <tr>
                <th scope="col" className="px-2 text-left">
                  {t("col.category")}
                </th>
                <th scope="col" className="px-2 text-left">
                  {t("sim.active", { v: result.active_version ?? "—" })}
                </th>
                {result.draft && (
                  <th scope="col" className="px-2 text-left">
                    {t("sim.draft", { v: result.draft_version ?? "—" })}
                  </th>
                )}
              </tr>
            </thead>
            <tbody>
              {categories.map((code) => (
                <tr key={code} className="border-t border-border">
                  <th scope="row" className="px-2 py-1 text-left font-medium">
                    {code}
                  </th>
                  <OptionCell option={result.active?.find((o) => o.vehicle_category.code === code)} />
                  {result.draft && <OptionCell option={result.draft.find((o) => o.vehicle_category.code === code)} />}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
