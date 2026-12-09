import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { FitMatrixEditor, PatchForm, type FieldSpec } from "@/components/admin/catalog-forms";
import { Denied, PageHeader, ProblemPanel, param } from "@/components/admin/ui";
import { activeCities, adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { CargoCategory, FitMatrix, ServiceType, VehicleCategory } from "@/lib/shared/admin-types";

const TABS = ["vehicle-categories", "cargo-categories", "service-types", "fit-matrix"] as const;
type Tab = (typeof TABS)[number];

const PHOTO_ANGLES = ["FRONT", "BACK", "LEFT", "RIGHT", "CARGO_AREA", "CARRIER_BOX", "TRUNK", "INTERIOR_SEATS_FOLDED"];
const DOCUMENTS = ["LIBRE", "INSURANCE", "INSPECTION"];
const STUCK = ["DRIVER_ASSIGNED", "ARRIVED_AT_PICKUP", "LOADING", "IN_TRANSIT", "ARRIVED_AT_DROPOFF"];
// DOC-13 (settings): activating these classes in production waits for Q-17/Q-18.
const OPEN_QUESTION_CLASSES = new Set(["TWO_WHEELER", "PASSENGER_CAR", "SUV_WAGON"]);

const yesNo = (v: boolean) => (v ? "✓" : "—");

/** AS-30 vehicle and cargo categories, AS-35 service types, AS-36 fit matrix (config.catalog). */
export default async function CatalogPage({ searchParams }: PageProps<"/catalog">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("config.catalog")) return <Denied />;
  const t = await getTranslations("catalog");
  const tabParam = param((await searchParams).tab);
  const tab: Tab = TABS.find((x) => x === tabParam) ?? "vehicle-categories";
  const cities = (await activeCities()).map((c) => ({ id: c.id, name: c.name_en }));

  const names: FieldSpec[] = [
    { name: "name_en", label: t("nameEn"), kind: "text", max: 80 },
    { name: "name_am", label: t("nameAm"), kind: "text", max: 80 },
  ];

  let body;
  if (tab === "vehicle-categories") {
    const r = await adminGet<{ items: VehicleCategory[] }>("/vehicle-categories");
    body = !r.ok ? (
      <ProblemPanel problem={r.problem} />
    ) : (
      <ul className="flex flex-col gap-3">
        {r.data.items.map((c) => (
          <li key={c.id} className="rounded-md border border-border bg-white p-4">
            <div className="mb-2 flex flex-wrap items-baseline gap-3">
              <h2 className="font-semibold">
                {c.name_en} · {c.name_am}
              </h2>
              <code className="text-xs">{c.code}</code>
              <span className="text-sm text-text-secondary">
                {c.vehicle_class} · {c.cargo_space_type}
              </span>
              <span className={`text-sm ${c.is_active ? "text-success" : "text-text-secondary"}`}>
                {c.is_active ? t("active") : t("inactive")}
              </span>
            </div>
            <p className="mb-2 text-sm">
              {t("limits", {
                kg: c.max_weight_kg,
                m3: String(c.max_volume_m3),
                l: c.max_length_cm,
                w: c.max_width_cm,
                h: c.max_height_cm,
              })}
              {" · "}
              {t("helpers", { n: c.max_helpers })}
              {" · "}
              {t("weather")}: {yesNo(c.is_weather_protected)}
            </p>
            <p className="mb-2 text-sm text-text-secondary">
              {t("requires", { docs: c.required_documents.join(", ") || "—", photos: c.required_photos.join(", ") })}
            </p>
            <p className="mb-3 text-sm text-text-secondary">
              {t("cities")}: {cities.filter((x) => c.cities[x.id]).map((x) => x.name).join(", ") || "—"}
            </p>
            <PatchForm
              path={`vehicle-categories/${c.id}`}
              original={c}
              warning={OPEN_QUESTION_CLASSES.has(c.vehicle_class) ? t("openQuestionWarning") : undefined}
              fields={[
                ...names,
                { name: "max_weight_kg", label: t("maxWeight"), kind: "int", min: 1, max: 100_000 },
                { name: "max_volume_m3", label: t("maxVolume"), kind: "decimal", min: 0.01, max: 1000 },
                { name: "max_length_cm", label: t("maxLength"), kind: "int", min: 1, max: 2000 },
                { name: "max_width_cm", label: t("maxWidth"), kind: "int", min: 1, max: 500 },
                { name: "max_height_cm", label: t("maxHeight"), kind: "int", min: 1, max: 500 },
                { name: "max_helpers", label: t("maxHelpers"), kind: "int", min: 0, max: 10 },
                { name: "sort_order", label: t("sortOrder"), kind: "int", min: 0, max: 10_000 },
                { name: "is_weather_protected", label: t("weather"), kind: "bool" },
                { name: "is_active", label: t("active"), kind: "bool" },
                { name: "required_documents", label: t("requiredDocuments"), kind: "multi", options: DOCUMENTS },
                { name: "required_photos", label: t("requiredPhotos"), kind: "multi", options: PHOTO_ANGLES },
                { name: "cities", label: t("cities"), kind: "cities", cities },
              ]}
            />
          </li>
        ))}
      </ul>
    );
  } else if (tab === "cargo-categories") {
    const r = await adminGet<{ items: CargoCategory[] }>("/cargo-categories");
    body = !r.ok ? (
      <ProblemPanel problem={r.problem} />
    ) : (
      <ul className="flex flex-col gap-3">
        {r.data.items.map((c) => (
          <li key={c.id} className="rounded-md border border-border bg-white p-4">
            <div className="mb-2 flex flex-wrap items-baseline gap-3">
              <h2 className="font-semibold">
                {c.name_en} · {c.name_am}
              </h2>
              <code className="text-xs">{c.code}</code>
              {c.is_prohibited && <span className="text-sm font-medium text-error">{t("prohibited")}</span>}
              <span className={`text-sm ${c.is_active ? "text-success" : "text-text-secondary"}`}>
                {c.is_active ? t("active") : t("inactive")}
              </span>
            </div>
            <p className="mb-3 text-sm text-text-secondary">
              {t("surcharge", { pct: (c.surcharge_bps / 100).toFixed(2) })} · {t("suggestsHelpers")}: {yesNo(c.suggests_helpers)} ·{" "}
              {t("requiresDimensions")}: {yesNo(c.requires_dimensions)} · {t("requiresPhoto")}: {yesNo(c.requires_photo)}
            </p>
            <PatchForm
              path={`cargo-categories/${c.id}`}
              original={c}
              fields={[
                ...names,
                { name: "surcharge_bps", label: t("surchargeBps"), kind: "int", min: 0, max: 10_000 },
                { name: "sort_order", label: t("sortOrder"), kind: "int", min: 0, max: 10_000 },
                { name: "suggests_helpers", label: t("suggestsHelpers"), kind: "bool" },
                { name: "requires_dimensions", label: t("requiresDimensions"), kind: "bool" },
                { name: "requires_photo", label: t("requiresPhoto"), kind: "bool" },
                { name: "is_prohibited", label: t("prohibited"), kind: "bool" },
                { name: "is_active", label: t("active"), kind: "bool" },
              ]}
            />
          </li>
        ))}
      </ul>
    );
  } else if (tab === "service-types") {
    const r = await adminGet<{ items: ServiceType[] }>("/service-types");
    body = !r.ok ? (
      <ProblemPanel problem={r.problem} />
    ) : (
      <ul className="flex flex-col gap-3">
        {r.data.items.map((s) => (
          <li key={s.id} className="rounded-md border border-border bg-white p-4">
            <div className="mb-2 flex flex-wrap items-baseline gap-3">
              <h2 className="font-semibold">
                {s.name_en} · {s.name_am}
              </h2>
              <code className="text-xs">{s.code}</code>
              <span className={`text-sm ${s.is_active ? "text-success" : "text-text-secondary"}`}>
                {s.is_active ? t("active") : t("inactive")}
              </span>
            </div>
            <p className="mb-2 text-sm text-text-secondary">
              {t("offersHelpers")}: {yesNo(s.offers_helpers)} · {t("loadingStep")}: {yesNo(s.has_loading_step)} ·{" "}
              {t("defaultCargo")}: {s.default_cargo_category_codes.join(", ") || "—"}
            </p>
            <p className="mb-3 text-sm text-text-secondary">
              {t("cities")}: {cities.filter((x) => s.cities[x.id]).map((x) => x.name).join(", ") || "—"}
            </p>
            <PatchForm
              path={`service-types/${s.id}`}
              original={s}
              fields={[
                ...names,
                { name: "sort_order", label: t("sortOrder"), kind: "int", min: 0, max: 10_000 },
                { name: "offers_helpers", label: t("offersHelpers"), kind: "bool" },
                { name: "has_loading_step", label: t("loadingStep"), kind: "bool" },
                { name: "is_active", label: t("active"), kind: "bool" },
                { name: "stuck_alert_minutes", label: t("stuckMinutes"), kind: "minutes", keys: STUCK },
                { name: "cities", label: t("cities"), kind: "cities", cities },
              ]}
            />
          </li>
        ))}
      </ul>
    );
  } else {
    const r = await adminGet<FitMatrix>("/fit-matrix");
    body = !r.ok ? <ProblemPanel problem={r.problem} /> : <FitMatrixEditor matrix={r.data} />;
  }

  return (
    <div>
      <PageHeader title={t("title")} />
      <nav aria-label={t("tabs")} className="mb-4 flex gap-1 border-b border-border">
        {TABS.map((key) => (
          <Link
            key={key}
            href={`/catalog?tab=${key}`}
            aria-current={key === tab ? "page" : undefined}
            className="-mb-px border-b-2 border-transparent px-3 py-2 text-sm aria-[current=page]:border-primary aria-[current=page]:font-medium"
          >
            {t(`tab.${key}`)}
          </Link>
        ))}
      </nav>
      <p className="mb-4 text-sm text-text-secondary">{t("createLater")}</p>
      {body}
    </div>
  );
}
