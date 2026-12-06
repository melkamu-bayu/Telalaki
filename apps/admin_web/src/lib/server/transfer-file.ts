import "server-only";

import { NextResponse, type NextRequest } from "next/server";

import type { Problem } from "@/lib/shared/problem";

import { readConfig } from "./config";
import { clientIp, csrfProblem } from "./csrf";
import { SESSION_COOKIE, clearCookie } from "./session";

const UUID = /^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$/i;
const MAX_FILE = 5_000_000;

function problem(p: Problem): NextResponse {
  return NextResponse.json(p, { status: p.status, headers: { "Cache-Control": "no-store" } });
}

/**
 * API-283 transfer file: a CSV with full bank account numbers. POST (with the CSRF header)
 * rather than a link, so another site cannot trigger the audited download; never cached.
 */
export async function handleTransferFile(request: NextRequest, batchId: string): Promise<NextResponse> {
  const { origin, apiUrl } = readConfig();
  const rejected = csrfProblem(request, origin);
  if (rejected) return problem(rejected);
  if (!UUID.test(batchId)) return problem({ status: 404, code: "NOT_FOUND" });
  const session = request.cookies.get(SESSION_COOKIE)?.value;
  if (!session) return problem({ status: 401, code: "UNAUTHENTICATED", title: "Sign in again" });

  const headers: Record<string, string> = {
    Accept: "text/csv, application/json",
    Authorization: `Bearer ${session}`,
    "X-Request-Id": crypto.randomUUID(),
  };
  const ip = clientIp(request);
  if (ip) headers["X-Forwarded-For"] = ip;
  let response: Response;
  try {
    response = await fetch(`${apiUrl}/v1/admin/finance/payout-batches/${batchId.toLowerCase()}/transfer-file`, {
      headers,
      cache: "no-store",
      signal: AbortSignal.timeout(30_000),
    });
  } catch {
    return problem({ status: 503, code: "SERVICE_UNAVAILABLE", title: "Service unavailable" });
  }
  const text = await response.text();
  if (!response.ok) {
    let raw: Record<string, unknown> = {};
    try {
      raw = JSON.parse(text) as Record<string, unknown>;
    } catch {
      raw = {};
    }
    const res = problem({
      status: response.status,
      code: typeof raw.code === "string" ? raw.code : "UNEXPECTED_RESPONSE",
      title: typeof raw.title === "string" ? raw.title : undefined,
      request_id: response.headers.get("x-request-id") ?? undefined,
    });
    if (response.status === 401) clearCookie(res, SESSION_COOKIE);
    return res;
  }
  if (text.length > MAX_FILE) return problem({ status: 502, code: "UNEXPECTED_RESPONSE" });
  return new NextResponse(text, {
    status: 200,
    headers: {
      "Content-Type": "text/csv; charset=utf-8",
      "Content-Disposition": `attachment; filename="payouts-${batchId.toLowerCase()}.csv"`,
      "Cache-Control": "no-store",
    },
  });
}
