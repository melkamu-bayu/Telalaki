import "server-only";

/**
 * BFF configuration from server-only environment variables (DOC-20 §7).
 * - ADMIN_API_URL: backend base URL as seen from this server (never exposed to browsers).
 * - ADMIN_WEB_ORIGIN: the portal's public origin, used for the CSRF Origin check.
 * - ADMIN_MEDIA_ORIGIN (optional): object-store origin of signed review images, allowed by the CSP
 *   in src/proxy.ts.
 * Production refuses to run with missing values or a non-https origin.
 */
export type BffConfig = { apiUrl: string; origin: string };

export function readConfig(env: NodeJS.ProcessEnv = process.env): BffConfig {
  const production = env.NODE_ENV === "production" && env.TELALAKI_ENV !== "local";
  const apiUrl = env.ADMIN_API_URL ?? (production ? "" : "http://localhost:8000");
  const origin = env.ADMIN_WEB_ORIGIN ?? (production ? "" : "http://localhost:3000");
  if (!apiUrl || !origin) {
    throw new Error("ADMIN_API_URL and ADMIN_WEB_ORIGIN are required in production");
  }
  if (production && !origin.startsWith("https://")) {
    throw new Error("ADMIN_WEB_ORIGIN must use https outside local development (DOC-18 §6)");
  }
  return { apiUrl: apiUrl.replace(/\/$/, ""), origin: new URL(origin).origin };
}
