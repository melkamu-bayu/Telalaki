import "server-only";

import { NextResponse, type NextRequest } from "next/server";
import QRCode from "qrcode";
import { z } from "zod";

import type { Problem } from "@/lib/shared/problem";

import { callBackend } from "./backend";
import { readConfig } from "./config";
import { clientIp, csrfProblem } from "./csrf";
import { MFA_COOKIE, SESSION_COOKIE, clearCookie, setMfaCookie, setSessionCookie } from "./session";

const email = z.string().trim().toLowerCase().max(254).email();
const password = z.string().min(1).max(1024);
const linkToken = z.string().min(20).max(200).regex(/^[A-Za-z0-9_-]+$/);
const totp = z.string().regex(/^\d{6}$/);

const schemas = {
  login: z.object({ email, password }).strict(),
  mfa: z
    .object({ code: totp.optional(), recovery_code: z.string().trim().min(1).max(20).optional() })
    .strict()
    .refine((v) => (v.code === undefined) !== (v.recovery_code === undefined)),
  "setup-start": z.object({ invite_token: linkToken, password }).strict(),
  setup: z.object({ invite_token: linkToken, code: totp }).strict(),
  forgot: z.object({ email }).strict(),
  reset: z.object({ token: linkToken, password }).strict(),
  logout: z.object({}).strict(),
  keepalive: z.object({}).strict(),
  "step-up": z.object({ code: totp }).strict(),
};

export type AuthAction = keyof typeof schemas;

export function isAuthAction(value: string): value is AuthAction {
  return Object.hasOwn(schemas, value);
}

function json(body: unknown, status = 200): NextResponse {
  return NextResponse.json(body, { status, headers: { "Cache-Control": "no-store" } });
}

function problem(p: Problem): NextResponse {
  const res = json(p, p.status);
  if (p.retry_after) res.headers.set("Retry-After", String(p.retry_after));
  return res;
}

/** One BFF auth action: validates, calls the Admin API and manages the cookies. */
export async function handleAuthAction(action: AuthAction, request: NextRequest): Promise<NextResponse> {
  const { origin } = readConfig();
  const rejected = csrfProblem(request, origin);
  if (rejected) return problem(rejected);

  let raw: unknown = {};
  const text = await request.text();
  if (text.length > 10_000) return problem({ status: 413, code: "PAYLOAD_TOO_LARGE" });
  try {
    raw = text ? JSON.parse(text) : {};
  } catch {
    raw = null;
  }
  const parsed = schemas[action].safeParse(raw);
  if (!parsed.success) {
    return problem({
      status: 422,
      code: "VALIDATION_ERROR",
      title: "Validation error",
      errors: parsed.error.issues.map((i) => ({ field: i.path.join(".") || "body", code: i.code })),
    });
  }
  const body = parsed.data;
  const meta = { clientIp: clientIp(request), userAgent: request.headers.get("user-agent") };
  const session = request.cookies.get(SESSION_COOKIE)?.value;

  switch (action) {
    case "login": {
      const r = await callBackend<{ mfa_token: string; expires_in: number }>("/auth/login", {
        method: "POST",
        body,
        ...meta,
      });
      if (!r.ok) return problem(r.problem);
      const res = json({ next: "mfa" });
      setMfaCookie(res, r.data.mfa_token, r.data.expires_in);
      return res;
    }
    case "mfa": {
      const mfa = request.cookies.get(MFA_COOKIE)?.value;
      if (!mfa) return problem({ status: 401, code: "UNAUTHENTICATED", title: "Sign in again" });
      const r = await callBackend<{ session_token: string; expires_at: string }>("/auth/mfa/verify", {
        method: "POST",
        body,
        token: mfa,
        ...meta,
      });
      if (!r.ok) {
        const res = problem(r.problem);
        if (r.problem.code === "UNAUTHENTICATED") clearCookie(res, MFA_COOKIE);
        return res;
      }
      const res = json({ next: "home" });
      clearCookie(res, MFA_COOKIE);
      setSessionCookie(res, r.data.session_token, r.data.expires_at);
      return res;
    }
    case "setup-start": {
      const r = await callBackend<{ otpauth_uri: string; secret: string }>("/auth/mfa/setup/start", {
        method: "POST",
        body,
        ...meta,
      });
      if (!r.ok) return problem(r.problem);
      const qr = await QRCode.toDataURL(r.data.otpauth_uri, { errorCorrectionLevel: "M", margin: 1, width: 220 });
      return json({ secret: r.data.secret, qr });
    }
    case "setup": {
      const r = await callBackend<{ recovery_codes: string[] }>("/auth/mfa/setup", { method: "POST", body, ...meta });
      return r.ok ? json(r.data) : problem(r.problem);
    }
    case "forgot": {
      const r = await callBackend("/auth/password/forgot", { method: "POST", body, ...meta });
      return r.ok ? json({ status: "sent" }, 202) : problem(r.problem);
    }
    case "reset": {
      const r = await callBackend("/auth/password/reset", { method: "POST", body, ...meta });
      return r.ok ? json({ status: "reset" }) : problem(r.problem);
    }
    case "logout": {
      if (session) await callBackend("/auth/logout", { method: "POST", token: session, ...meta });
      const res = json({ status: "signed_out" });
      clearCookie(res, SESSION_COOKIE);
      return res;
    }
    case "step-up": {
      // Sensitive finance actions need a fresh TOTP code (DOC-10 §2, REAUTH_REQUIRED).
      if (!session) return problem({ status: 401, code: "UNAUTHENTICATED" });
      const r = await callBackend("/auth/mfa/step-up", { method: "POST", body, token: session, ...meta });
      if (!r.ok) {
        const res = problem(r.problem);
        if (r.problem.status === 401) clearCookie(res, SESSION_COOKIE);
        return res;
      }
      return json({ status: "confirmed" });
    }
    case "keepalive": {
      if (!session) return problem({ status: 401, code: "UNAUTHENTICATED" });
      const r = await callBackend<{ session_expires_at: string }>("/me", { token: session, ...meta });
      if (!r.ok) {
        const res = problem(r.problem);
        if (r.problem.status === 401) clearCookie(res, SESSION_COOKIE);
        return res;
      }
      return json({ session_expires_at: r.data.session_expires_at });
    }
  }
}
