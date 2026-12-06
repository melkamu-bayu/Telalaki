import "server-only";

import { cookies } from "next/headers";
import { cache } from "react";
import type { NextResponse } from "next/server";

import { callBackend } from "./backend";

/**
 * Admin session cookies (DOC-07 §5.3, DOC-18 §5): HttpOnly, Secure, SameSite=Strict, `__Host-`
 * prefix (host-only, path /). The browser never sees the tokens in JavaScript.
 */
export const SESSION_COOKIE = "__Host-tl_admin";
export const MFA_COOKIE = "__Host-tl_admin_mfa";

const base = { httpOnly: true, secure: true, sameSite: "strict", path: "/" } as const;

export function setSessionCookie(res: NextResponse, token: string, expiresAt: string): void {
  res.cookies.set(SESSION_COOKIE, token, { ...base, expires: new Date(expiresAt) });
}

export function setMfaCookie(res: NextResponse, token: string, maxAgeSeconds: number): void {
  res.cookies.set(MFA_COOKIE, token, { ...base, maxAge: maxAgeSeconds });
}

export function clearCookie(res: NextResponse, name: string): void {
  res.cookies.set(name, "", { ...base, maxAge: 0 });
}

export type RoleGrant = { role: string; name: string; city_id: string | null };

export type AdminMe = {
  id: string;
  email: string;
  full_name: string;
  roles: RoleGrant[];
  permissions: string[];
  session_expires_at: string;
  idle_timeout_s: number;
};

/**
 * The signed-in admin for Server Components, checked with the backend on every request so
 * that revocation, deactivation and the idle timeout apply at once. Null when signed out.
 */
export const getAdmin = cache(async (): Promise<AdminMe | null> => {
  const token = (await cookies()).get(SESSION_COOKIE)?.value;
  if (!token) return null;
  const result = await callBackend<AdminMe>("/me", { token });
  if (result.ok) return result.data;
  if (result.problem.status === 401) return null;
  throw new Error(`Admin API unavailable (${result.problem.code})`);
});

export async function hasMfaCookie(): Promise<boolean> {
  return Boolean((await cookies()).get(MFA_COOKIE)?.value);
}
