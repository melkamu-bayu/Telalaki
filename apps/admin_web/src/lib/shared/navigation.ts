/**
 * Sidebar sections (DOC-13 §1) with the permission each needs. Items the admin
 * lacks are hidden; opening one by URL shows "access denied" (TC-ADM-005).
 */
export type Section = {
  slug: string;
  permission: string;
  /** Message key under `nav`. */
  key: string;
};

export const SECTIONS: readonly Section[] = [
  { slug: "live-map", permission: "trips.monitor", key: "liveMap" },
  { slug: "trips", permission: "trips.view", key: "trips" },
  { slug: "customers", permission: "customers.view", key: "customers" },
  { slug: "drivers", permission: "drivers.view", key: "drivers" },
  { slug: "vehicles", permission: "vehicles.view", key: "vehicles" },
  { slug: "support", permission: "support.view", key: "support" },
  { slug: "finance", permission: "finance.view", key: "finance" },
  { slug: "pricing", permission: "pricing.view", key: "pricing" },
  { slug: "promotions", permission: "promotions.manage", key: "promotions" },
  { slug: "reports", permission: "reports.view", key: "reports" },
  { slug: "catalog", permission: "config.catalog", key: "catalog" },
  { slug: "configuration", permission: "config.settings", key: "configuration" },
  { slug: "admin-users", permission: "admins.manage", key: "adminUsers" },
  { slug: "audit", permission: "audit.view", key: "audit" },
];

export function sectionBySlug(slug: string): Section | undefined {
  return SECTIONS.find((s) => s.slug === slug);
}

export function visibleSections(permissions: readonly string[]): Section[] {
  const granted = new Set(permissions);
  return SECTIONS.filter((s) => granted.has(s.permission));
}
