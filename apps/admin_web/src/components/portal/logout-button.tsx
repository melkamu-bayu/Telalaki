"use client";

import { useRouter } from "next/navigation";
import { useTranslations } from "next-intl";
import { useState } from "react";

import { bff } from "@/lib/client/bff";

export function LogoutButton() {
  const t = useTranslations("portal");
  const router = useRouter();
  const [busy, setBusy] = useState(false);
  return (
    <button
      type="button"
      disabled={busy}
      className="rounded-md border border-border px-3 py-1.5 text-sm hover:bg-primary-container"
      onClick={async () => {
        setBusy(true);
        await bff("logout");
        router.replace("/login");
        router.refresh();
      }}
    >
      {t("logout")}
    </button>
  );
}
