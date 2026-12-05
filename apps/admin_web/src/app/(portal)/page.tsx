import { getTranslations } from "next-intl/server";
import { redirect } from "next/navigation";

import { getAdmin } from "@/lib/server/session";

/** Landing page. The dashboard (AS-04) is built in a later milestone. */
export default async function HomePage() {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  const t = await getTranslations("portal");
  return (
    <div className="max-w-2xl">
      <h1 className="mb-2 text-2xl font-semibold">{t("welcome", { name: admin.full_name })}</h1>
      <p className="mb-6 text-text-secondary">{t("foundation")}</p>
      <h2 className="mb-2 font-medium">{t("roles")}</h2>
      <ul className="list-disc pl-6">
        {admin.roles.map((r) => (
          <li key={`${r.role}-${r.city_id ?? "all"}`}>
            {r.name} ({r.city_id ?? t("allCities")})
          </li>
        ))}
      </ul>
    </div>
  );
}
