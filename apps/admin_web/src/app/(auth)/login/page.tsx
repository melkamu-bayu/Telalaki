import { redirect } from "next/navigation";

import { LoginForm } from "@/components/auth/login-form";
import { getAdmin } from "@/lib/server/session";

const NOTICES = ["idle", "expired", "reset"] as const;

export default async function LoginPage({ searchParams }: PageProps<"/login">) {
  if (await getAdmin()) redirect("/");
  const reason = (await searchParams).reason;
  const notice = NOTICES.find((n) => n === reason);
  return <LoginForm notice={notice} />;
}
