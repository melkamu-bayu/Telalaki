"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { bff } from "@/lib/client/bff";

import { Alert, Card, Field, SubmitButton, useProblemText } from "./form";

/** AS-02 verify: TOTP code, or a single-use recovery code. */
export function MfaForm() {
  const t = useTranslations("mfa");
  const tc = useTranslations("common");
  const problemText = useProblemText();
  const router = useRouter();
  const [recovery, setRecovery] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [restart, setRestart] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const value = String(new FormData(event.currentTarget).get("code") ?? "").trim();
    setBusy(true);
    setError(null);
    const result = await bff("mfa", recovery ? { recovery_code: value } : { code: value });
    if (result.ok) {
      router.replace("/");
      router.refresh();
      return;
    }
    setBusy(false);
    if (result.problem.code === "UNAUTHENTICATED") {
      setRestart(true);
    } else if (result.problem.code === "MFA_INVALID" || result.problem.code === "VALIDATION_ERROR") {
      setError(t("invalid"));
    } else {
      setError(problemText(result.problem));
    }
  }

  if (restart) {
    return (
      <Card title={t("title")}>
        <Alert>{t("restart")}</Alert>
        <Link href="/login" className="text-primary underline">
          {tc("back")}
        </Link>
      </Card>
    );
  }

  return (
    <Card title={t("title")}>
      <p className="mb-4 text-text-secondary">{recovery ? t("recoveryHint") : t("intro")}</p>
      <Alert>{error}</Alert>
      <form onSubmit={submit} noValidate key={recovery ? "recovery" : "code"}>
        {recovery ? (
          <Field id="code" name="code" label={t("recovery")} autoComplete="off" spellCheck={false} maxLength={20} required autoFocus />
        ) : (
          <Field
            id="code"
            name="code"
            label={t("code")}
            inputMode="numeric"
            autoComplete="one-time-code"
            pattern="\d{6}"
            maxLength={6}
            required
            autoFocus
          />
        )}
        <SubmitButton busy={busy}>{t("submit")}</SubmitButton>
      </form>
      <button type="button" className="mt-4 text-sm text-primary underline" onClick={() => setRecovery(!recovery)}>
        {recovery ? t("useCode") : t("useRecovery")}
      </button>
    </Card>
  );
}
