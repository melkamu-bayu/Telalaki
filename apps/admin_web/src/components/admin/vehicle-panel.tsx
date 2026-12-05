import Link from "next/link";
import { getTranslations } from "next-intl/server";

import { DocumentReviewForm, ImageViewer, VehicleReviewForm, VehicleSuspend } from "@/components/admin/review-actions";
import { Facts, StatusChip, formatDate } from "@/components/admin/ui";
import type { AdminVehicleDetail, ReviewDocument } from "@/lib/shared/admin-types";

export async function DocumentCard({
  basePath,
  document,
  mayReview,
  licence = false,
  extraImages = [],
}: {
  basePath: string;
  document: ReviewDocument;
  mayReview: boolean;
  licence?: boolean;
  extraImages?: { label: string; url: string | null }[];
}) {
  const t = await getTranslations("review");
  const td = await getTranslations("docTypes");
  const tr = await getTranslations("reasons");
  const sides = Object.entries(document.files);
  const images = [
    ...sides.map(([side, link]) => ({ label: t(`side.${side}`), url: link?.url ?? null })),
    ...extraImages,
  ];
  return (
    <article className="mb-4 rounded-md border border-border p-4" aria-label={td.has(document.doc_type) ? td(document.doc_type) : document.doc_type}>
      <header className="mb-2 flex flex-wrap items-center gap-3">
        <h3 className="font-medium">{td.has(document.doc_type) ? td(document.doc_type) : document.doc_type}</h3>
        <StatusChip status={document.status} />
        <span className="text-sm text-text-secondary">{t("uploaded", { date: formatDate(document.created_at) })}</span>
      </header>
      <Facts
        rows={[
          [t("documentNumber"), document.document_number],
          [t("expiresOn"), formatDate(document.expires_on)],
          ...(document.rejection_code
            ? ([[t("rejection"), [tr.has(document.rejection_code) ? tr(document.rejection_code) : document.rejection_code, document.rejection_note].filter(Boolean).join(" — ")]] as [string, string][])
            : []),
        ]}
      />
      {sides.length > 0 && (
        <div className="mt-3">
          <ImageViewer images={images} />
        </div>
      )}
      {mayReview && <DocumentReviewForm basePath={basePath} document={document} licence={licence} />}
    </article>
  );
}

/** Vehicle review panel: class-specific documents and photos next to the declared cargo space. */
export async function VehiclePanel({
  vehicle,
  mayVerify,
  showLink = true,
}: {
  vehicle: AdminVehicleDetail;
  mayVerify: boolean;
  showLink?: boolean;
}) {
  const t = await getTranslations("vehicles");
  const tp = await getTranslations("photoAngles");
  const tr = await getTranslations("reasons");
  const present = new Set(vehicle.review_documents.filter((d) => d.status !== "SUPERSEDED").map((d) => d.doc_type));
  const missingDocs = vehicle.required_documents.filter((d) => !present.has(d));
  const photos = new Map(vehicle.review_photos.map((p) => [p.angle, p.file?.url ?? null]));
  return (
    <div>
      <div className="mb-3 flex flex-wrap items-center gap-3">
        <h3 className="text-base font-semibold">
          {vehicle.make} {vehicle.model} · {vehicle.plate_region} {vehicle.plate_code} {vehicle.plate_number}
        </h3>
        <StatusChip status={vehicle.status} />
        {showLink && (
          <Link href={`/vehicles/${vehicle.id}`} className="text-sm text-primary underline">
            {t("open")}
          </Link>
        )}
      </div>
      <Facts
        rows={[
          [t("category"), vehicle.category_code],
          [t("year"), vehicle.year ?? "—"],
          [t("colour"), vehicle.colour],
          [t("owner"), vehicle.owner_is_driver ? t("ownerIsDriver") : vehicle.owner_name],
          [t("declaredCapacity"), `${vehicle.capacity_kg} kg`],
          [t("declaredSpace"), `${vehicle.cargo_length_cm} × ${vehicle.cargo_width_cm} × ${vehicle.cargo_height_cm} cm`],
          [t("weatherCover"), vehicle.has_weather_cover ? t("yes") : t("no")],
          [t("nextExpiry"), formatDate(vehicle.next_expiry)],
          ...(vehicle.reason_code
            ? ([[t("reason"), [tr.has(vehicle.reason_code) ? tr(vehicle.reason_code) : vehicle.reason_code, vehicle.reason_note].filter(Boolean).join(" — ")]] as [string, string][])
            : []),
        ]}
      />
      <h4 className="mt-4 mb-2 font-medium">{t("photos")}</h4>
      <ImageViewer images={vehicle.required_photos.map((angle) => ({ label: tp.has(angle) ? tp(angle) : angle, url: photos.get(angle) ?? null }))} />
      <h4 className="mt-4 mb-2 font-medium">{t("documents")}</h4>
      {missingDocs.length > 0 && (
        <p className="mb-2 text-sm text-warning">{t("missingDocuments", { list: missingDocs.join(", ") })}</p>
      )}
      {vehicle.review_documents.map((doc) => (
        <DocumentCard key={doc.id} basePath={`vehicles/${vehicle.id}`} document={doc} mayReview={mayVerify} />
      ))}
      {mayVerify && <VehicleReviewForm vehicle={vehicle} />}
      {mayVerify && vehicle.status === "APPROVED" && (
        <div className="mt-4">
          <VehicleSuspend vehicleId={vehicle.id} />
        </div>
      )}
    </div>
  );
}
