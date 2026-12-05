"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useCallback, useEffect, useRef, useState } from "react";

import { bff } from "@/lib/client/bff";

const WARN_AFTER_MS = 25 * 60_000; // TC-ADM-004: warning at 25 min
const SIGN_OUT_AFTER_MS = 30 * 60_000; // FR-AUTH-06: idle timeout 30 min
const KEEPALIVE_EVERY_MS = 2 * 60_000;

/**
 * Idle handling (DOC-13 §3). The backend ends a session after 30 minutes without API calls;
 * while the admin works, activity is reported at most every 2 minutes so server and browser
 * agree. Also signs out at the session's absolute expiry (12 h).
 */
export function IdleWatcher({ sessionExpiresAt }: { sessionExpiresAt: string }) {
  const t = useTranslations("portal");
  const router = useRouter();
  const lastActivity = useRef(0);
  const lastPing = useRef(0);
  const [warnSeconds, setWarnSeconds] = useState<number | null>(null);
  const signingOut = useRef(false);

  const signOut = useCallback(
    async (reason: "idle" | "expired") => {
      if (signingOut.current) return;
      signingOut.current = true;
      await bff("logout");
      router.replace(`/login?reason=${reason}`);
      router.refresh();
    },
    [router],
  );

  const ping = useCallback(async () => {
    lastPing.current = Date.now();
    const result = await bff("keepalive");
    if (!result.ok && result.problem.status === 401) await signOut("expired");
  }, [signOut]);

  useEffect(() => {
    const now = Date.now();
    lastActivity.current = now;
    lastPing.current = now;
    const onActivity = () => {
      lastActivity.current = Date.now();
      if (Date.now() - lastPing.current > KEEPALIVE_EVERY_MS) void ping();
    };
    const events = ["pointerdown", "keydown", "wheel", "touchstart"] as const;
    events.forEach((e) => window.addEventListener(e, onActivity, { passive: true }));
    const expiresAt = new Date(sessionExpiresAt).getTime();
    const timer = window.setInterval(() => {
      const current = Date.now();
      const idle = current - lastActivity.current;
      if (idle >= SIGN_OUT_AFTER_MS || current >= expiresAt) {
        void signOut(current >= expiresAt ? "expired" : "idle");
      } else if (idle >= WARN_AFTER_MS) {
        setWarnSeconds(Math.ceil((SIGN_OUT_AFTER_MS - idle) / 1000));
      } else {
        setWarnSeconds(null);
      }
    }, 1000);
    return () => {
      events.forEach((e) => window.removeEventListener(e, onActivity));
      window.clearInterval(timer);
    };
  }, [ping, sessionExpiresAt, signOut]);

  if (warnSeconds === null) return null;
  return (
    <div role="alertdialog" aria-modal="true" aria-labelledby="idle-title" aria-describedby="idle-body" className="fixed inset-0 z-50 flex items-center justify-center bg-black/40">
      <div className="w-full max-w-sm rounded-xl bg-white p-6 shadow-lg">
        <h2 id="idle-title" className="mb-2 text-lg font-semibold">
          {t("idleTitle")}
        </h2>
        <p id="idle-body" className="mb-4">
          {t("idleBody", { seconds: warnSeconds })}
        </p>
        <button
          type="button"
          autoFocus
          className="w-full rounded-md bg-primary px-4 py-2 font-medium text-white"
          onClick={() => {
            lastActivity.current = Date.now();
            setWarnSeconds(null);
            void ping();
          }}
        >
          {t("stay")}
        </button>
      </div>
    </div>
  );
}
