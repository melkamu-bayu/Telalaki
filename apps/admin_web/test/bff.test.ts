import { NextRequest } from "next/server";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { handleAuthAction, isAuthAction } from "@/lib/server/bff";
import { readConfig } from "@/lib/server/config";
import { MFA_COOKIE, SESSION_COOKIE } from "@/lib/server/session";
import { visibleSections } from "@/lib/shared/navigation";

const ORIGIN = "http://localhost:3000";
type Call = { url: string; init: RequestInit };
let calls: Call[];

function backend(responses: Record<string, { status: number; body?: unknown }>) {
  calls = [];
  vi.stubGlobal(
    "fetch",
    vi.fn(async (url: string, init: RequestInit) => {
      calls.push({ url, init });
      const path = new URL(url).pathname.replace("/v1/admin", "");
      const r = responses[path];
      if (!r) throw new TypeError("fetch failed");
      return new Response(r.body === undefined ? null : JSON.stringify(r.body), { status: r.status });
    }),
  );
}

function request(action: string, body: unknown, headers: Record<string, string> = {}, cookies = "") {
  return new NextRequest(`${ORIGIN}/bff/auth/${action}`, {
    method: "POST",
    body: JSON.stringify(body),
    headers: {
      "content-type": "application/json",
      origin: ORIGIN,
      "x-telalaki-csrf": "1",
      ...(cookies ? { cookie: cookies } : {}),
      ...headers,
    },
  });
}

function setCookie(res: Response, name: string): string | undefined {
  return res.headers
    .getSetCookie()
    .find((c) => c.startsWith(`${name}=`));
}

beforeEach(() => {
  vi.stubEnv("ADMIN_API_URL", "http://api.test");
  vi.stubEnv("ADMIN_WEB_ORIGIN", ORIGIN);
});
afterEach(() => {
  vi.unstubAllGlobals();
  vi.unstubAllEnvs();
});

describe("CSRF (DOC-18 §5)", () => {
  it("rejects a request without the custom header", async () => {
    backend({});
    const res = await handleAuthAction("login", request("login", {}, { "x-telalaki-csrf": "" }));
    expect(res.status).toBe(403);
    expect(calls).toHaveLength(0);
  });

  it("rejects another origin", async () => {
    backend({});
    const res = await handleAuthAction("logout", request("logout", {}, { origin: "https://evil.example" }));
    expect((await res.json()).code).toBe("CSRF_REJECTED");
  });

  it("accepts same-origin fetch metadata when Origin is absent", async () => {
    backend({});
    const req = new NextRequest(`${ORIGIN}/bff/auth/logout`, {
      method: "POST",
      body: "{}",
      headers: { "x-telalaki-csrf": "1", "sec-fetch-site": "same-origin" },
    });
    expect((await handleAuthAction("logout", req)).status).toBe(200);
  });
});

describe("login and MFA", () => {
  it("keeps the pre-MFA token in an HttpOnly cookie, never in the body", async () => {
    backend({ "/auth/login": { status: 200, body: { mfa_token: "pre-token", expires_in: 300 } } });
    const res = await handleAuthAction("login", request("login", { email: " Ops@Example.ET ", password: "pw" }));
    expect(res.status).toBe(200);
    const text = await res.text();
    expect(text).not.toContain("pre-token");
    const cookie = setCookie(res, MFA_COOKIE)!;
    expect(cookie).toMatch(/HttpOnly/i);
    expect(cookie).toMatch(/Secure/i);
    expect(cookie).toMatch(/SameSite=Strict/i);
    expect(cookie).toMatch(/Max-Age=300/);
    expect(JSON.parse(calls[0].init.body as string).email).toBe("ops@example.et");
    expect(res.headers.get("cache-control")).toBe("no-store");
  });

  it("forwards problems with Retry-After", async () => {
    backend({ "/auth/login": { status: 429, body: { code: "RATE_LIMITED", retry_after: 42 } } });
    const res = await handleAuthAction("login", request("login", { email: "a@b.et", password: "x" }));
    expect(res.status).toBe(429);
    expect(res.headers.get("retry-after")).toBe("42");
    expect((await res.json()).retry_after).toBe(42);
  });

  it("swaps the MFA cookie for a session cookie", async () => {
    backend({
      "/auth/mfa/verify": {
        status: 200,
        body: { session_token: "full-token", expires_at: "2026-12-06T08:00:00Z", idle_timeout_s: 1800 },
      },
    });
    const res = await handleAuthAction("mfa", request("mfa", { code: "123456" }, {}, `${MFA_COOKIE}=pre-token`));
    expect(res.status).toBe(200);
    expect(calls[0].init.headers).toMatchObject({ Authorization: "Bearer pre-token" });
    expect(await res.text()).not.toContain("full-token");
    expect(setCookie(res, SESSION_COOKIE)).toMatch(/full-token.*HttpOnly/i);
    expect(setCookie(res, MFA_COOKIE)).toMatch(/Max-Age=0/);
  });

  it("requires exactly one of code or recovery code", async () => {
    backend({});
    const both = await handleAuthAction("mfa", request("mfa", { code: "123456", recovery_code: "AB" }, {}, `${MFA_COOKIE}=t`));
    expect(both.status).toBe(422);
    const bad = await handleAuthAction("mfa", request("mfa", { code: "12ab56" }, {}, `${MFA_COOKIE}=t`));
    expect(bad.status).toBe(422);
    expect(calls).toHaveLength(0);
  });

  it("without the MFA cookie asks to sign in again", async () => {
    backend({});
    const res = await handleAuthAction("mfa", request("mfa", { code: "123456" }));
    expect((await res.json()).code).toBe("UNAUTHENTICATED");
  });

  it("rejects unknown fields (mass assignment)", async () => {
    backend({});
    const res = await handleAuthAction("login", request("login", { email: "a@b.et", password: "x", admin: true }));
    expect(res.status).toBe(422);
  });
});

describe("session", () => {
  it("logout revokes server side and clears the cookie", async () => {
    backend({ "/auth/logout": { status: 204 } });
    const res = await handleAuthAction("logout", request("logout", {}, {}, `${SESSION_COOKIE}=full-token`));
    expect(calls[0].init.headers).toMatchObject({ Authorization: "Bearer full-token" });
    expect(setCookie(res, SESSION_COOKIE)).toMatch(/Max-Age=0/);
  });

  it("keepalive clears an ended session", async () => {
    backend({ "/me": { status: 401, body: { code: "UNAUTHENTICATED" } } });
    const res = await handleAuthAction("keepalive", request("keepalive", {}, {}, `${SESSION_COOKIE}=old`));
    expect(res.status).toBe(401);
    expect(setCookie(res, SESSION_COOKIE)).toMatch(/Max-Age=0/);
  });

  it("backend down becomes 503 SERVICE_UNAVAILABLE", async () => {
    backend({});
    const res = await handleAuthAction("forgot", request("forgot", { email: "a@b.et" }));
    expect(res.status).toBe(503);
  });
});

describe("invite enrolment", () => {
  it("returns the secret and a QR image, not the otpauth URI", async () => {
    backend({
      "/auth/mfa/setup/start": {
        status: 200,
        body: { otpauth_uri: "otpauth://totp/Telalaki%20Admin:a%40b.et?secret=ABC&issuer=Telalaki%20Admin", secret: "ABC" },
      },
    });
    const res = await handleAuthAction(
      "setup-start",
      request("setup-start", { invite_token: "x".repeat(43), password: "Correct-Horse-9" }),
    );
    const body = await res.json();
    expect(body.secret).toBe("ABC");
    expect(body.qr).toMatch(/^data:image\/png;base64,/);
  });
});

describe("config and navigation", () => {
  it("production requires an https origin", () => {
    expect(() =>
      readConfig({ NODE_ENV: "production", ADMIN_API_URL: "http://api:8000", ADMIN_WEB_ORIGIN: "http://admin" } as NodeJS.ProcessEnv),
    ).toThrow(/https/);
    expect(() => readConfig({ NODE_ENV: "production" } as NodeJS.ProcessEnv)).toThrow(/required/);
  });

  it("shows only permitted sections (TC-ADM-005)", () => {
    const support = ["support.view", "support.manage", "trips.view", "customers.view"];
    const slugs = visibleSections(support).map((s) => s.slug);
    expect(slugs).toEqual(["trips", "customers", "support"]);
    expect(slugs).not.toContain("pricing");
  });

  it("only known actions are routed", () => {
    expect(isAuthAction("login")).toBe(true);
    expect(isAuthAction("toString")).toBe(false);
  });
});

describe("step-up (REAUTH_REQUIRED)", () => {
  it("forwards a six-digit code with the session and needs a session", async () => {
    backend({ "/auth/mfa/step-up": { status: 204 } });
    let res = await handleAuthAction("step-up", request("step-up", { code: "123456" }, {}, `${SESSION_COOKIE}=s`));
    expect(res.status).toBe(200);
    expect((calls[0].init.headers as Record<string, string>).Authorization).toBe("Bearer s");
    expect(JSON.parse(calls[0].init.body as string)).toEqual({ code: "123456" });
    res = await handleAuthAction("step-up", request("step-up", { code: "123456" }));
    expect(res.status).toBe(401);
  });

  it("rejects malformed codes and extra fields without calling the backend", async () => {
    backend({});
    for (const body of [{ code: "12345" }, { code: "abcdef" }, { code: "123456", admin: true }]) {
      const res = await handleAuthAction("step-up", request("step-up", body, {}, `${SESSION_COOKIE}=s`));
      expect(res.status).toBe(422);
    }
    expect(calls).toHaveLength(0);
  });

  it("passes a wrong code through", async () => {
    backend({ "/auth/mfa/step-up": { status: 401, body: { status: 401, code: "MFA_INVALID" } } });
    const res = await handleAuthAction("step-up", request("step-up", { code: "000000" }, {}, `${SESSION_COOKIE}=s`));
    expect(res.status).toBe(401);
  });
});
