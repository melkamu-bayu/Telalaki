import { getTranslations } from "next-intl/server";
import { notFound, redirect } from "next/navigation";

import { getAdmin } from "@/lib/server/session";
import { sectionBySlug } from "@/lib/shared/navigation";

/**
 * Placeholder for screens of later milestones. The permission check is real: an admin who
 * opens a section by URL without the permission sees "access denied" (TC-ADM-005); the data
 * endpoints behind each screen check permissions again in the backend.
 */
export default async function SectionPage({ params }: PageProps<"/[section]">) {
  const section = sectionBySlug((await params).section);
  if (!section) notFound();
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  const t = await getTranslations();
  if (!admin.permissions.includes(section.permission)) {
    return (
      <div role="alert" className="max-w-xl">
        <h1 className="mb-2 text-2xl font-semibold">{t("portal.denied")}</h1>
        <p>{t("portal.deniedBody")}</p>
      </div>
    );
  }
  return (
    <div className="max-w-xl">
      <h1 className="mb-2 text-2xl font-semibold">{t(`nav.${section.key}`)}</h1>
      <p className="text-text-secondary">{t("portal.notBuilt")}</p>
    </div>
  );
}
