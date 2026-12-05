import Link from "next/link";
import { getTranslations } from "next-intl/server";
import type { ReactNode } from "react";

import type { AdminMe } from "@/lib/server/session";
import { visibleSections } from "@/lib/shared/navigation";

import { IdleWatcher } from "./idle-watcher";
import { LogoutButton } from "./logout-button";

/** Portal frame (DOC-13 §1): sidebar with only the sections the admin may open, top bar. */
export async function Shell({ admin, children }: { admin: AdminMe; children: ReactNode }) {
  const t = await getTranslations();
  const sections = visibleSections(admin.permissions);
  return (
    <div className="flex min-h-screen">
      <nav aria-label="Main" className="w-60 shrink-0 border-r border-border bg-white p-4">
        <p className="mb-6 text-lg font-semibold text-primary">{t("common.appName")}</p>
        <ul className="flex flex-col gap-1">
          {admin.permissions.includes("dashboard.view") && (
            <li>
              <Link href="/" className="block rounded px-3 py-2 hover:bg-primary-container">
                {t("nav.dashboard")}
              </Link>
            </li>
          )}
          {sections.map((s) => (
            <li key={s.slug}>
              <Link href={`/${s.slug}`} className="block rounded px-3 py-2 hover:bg-primary-container">
                {t(`nav.${s.key}`)}
              </Link>
            </li>
          ))}
        </ul>
      </nav>
      <div className="flex flex-1 flex-col">
        <header className="flex items-center justify-end gap-4 border-b border-border bg-white px-6 py-3">
          <span className="text-sm text-text-secondary">{t("portal.signedInAs", { name: admin.full_name })}</span>
          <LogoutButton />
        </header>
        <main className="flex-1 p-8">{children}</main>
      </div>
      <IdleWatcher sessionExpiresAt={admin.session_expires_at} />
    </div>
  );
}
