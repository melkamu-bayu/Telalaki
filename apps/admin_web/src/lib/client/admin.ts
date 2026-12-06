import type { Problem } from "@/lib/shared/problem";

import type { BffResult } from "./bff";

export type WriteResult<T> = BffResult<T> & { etag?: string };

/**
 * Sends an admin write through the BFF (same-origin, CSRF header, session cookie).
 * ``ifMatch`` carries the ETag of a versioned resource; the new ETag comes back.
 * ``idempotencyKey`` (a UUID) makes a retried write return the first answer: reuse the same
 * key when the user retries the same action.
 */
export async function adminWrite<T = unknown>(
  method: "POST" | "PATCH" | "PUT",
  path: string,
  body: unknown = {},
  ifMatch?: string,
  idempotencyKey?: string,
): Promise<WriteResult<T>> {
  let response: Response;
  const headers: Record<string, string> = { "Content-Type": "application/json", "X-Telalaki-CSRF": "1" };
  if (ifMatch) headers["If-Match"] = ifMatch;
  if (idempotencyKey) headers["Idempotency-Key"] = idempotencyKey;
  try {
    response = await fetch(`/bff/admin/${path}`, {
      method,
      credentials: "same-origin",
      headers,
      body: JSON.stringify(body),
    });
  } catch {
    return { ok: false, problem: { status: 0, code: "NETWORK_ERROR" } };
  }
  if (response.status === 204) return { ok: true, data: undefined as T };
  const data = (await response.json().catch(() => null)) as unknown;
  if (response.ok) return { ok: true, data: data as T, etag: response.headers.get("etag") ?? undefined };
  const p = (data ?? {}) as Partial<Problem>;
  return {
    ok: false,
    problem: { ...p, status: response.status, code: typeof p.code === "string" ? p.code : "UNEXPECTED_RESPONSE" },
  };
}
