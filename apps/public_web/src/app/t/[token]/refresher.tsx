"use client";

import { useRouter } from "next/navigation";
import { useEffect } from "react";

/** How often the page reloads the trip (the backend's live position is kept for this long). */
export const REFRESH_MS = 15_000;

/** Re-renders the server page periodically while the delivery is in progress. */
export function Refresher() {
  const router = useRouter();
  useEffect(() => {
    const id = setInterval(() => router.refresh(), REFRESH_MS);
    return () => clearInterval(id);
  }, [router]);
  return null;
}
