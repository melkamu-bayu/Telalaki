import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { allowedQuery, handleAdminWrite, isAllowedWrite } from "@/lib/server/admin-write";
import { SESSION_COOKIE } from "@/lib/server/session";

const ORIGIN = "http://localhost:3000";
const D = "0b8f5c2e-6a51-4c1e-9d0a-3f2b7e4c5a10";
const DOC = "7c1d2e3f-4a5b-4c6d-8e9f-0a1b2c3d4e5f";
type Call = { url: string; init: RequestInit };
let calls: Call[];

function backend(status: number, body?: unknown, headers: Record<string, string> = {}) {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      calls.push({ url, init });
      return new Response(body === undefined ? null : JSON.stringify(body), { status, headers });
    }),
  );
}

function request(method: string, path: string, body: unknown, headers: Record<string, string> = {}, session = true, query = "") {
  return new NextRequest(`${ORIGIN}/bff/admin/${path}${query}`, {
    method,
    body: typeof body === "string" ? body : JSON.stringify(body),
    headers: {
      "content-type": "application/json",
      origin: ORIGIN,
      "x-telalaki-csrf": "1",
      ...(session ? { cookie: `${SESSION_COOKIE}=session-token` } : {}),
      ...headers,
    },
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

describe("admin write allowlist", () => {
  it("allows the review, account and catalog writes", () => {
    expect(isAllowedWrite("POST", `drivers/${D}/approve`)).toBe(true);
    expect(isAllowedWrite("POST", `drivers/${D}/documents/${DOC}/review`)).toBe(true);
    expect(isAllowedWrite("POST", `vehicles/${D}/review`)).toBe(true);
    expect(isAllowedWrite("POST", `vehicles/${D}/suspend`)).toBe(true);
    expect(isAllowedWrite("PATCH", `service-types/${D}`)).toBe(true);
    expect(isAllowedWrite("PUT", "fit-matrix")).toBe(true);
  });

  it("refuses everything else", () => {
    expect(isAllowedWrite("GET", `drivers/${D}`)).toBe(false);
    expect(isAllowedWrite("PATCH", `drivers/${D}/approve`)).toBe(false);
    expect(isAllowedWrite("POST", "drivers/not-a-uuid/approve")).toBe(false);
    expect(isAllowedWrite("POST", `drivers/${D}/approve/../../admins`)).toBe(false);
    expect(isAllowedWrite("POST", "auth/login")).toBe(false);
    expect(isAllowedWrite("POST", "admins")).toBe(false);
    expect(isAllowedWrite("DELETE", "fit-matrix")).toBe(false);
  });
});

describe("handleAdminWrite", () => {
  it("rejects a request without the CSRF header", async () => {
    backend(204);
    const res = await handleAdminWrite(request("POST", `drivers/${D}/approve`, {}, { "x-telalaki-csrf": "" }), ["drivers", D, "approve"]);
    expect(res.status).toBe(403);
    expect(calls).toHaveLength(0);
  });

  it("rejects a cross-site origin", async () => {
    backend(204);
    const res = await handleAdminWrite(request("POST", `drivers/${D}/approve`, {}, { origin: "https://evil.test" }), ["drivers", D, "approve"]);
    expect(res.status).toBe(403);
    expect(calls).toHaveLength(0);
  });

  it("returns 404 for a path outside the allowlist", async () => {
    backend(200);
    const res = await handleAdminWrite(request("POST", "admins", {}), ["admins"]);
    expect(res.status).toBe(404);
    expect(calls).toHaveLength(0);
  });

  it("needs a session", async () => {
    backend(204);
    const res = await handleAdminWrite(request("POST", `drivers/${D}/approve`, {}, {}, false), ["drivers", D, "approve"]);
    expect(res.status).toBe(401);
    expect(calls).toHaveLength(0);
  });

  it("forwards the body with the session as bearer token", async () => {
    backend(200, { id: DOC, status: "APPROVED" });
    const body = { decision: "APPROVE", expires_on: "2028-01-01" };
    const res = await handleAdminWrite(
      request("POST", `drivers/${D}/documents/${DOC}/review`, body, { "x-forwarded-for": "196.188.1.1" }),
      ["drivers", D, "documents", DOC, "review"],
    );
    expect(res.status).toBe(200);
    expect(calls[0].url).toBe(`http://api.test/v1/admin/drivers/${D}/documents/${DOC}/review`);
    const headers = calls[0].init.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer session-token");
    expect(headers["X-Forwarded-For"]).toBe("196.188.1.1");
    expect(JSON.parse(calls[0].init.body as string)).toEqual(body);
  });

  it("passes 204 through", async () => {
    backend(204);
    const res = await handleAdminWrite(request("POST", `drivers/${D}/approve`, {}), ["drivers", D, "approve"]);
    expect(res.status).toBe(204);
  });

  it("forwards problems and clears the cookie on 401", async () => {
    backend(409, { status: 409, code: "APPLICATION_NOT_READY", title: "Approve every mandatory item and the vehicle first" });
    let res = await handleAdminWrite(request("POST", `drivers/${D}/approve`, {}), ["drivers", D, "approve"]);
    expect(res.status).toBe(409);
    expect((await res.json()).code).toBe("APPLICATION_NOT_READY");

    backend(401, { status: 401, code: "UNAUTHENTICATED" });
    res = await handleAdminWrite(request("POST", `drivers/${D}/approve`, {}), ["drivers", D, "approve"]);
    expect(res.status).toBe(401);
    expect(res.headers.getSetCookie().some((c) => c.startsWith(`${SESSION_COOKIE}=;`))).toBe(true);
  });

  it("rejects non-object and oversized bodies", async () => {
    backend(200);
    let res = await handleAdminWrite(request("PUT", "fit-matrix", "[1,2]"), ["fit-matrix"]);
    expect(res.status).toBe(422);
    res = await handleAdminWrite(request("PUT", "fit-matrix", "{not json"), ["fit-matrix"]);
    expect(res.status).toBe(422);
    res = await handleAdminWrite(request("PUT", "fit-matrix", { reason: "x".repeat(70_000) }), ["fit-matrix"]);
    expect(res.status).toBe(413);
    expect(calls).toHaveLength(0);
  });
});

describe("pricing writes", () => {
  const ETAG = `"rs-${D}-3"`;

  it("allows only the pricing routes, with city_id on commission rules", () => {
    expect(isAllowedWrite("POST", "pricing/rule-sets")).toBe(true);
    expect(isAllowedWrite("PUT", `pricing/rule-sets/${D}`)).toBe(true);
    expect(isAllowedWrite("PUT", `pricing/rule-sets/${D}/fee-items`)).toBe(true);
    expect(isAllowedWrite("POST", `pricing/rule-sets/${D}/publish`)).toBe(true);
    expect(isAllowedWrite("POST", "pricing/simulate")).toBe(true);
    expect(isAllowedWrite("POST", "pricing/commission-rules")).toBe(true);
    expect(isAllowedWrite("PATCH", `pricing/rule-sets/${D}`)).toBe(false);
    expect(isAllowedWrite("POST", `pricing/rule-sets/${D}/approve`)).toBe(false);
    expect(allowedQuery("POST", "pricing/commission-rules", new URLSearchParams({ city_id: D }))).toBe(`?city_id=${D}`);
    expect(allowedQuery("POST", "pricing/commission-rules", new URLSearchParams({ city_id: "x" }))).toBeNull();
    expect(allowedQuery("POST", "pricing/commission-rules", new URLSearchParams({ admin: D }))).toBeNull();
    expect(allowedQuery("POST", "pricing/simulate", new URLSearchParams({ city_id: D }))).toBeNull();
    expect(allowedQuery("POST", "pricing/simulate", new URLSearchParams())).toBe("");
  });

  it("forwards If-Match and returns the new ETag", async () => {
    backend(200, { id: D }, { etag: `"rs-${D}-4"` });
    const res = await handleAdminWrite(
      request("PUT", `pricing/rule-sets/${D}`, { rules: [], adjustments: [], reason: "x" }, { "if-match": ETAG }),
      ["pricing", "rule-sets", D],
    );
    expect(res.status).toBe(200);
    expect(res.headers.get("etag")).toBe(`"rs-${D}-4"`);
    expect((calls[0].init.headers as Record<string, string>)["If-Match"]).toBe(ETAG);
  });

  it("refuses a malformed If-Match without calling the backend", async () => {
    backend(200, {});
    const res = await handleAdminWrite(
      request("PUT", `pricing/rule-sets/${D}`, {}, { "if-match": '"anything"' }),
      ["pricing", "rule-sets", D],
    );
    expect(res.status).toBe(412);
    expect(calls).toHaveLength(0);
  });

  it("forwards the commission city and refuses other query parameters", async () => {
    backend(201, { id: D });
    let res = await handleAdminWrite(
      request("POST", "pricing/commission-rules", { commission_bps: 1500, reason: "x" }, {}, true, `?city_id=${D}`),
      ["pricing", "commission-rules"],
    );
    expect(res.status).toBe(201);
    expect(calls[0].url).toBe(`http://api.test/v1/admin/pricing/commission-rules?city_id=${D}`);
    backend(201, { id: D });
    res = await handleAdminWrite(
      request("POST", "pricing/commission-rules", {}, {}, true, `?city_id=${D}&admin=1`),
      ["pricing", "commission-rules"],
    );
    expect(res.status).toBe(422);
    expect(calls).toHaveLength(0);
  });
});

describe("operations writes (M7.1)", () => {
  const T = "5a6b7c8d-9e0f-4a1b-8c2d-3e4f5a6b7c8d";
  const IDEM = "1f2e3d4c-5b6a-4978-8a9b-0c1d2e3f4a5b";

  it("allows the trip and customer actions only", () => {
    for (const a of ["cancel", "assign", "pod-override"]) expect(isAllowedWrite("POST", `trips/${T}/${a}`)).toBe(true);
    for (const a of ["suspend", "reactivate"]) expect(isAllowedWrite("POST", `customers/${T}/${a}`)).toBe(true);
    expect(isAllowedWrite("POST", `trips/${T}/delete`)).toBe(false);
    expect(isAllowedWrite("PUT", `trips/${T}/cancel`)).toBe(false);
    expect(isAllowedWrite("POST", `trips/not-a-uuid/cancel`)).toBe(false);
  });

  it("requires a UUID Idempotency-Key on trip actions and forwards it", async () => {
    backend(200, { ok: true });
    let res = await handleAdminWrite(request("POST", `trips/${T}/assign`, {}), ["trips", T, "assign"]);
    expect((await res.json()).code).toBe("IDEMPOTENCY_KEY_REQUIRED");
    res = await handleAdminWrite(request("POST", `trips/${T}/assign`, {}, { "idempotency-key": "x;y" }), ["trips", T, "assign"]);
    expect((await res.json()).code).toBe("IDEMPOTENCY_KEY_INVALID");
    expect(calls).toHaveLength(0);
    res = await handleAdminWrite(request("POST", `trips/${T}/assign`, {}, { "idempotency-key": IDEM }), ["trips", T, "assign"]);
    expect(res.status).toBe(200);
    expect((calls[0].init.headers as Record<string, string>)["Idempotency-Key"]).toBe(IDEM);
  });

  it("does not need or forward a key for customer actions", async () => {
    backend(200, {});
    const res = await handleAdminWrite(request("POST", `customers/${T}/suspend`, { reason: "Repeated no-shows" }), ["customers", T, "suspend"]);
    expect(res.status).toBe(200);
    expect((calls[0].init.headers as Record<string, string>)["Idempotency-Key"]).toBeUndefined();
  });

  it("passes fit reasons through, dropping non-string members", async () => {
    backend(422, { status: 422, code: "FIT_OVERRIDE_REQUIRED", fit_reasons: ["WEIGHT_EXCEEDED"], reasons: [{ x: 1 }] });
    const res = await handleAdminWrite(request("POST", `trips/${T}/assign`, {}, { "idempotency-key": IDEM }), ["trips", T, "assign"]);
    const body = await res.json();
    expect(body.fit_reasons).toEqual(["WEIGHT_EXCEEDED"]);
    expect(body.reasons).toBeUndefined();
  });
});

describe("finance and support writes (M7.2)", () => {
  const X = "5a6b7c8d-9e0f-4a1b-8c2d-3e4f5a6b7c8d";

  it("allows the finance and support actions only", () => {
    const ok: [string, string][] = [
      ["POST", "finance/adjustments"],
      ["POST", `finance/adjustments/${X}/approve`],
      ["POST", `finance/adjustments/${X}/reject`],
      ["POST", "finance/payout-batches"],
      ["POST", `finance/payout-batches/${X}/approve`],
      ["POST", `finance/payout-batches/${X}/cancel`],
      ["POST", `finance/payout-batches/${X}/execute`],
      ["POST", `finance/payouts/${X}/result`],
      ["PATCH", `support/tickets/${X}`],
      ["PATCH", `support/incidents/${X}`],
      ["POST", `support/tickets/${X}/messages`],
    ];
    for (const [m, p] of ok) expect(isAllowedWrite(m, p), p).toBe(true);
    const refused: [string, string][] = [
      ["POST", `finance/payout-batches/${X}/transfer-file`],
      ["POST", "finance/ledger/accounts"],
      ["PATCH", `finance/adjustments/${X}`],
      ["POST", `support/tickets/${X}`],
      ["POST", `support/ratings/${X}`],
    ];
    for (const [m, p] of refused) expect(isAllowedWrite(m, p), p).toBe(false);
  });

  it("passes REAUTH_REQUIRED through for the step-up prompt", async () => {
    backend(403, { status: 403, code: "REAUTH_REQUIRED", title: "Confirm with your authentication code" });
    const res = await handleAdminWrite(request("POST", `finance/payout-batches/${X}/execute`, {}), ["finance", "payout-batches", X, "execute"]);
    expect(res.status).toBe(403);
    expect((await res.json()).code).toBe("REAUTH_REQUIRED");
  });
});
