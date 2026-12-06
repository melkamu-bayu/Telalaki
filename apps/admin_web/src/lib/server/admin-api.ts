import "server-only";

import { cookies } from "next/headers";
import { redirect } from "next/navigation";

import type { Problem } from "@/lib/shared/problem";

import { callBackend } from "./backend";
import { readConfig } from "./config";
import { SESSION_COOKIE } from "./session";

export type ReadResult<T> = { ok: true; data: T; etag?: string } | { ok: false; problem: Problem };

/**
 * Admin API read for Server Components, with the admin's session. An expired session goes
 * back to sign-in; other problems (403 outside the admin's city, 404, 503) are returned for
 * the page to show.
 */
export async function adminGet<T>(path: string, query?: Record<string, string | number | undefined | null>) {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) redirect("/login?reason=expired");
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(query ?? {})) {
    if (value !== undefined && value !== null && value !== "") params.set(key, String(value));
  }
  const search = params.size ? `?${params}` : "";
  const result = await callBackend<T>(`${path}${search}`, { token });
  if (!result.ok && result.problem.status === 401) redirect("/login?reason=expired");
  return (result.ok ? { ok: true, data: result.data, etag: result.etag } : result) as ReadResult<T>;
}

export type City = { id: string; name_en: string; name_am: string };

/** Active cities from the public app configuration (API-014), for names in lists and forms. */
export async function activeCities(): Promise<City[]> {
  const { apiUrl } = readConfig();
  try {
    const response = await fetch(`${apiUrl}/v1/catalog/app-config`, {
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal: AbortSignal.timeout(10_000),
    });
    if (!response.ok) return [];
    const body = (await response.json()) as { cities?: City[] };
    return Array.isArray(body.cities) ? body.cities : [];
  } catch {
    return [];
  }
}
