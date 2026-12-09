import "server-only";

import { NextResponse, type NextRequest } from "next/server";

import type { Problem } from "@/lib/shared/problem";

import { callBackend } from "./backend";
import { readConfig } from "./config";
import { clientIp, csrfProblem } from "./csrf";
import { SESSION_COOKIE, clearCookie } from "./session";

export type WriteMethod = "POST" | "PATCH" | "PUT";

const UUID = "[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}";

/**
 * The Admin API writes the portal may forward (DOC-10 §3). Anything else is refused, so the
 * BFF never becomes a general proxy. Body validation and permission checks stay in the
 * backend, which rejects unknown fields (extra=forbid) and checks the role and city scope.
 */
const ROUTES: ReadonlyArray<readonly [WriteMethod, RegExp, ReadonlyArray<string>?]> = [
  ["POST", new RegExp(`^drivers/${UUID}/documents/${UUID}/review$`)], // API-232
  ["POST", new RegExp(`^drivers/${UUID}/(approve|reject|request-changes|suspend|reactivate|deactivate)$`)], // API-233…238
  ["POST", new RegExp(`^vehicles/${UUID}/review$`)], // API-242
  ["POST", new RegExp(`^vehicles/${UUID}/documents/${UUID}/review$`)], // API-243
  ["POST", new RegExp(`^vehicles/${UUID}/suspend$`)], // API-244
  ["PATCH", new RegExp(`^(vehicle-categories|cargo-categories|service-types)/${UUID}$`)], // API-292/293/298
  ["PUT", /^fit-matrix$/], // API-299
  ["POST", /^pricing\/rule-sets$/], // API-261
  ["PUT", new RegExp(`^pricing/rule-sets/${UUID}(/fee-items)?$`)], // API-262, API-269
  ["POST", new RegExp(`^pricing/rule-sets/${UUID}/publish$`)], // API-263
  ["POST", /^pricing\/simulate$/], // API-264 (reads only)
  ["POST", /^pricing\/commission-rules$/, ["city_id"]], // API-265
  ["POST", new RegExp(`^trips/${UUID}/(cancel|assign|pod-override)$`)], // API-253…255 (I)
  ["POST", new RegExp(`^customers/${UUID}/(suspend|reactivate)$`)], // API-222/223
  ["POST", /^finance\/adjustments$/], // API-278 (maker)
  ["POST", new RegExp(`^finance/adjustments/${UUID}/(approve|reject)$`)], // API-279 (checker)
  ["POST", /^finance\/payout-batches$/], // API-280
  ["POST", new RegExp(`^finance/payout-batches/${UUID}/(approve|cancel|execute)$`)], // API-282/283 (execute: step-up)
  ["POST", new RegExp(`^finance/payouts/${UUID}/result$`)], // API-284
  ["PATCH", new RegExp(`^support/(tickets|incidents)/${UUID}$`)], // API-301/305
  ["POST", new RegExp(`^support/tickets/${UUID}/messages$`)], // API-302
];

/** Writes the API inventory marks (I): they need an Idempotency-Key (DOC-10 §5). */
const IDEMPOTENT: ReadonlyArray<RegExp> = [new RegExp(`^trips/${UUID}/(cancel|assign|pod-override)$`)];

export function needsIdempotencyKey(path: string): boolean {
  return IDEMPOTENT.some((pattern) => pattern.test(path));
}

function route(method: string, path: string) {
  return ROUTES.find(([m, pattern]) => m === method && pattern.test(path));
}

export function isAllowedWrite(method: string, path: string): method is WriteMethod {
  return route(method, path) !== undefined;
}

/**
 * Query parameters a route may carry: only the names it lists, each a UUID. Returns the
 * query string to forward, or null when anything else was sent.
 */
export function allowedQuery(method: string, path: string, params: URLSearchParams): string | null {
  const names = route(method, path)?.[2] ?? [];
  const out = new URLSearchParams();
  for (const [key, value] of params) {
    if (!names.includes(key) || !new RegExp(`^${UUID}$`).test(value) || out.has(key)) return null;
    out.set(key, value);
  }
  return out.size ? `?${out}` : "";
}

/** ETags of admin rule sets look like "rs-<uuid>-<version>" (DOC-10 §7); nothing else is sent on. */
const IF_MATCH = new RegExp(`^"rs-${UUID}-[0-9]{1,9}"$`);

const MAX_BODY = 64_000;

function problem(p: Problem): NextResponse {
  const res = NextResponse.json(p, { status: p.status, headers: { "Cache-Control": "no-store" } });
  if (p.retry_after) res.headers.set("Retry-After", String(p.retry_after));
  return res;
}

/** Forwards one allowed admin write with the session from the HttpOnly cookie. */
export async function handleAdminWrite(request: NextRequest, segments: string[]): Promise<NextResponse> {
  const { origin } = readConfig();
  const rejected = csrfProblem(request, origin);
  if (rejected) return problem(rejected);

  const path = segments.map((s) => s.toLowerCase()).join("/");
  const method = request.method;
  if (!isAllowedWrite(method, path)) return problem({ status: 404, code: "NOT_FOUND" });

  const query = allowedQuery(method, path, request.nextUrl.searchParams);
  if (query === null) return problem({ status: 422, code: "VALIDATION_ERROR", title: "Unexpected query parameters" });
  const ifMatch = request.headers.get("if-match");
  if (ifMatch !== null && !IF_MATCH.test(ifMatch)) {
    return problem({ status: 412, code: "VERSION_CONFLICT", title: "Reload the page and try again" });
  }

  const idempotencyKey = request.headers.get("idempotency-key");
  if (idempotencyKey !== null && !new RegExp(`^${UUID}$`).test(idempotencyKey)) {
    return problem({ status: 400, code: "IDEMPOTENCY_KEY_INVALID", title: "Invalid Idempotency-Key" });
  }
  if (needsIdempotencyKey(path) && idempotencyKey === null) {
    return problem({ status: 400, code: "IDEMPOTENCY_KEY_REQUIRED", title: "Idempotency-Key required" });
  }

  const session = request.cookies.get(SESSION_COOKIE)?.value;
  if (!session) return problem({ status: 401, code: "UNAUTHENTICATED", title: "Sign in again" });

  const text = await request.text();
  if (text.length > MAX_BODY) return problem({ status: 413, code: "PAYLOAD_TOO_LARGE" });
  let body: unknown;
  try {
    body = text ? JSON.parse(text) : {};
  } catch {
    return problem({ status: 422, code: "VALIDATION_ERROR", title: "Invalid JSON" });
  }
  if (typeof body !== "object" || body === null || Array.isArray(body)) {
    return problem({ status: 422, code: "VALIDATION_ERROR", title: "Expected a JSON object" });
  }

  const result = await callBackend<unknown>(`/${path}${query}`, {
    method,
    body,
    ifMatch,
    idempotencyKey: needsIdempotencyKey(path) ? idempotencyKey : null,
    token: session,
    clientIp: clientIp(request),
    userAgent: request.headers.get("user-agent"),
  });
  if (!result.ok) {
    const res = problem(result.problem);
    if (result.problem.status === 401) clearCookie(res, SESSION_COOKIE);
    return res;
  }
  if (result.status === 204) return new NextResponse(null, { status: 204, headers: { "Cache-Control": "no-store" } });
  const headers: Record<string, string> = { "Cache-Control": "no-store" };
  if (result.etag) headers.ETag = result.etag;
  return NextResponse.json(result.data, { status: result.status, headers });
}
