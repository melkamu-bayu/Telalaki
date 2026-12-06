import { redirect } from "next/navigation";

import { MfaForm } from "@/components/auth/mfa-form";
import { hasMfaCookie } from "@/lib/server/session";

export default async function MfaPage() {
  if (!(await hasMfaCookie())) redirect("/login");
  return <MfaForm />;
}
