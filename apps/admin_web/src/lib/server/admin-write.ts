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
const ROUTES: ReadonlyArray<readonly [WriteMethod, RegExp]> = [
  ["POST", new RegExp(`^drivers/${UUID}/documents/${UUID}/review$`)], // API-232
  ["POST", new RegExp(`^drivers/${UUID}/(approve|reject|request-changes|suspend|reactivate|deactivate)$`)], // API-233…238
  ["POST", new RegExp(`^vehicles/${UUID}/review$`)], // API-242
  ["POST", new RegExp(`^vehicles/${UUID}/documents/${UUID}/review$`)], // API-243
  ["POST", new RegExp(`^vehicles/${UUID}/suspend$`)], // API-244
  ["PATCH", new RegExp(`^(vehicle-categories|cargo-categories|service-types)/${UUID}$`)], // API-292/293/298
  ["PUT", /^fit-matrix$/], // API-299
];

export function isAllowedWrite(method: string, path: string): method is WriteMethod {
  return ROUTES.some(([m, pattern]) => m === method && pattern.test(path));
}

const MAX_BODY = 20_000;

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

  const result = await callBackend<unknown>(`/${path}`, {
    method,
    body,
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
  return NextResponse.json(result.data, { status: result.status, headers: { "Cache-Control": "no-store" } });
}
