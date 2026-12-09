import "server-only";

import type { NextRequest } from "next/server";

import type { Problem } from "@/lib/shared/problem";

/** Header every BFF call from the portal's own scripts carries (DOC-18 §5). */
export const CSRF_HEADER = "x-telalaki-csrf";

/**
 * State-changing BFF routes require the custom header and a same-origin request
 * (Origin header, or Sec-Fetch-Site when a browser omits Origin).
 */
export function csrfProblem(request: NextRequest, origin: string): Problem | null {
  const forbidden: Problem = { status: 403, code: "CSRF_REJECTED", title: "Request rejected" };
  if (request.headers.get(CSRF_HEADER) !== "1") return forbidden;
  const sent = request.headers.get("origin");
  if (sent !== null) return sent === origin ? null : forbidden;
  return request.headers.get("sec-fetch-site") === "same-origin" ? null : forbidden;
}

/** First address of X-Forwarded-For set by the ingress; null when called directly. */
export function clientIp(request: NextRequest): string | null {
  const forwarded = request.headers.get("x-forwarded-for");
  return forwarded ? forwarded.split(",")[0].trim() || null : null;
}
