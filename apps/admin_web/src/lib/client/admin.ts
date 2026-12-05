import type { Problem } from "@/lib/shared/problem";

import type { BffResult } from "./bff";

/** Sends an admin write through the BFF (same-origin, CSRF header, session cookie). */
export async function adminWrite<T = unknown>(
  method: "POST" | "PATCH" | "PUT",
  path: string,
  body: unknown = {},
): Promise<BffResult<T>> {
  let response: Response;
  try {
    response = await fetch(`/bff/admin/${path}`, {
      method,
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Telalaki-CSRF": "1" },
      body: JSON.stringify(body),
    });
  } catch {
    return { ok: false, problem: { status: 0, code: "NETWORK_ERROR" } };
  }
  if (response.status === 204) return { ok: true, data: undefined as T };
  const data = (await response.json().catch(() => null)) as unknown;
  if (response.ok) return { ok: true, data: data as T };
  const p = (data ?? {}) as Partial<Problem>;
  return {
    ok: false,
    problem: { ...p, status: response.status, code: typeof p.code === "string" ? p.code : "UNEXPECTED_RESPONSE" },
  };
}
