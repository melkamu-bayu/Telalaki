"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { bff } from "@/lib/client/bff";

import { Alert, Card, Field, SubmitButton, useProblemText } from "./form";

/** AS-01: email and password, then the MFA step (FR-AUTH-06). */
export function LoginForm({ notice }: { notice?: "idle" | "expired" | "reset" }) {
  const t = useTranslations("login");
  const problemText = useProblemText();
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError(null);
    const result = await bff("login", { email: form.get("email"), password: form.get("password") });
    if (result.ok) {
      router.push("/login/mfa");
      return;
    }
    setBusy(false);
    setError(
      result.problem.code === "INVALID_CREDENTIALS" || result.problem.code === "VALIDATION_ERROR"
        ? t("invalid")
        : problemText(result.problem),
    );
  }

  return (
    <Card title={t("title")}>
      {notice && <Alert tone="info">{t(notice)}</Alert>}
      <Alert>{error}</Alert>
      <form onSubmit={submit} noValidate>
        <Field id="email" name="email" type="email" label={t("email")} autoComplete="username" required autoFocus />
        <Field id="password" name="password" type="password" label={t("password")} autoComplete="current-password" required />
        <SubmitButton busy={busy}>{t("submit")}</SubmitButton>
      </form>
      <p className="mt-4 text-center text-sm">
        <Link href="/forgot-password" className="text-primary underline">
          {t("forgot")}
        </Link>
      </p>
    </Card>
  );
}
