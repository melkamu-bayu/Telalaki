import Link from "next/link";
import { getTranslations } from "next-intl/server";
import { notFound, redirect } from "next/navigation";

import { Denied, PageHeader, Panel, ProblemPanel } from "@/components/admin/ui";
import { VehiclePanel } from "@/components/admin/vehicle-panel";
import { adminGet } from "@/lib/server/admin-api";
import { getAdmin } from "@/lib/server/session";
import type { AdminVehicleDetail } from "@/lib/shared/admin-types";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;

/** AS-12 vehicle detail and review (API-241…244). */
export default async function VehiclePage({ params }: PageProps<"/vehicles/[id]">) {
  const { id } = await params;
  if (!UUID.test(id)) notFound();
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  if (!admin.permissions.includes("vehicles.view")) return <Denied />;
  const t = await getTranslations("vehicles");
  const result = await adminGet<AdminVehicleDetail>(`/vehicles/${id}`);
  return (
    <div className="max-w-6xl">
      <p className="mb-2 text-sm">
        <Link href="/vehicles" className="text-primary underline">
          {t("back")}
        </Link>
      </p>
      <PageHeader title={t("detailTitle")}>
        {result.ok && admin.permissions.includes("drivers.view") && (
          <Link href={`/drivers/${result.data.driver_id}`} className="text-sm text-primary underline">
            {t("openDriver")}
          </Link>
        )}
      </PageHeader>
      {result.ok ? (
        <Panel title={t("review")}>
          <VehiclePanel vehicle={result.data} mayVerify={admin.permissions.includes("vehicles.verify")} showLink={false} />
        </Panel>
      ) : (
        <ProblemPanel problem={result.problem} />
      )}
    </div>
  );
}
