import { redirect } from "next/navigation";

import { Shell } from "@/components/portal/shell";
import { getAdmin } from "@/lib/server/session";

/** Every portal page checks the session with the backend (revocation and idle timeout apply at once). */
export default async function PortalLayout({ children }: LayoutProps<"/">) {
  const admin = await getAdmin();
  if (!admin) redirect("/login?reason=expired");
  return <Shell admin={admin}>{children}</Shell>;
}
