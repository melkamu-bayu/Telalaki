import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { SESSION_COOKIE } from "@/lib/server/session";
import { handleTransferFile } from "@/lib/server/transfer-file";

const ORIGIN = "http://localhost:3000";
const B = "5a6b7c8d-9e0f-4a1b-8c2d-3e4f5a6b7c8d";
let urls: string[];

function backend(status: number, body: string) {
  urls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string) => {
      urls.push(url);
      return new Response(body, { status });
    }),
  );
}

function request(headers: Record<string, string> = {}, session = true) {
  return new NextRequest(`${ORIGIN}/bff/finance/transfer-file/${B}`, {
    method: "POST",
    headers: { origin: ORIGIN, "x-telalaki-csrf": "1", ...(session ? { cookie: `${SESSION_COOKIE}=s` } : {}), ...headers },
  });
}

beforeEach(() => {
  vi.stubEnv("ADMIN_API_URL", "http://api.test");
  vi.stubEnv("ADMIN_WEB_ORIGIN", ORIGIN);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("payout transfer file", () => {
  it("streams the CSV as an uncached attachment", async () => {
    backend(200, "name,account,amount\r\n");
    const res = await handleTransferFile(request(), B);
    expect(res.status).toBe(200);
    expect(urls[0]).toBe(`http://api.test/v1/admin/finance/payout-batches/${B}/transfer-file`);
    expect(res.headers.get("content-disposition")).toContain("attachment");
    expect(res.headers.get("cache-control")).toBe("no-store");
    expect(await res.text()).toBe("name,account,amount\r\n");
  });

  it("needs the CSRF header, a session and a UUID", async () => {
    backend(200, "x");
    expect((await handleTransferFile(request({ "x-telalaki-csrf": "" }), B)).status).toBe(403);
    expect((await handleTransferFile(request({}, false), B)).status).toBe(401);
    expect((await handleTransferFile(request(), "../ledger")).status).toBe(404);
    expect(urls).toHaveLength(0);
  });

  it("returns REAUTH_REQUIRED as a problem", async () => {
    backend(403, JSON.stringify({ status: 403, code: "REAUTH_REQUIRED" }));
    const res = await handleTransferFile(request(), B);
    expect(res.status).toBe(403);
    expect((await res.json()).code).toBe("REAUTH_REQUIRED");
  });
});
