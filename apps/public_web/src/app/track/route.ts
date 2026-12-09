import type { NextRequest } from "next/server";

import { trackToken } from "@/lib/site";

/**
 * The landing page's "track a delivery" form (works without JavaScript).
 *
 * Answered with a page that moves on by a relative meta refresh, not an HTTP redirect:
 * Next.js turns every redirect into an absolute URL built from the server's own host
 * name (e.g. 0.0.0.0 in the container), ignoring the proxy's Host header. The browser
 * resolves a relative refresh against the address the visitor actually used.
 */
export function GET(request: NextRequest): Response {
  const token = trackToken(request.nextUrl.searchParams.get("link"));
  // The token alphabet is [A-Za-z0-9_-]: nothing here needs escaping.
  const target = token ? `/t/${token}` : "/?track=invalid#track";
  const html = `<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="refresh" content="0;url=${target}">
<meta name="referrer" content="no-referrer"><meta name="robots" content="noindex">
<title>Telalaki</title></head>
<body><p><a href="${target}">Continue / ይቀጥሉ</a></p></body></html>`;
  return new Response(html, {
    status: 200,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Cache-Control": "no-store",
      "Referrer-Policy": "no-referrer",
      "X-Robots-Tag": "noindex",
    },
  });
}
