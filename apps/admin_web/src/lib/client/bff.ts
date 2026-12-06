import type { Problem } from "@/lib/shared/problem";

export type BffResult<T> = { ok: true; data: T } | { ok: false; problem: Problem };

/** Calls a BFF auth action from the browser. Same-origin, with the CSRF header (DOC-18 §5). */
export async function bff<T = unknown>(action: string, body: unknown = {}): Promise<BffResult<T>> {
  let response: Response;
  try {
    response = await fetch(`/bff/auth/${action}`, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "X-Telalaki-CSRF": "1" },
      body: JSON.stringify(body),
    });
  } catch {
    return { ok: false, problem: { status: 0, code: "NETWORK_ERROR" } };
  }
  const data = (await response.json().catch(() => null)) as unknown;
  if (response.ok) return { ok: true, data: data as T };
  const p = (data ?? {}) as Partial<Problem>;
  return {
    ok: false,
    problem: { ...p, status: response.status, code: typeof p.code === "string" ? p.code : "UNEXPECTED_RESPONSE" },
  };
}

/** mm:ss for a wait in seconds. */
export function formatWait(seconds: number): string {
  const m = Math.floor(seconds / 60).toString().padStart(2, "0");
  const s = (seconds % 60).toString().padStart(2, "0");
  return `${m}:${s}`;
}
