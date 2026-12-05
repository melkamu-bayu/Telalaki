"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState, type FormEvent } from "react";

import { bff } from "@/lib/client/bff";

import { Alert, Card, Field, SubmitButton, useProblemText } from "./form";
import { useLinkToken } from "./link-token";

/** AS-03: request a reset link. Same answer whether or not the account exists. */
export function ForgotForm() {
  const t = useTranslations("forgot");
  const tl = useTranslations("login");
  const tc = useTranslations("common");
  const problemText = useProblemText();
  const [busy, setBusy] = useState(false);
  const [sent, setSent] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    const result = await bff("forgot", { email: new FormData(event.currentTarget).get("email") });
    setBusy(false);
    if (result.ok || result.problem.code === "VALIDATION_ERROR") setSent(true);
    else setError(problemText(result.problem));
  }

  return (
    <Card title={t("title")}>
      {sent ? (
        <Alert tone="info">{t("sent")}</Alert>
      ) : (
        <>
          <p className="mb-4 text-text-secondary">{t("intro")}</p>
          <Alert>{error}</Alert>
          <form onSubmit={submit} noValidate>
            <Field id="email" name="email" type="email" label={tl("email")} autoComplete="username" required autoFocus />
            <SubmitButton busy={busy}>{t("submit")}</SubmitButton>
          </form>
        </>
      )}
      <Link href="/login" className="mt-4 block text-center text-sm text-primary underline">
        {tc("back")}
      </Link>
    </Card>
  );
}

/** AS-03: set a new password from the emailed link (TC-ADM-041). */
export function ResetForm() {
  const t = useTranslations("reset");
  const tf = useTranslations("forgot");
  const ti = useTranslations("invite");
  const tc = useTranslations("common");
  const problemText = useProblemText();
  const router = useRouter();
  const token = useLinkToken();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [linkInvalid, setLinkInvalid] = useState(false);

  if (token === undefined) return <Card title={t("title")}>{null}</Card>;
  if (token === null || linkInvalid) {
    return (
      <Card title={t("title")}>
        <Alert>{t("linkInvalid")}</Alert>
        <Link href="/forgot-password" className="text-primary underline">
          {tf("submit")}
        </Link>
      </Card>
    );
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const password = String(form.get("password") ?? "");
    if (password !== form.get("confirm")) {
      setError(ti("mismatch"));
      return;
    }
    setBusy(true);
    setError(null);
    const result = await bff("reset", { token, password });
    if (result.ok) {
      router.replace("/login?reason=reset");
      return;
    }
    setBusy(false);
    if (result.problem.code === "LINK_INVALID") setLinkInvalid(true);
    else setError(problemText(result.problem));
  }

  return (
    <Card title={t("title")}>
      <Alert>{error}</Alert>
      <form onSubmit={submit} noValidate>
        <Field id="password" name="password" type="password" label={ti("password")} autoComplete="new-password" minLength={12} hint={ti("policy")} required autoFocus />
        <Field id="confirm" name="confirm" type="password" label={ti("confirm")} autoComplete="new-password" required />
        <SubmitButton busy={busy}>{t("submit")}</SubmitButton>
      </form>
      <Link href="/login" className="mt-4 block text-center text-sm text-primary underline">
        {tc("back")}
      </Link>
    </Card>
  );
}
