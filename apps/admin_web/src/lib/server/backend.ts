import "server-only";

import { stringList, type Problem } from "@/lib/shared/problem";

import { readConfig } from "./config";

export type BackendResult<T> =
  | { ok: true; status: number; data: T; etag?: string }
  | { ok: false; problem: Problem };

type CallOptions = {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  /** Admin session or pre-MFA token (sent as a bearer token, never to the browser). */
  token?: string;
  /** Browser address, forwarded for the backend's per-IP limits (trusted only behind the ingress). */
  clientIp?: string | null;
  userAgent?: string | null;
  /** Optimistic concurrency on versioned admin resources (DOC-10 §7). */
  ifMatch?: string | null;
  /** Retries of (I) writes return the first answer (DOC-10 §5). */
  idempotencyKey?: string | null;
};

const TIMEOUT_MS = 15_000;

/** Calls the Admin API (`/v1/admin/...`). Network failures become a 503 problem. */
export async function callBackend<T>(path: string, options: CallOptions = {}): Promise<BackendResult<T>> {
  const { apiUrl } = readConfig();
  const headers: Record<string, string> = { Accept: "application/json", "X-Request-Id": crypto.randomUUID() };
  if (options.body !== undefined) headers["Content-Type"] = "application/json";
  if (options.token) headers.Authorization = `Bearer ${options.token}`;
  if (options.clientIp) headers["X-Forwarded-For"] = options.clientIp;
  if (options.userAgent) headers["User-Agent"] = options.userAgent.slice(0, 500);
  if (options.ifMatch) headers["If-Match"] = options.ifMatch;
  if (options.idempotencyKey) headers["Idempotency-Key"] = options.idempotencyKey;
  let response: Response;
  try {
    response = await fetch(`${apiUrl}/v1/admin${path}`, {
      method: options.method ?? "GET",
      headers,
      body: options.body === undefined ? undefined : JSON.stringify(options.body),
      cache: "no-store",
      signal: AbortSignal.timeout(TIMEOUT_MS),
    });
  } catch {
    return { ok: false, problem: { status: 503, code: "SERVICE_UNAVAILABLE", title: "Service unavailable" } };
  }
  const text = await response.text();
  let body: unknown = null;
  try {
    body = text ? JSON.parse(text) : null;
  } catch {
    body = null;
  }
  if (response.ok) {
    const etag = response.headers.get("etag") ?? undefined;
    return { ok: true, status: response.status, data: body as T, ...(etag ? { etag } : {}) };
  }
  const raw = (body ?? {}) as Record<string, unknown>;
  return {
    ok: false,
    problem: {
      status: response.status,
      code: typeof raw.code === "string" ? raw.code : "UNEXPECTED_RESPONSE",
      title: typeof raw.title === "string" ? raw.title : undefined,
      errors: Array.isArray(raw.errors) ? (raw.errors as Problem["errors"]) : undefined,
      retry_after: typeof raw.retry_after === "number" ? raw.retry_after : undefined,
      request_id: response.headers.get("x-request-id") ?? undefined,
      detail: typeof raw.detail === "string" ? raw.detail.slice(0, 500) : undefined,
      reasons: stringList(raw.reasons),
      fit_reasons: stringList(raw.fit_reasons),
    },
  };
}
