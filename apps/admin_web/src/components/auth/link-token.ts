"use client";

import { useSyncExternalStore } from "react";

/**
 * Reads `#token=…` from the URL fragment. Invite and reset links carry the token in the
 * fragment, which browsers never send to servers or write to access logs. The fragment is
 * removed from the address bar once read.
 */
let cached: string | null | undefined;

function read(): string | null {
  if (cached !== undefined) return cached;
  const match = /(?:^|[#&])token=([A-Za-z0-9_-]{20,200})/.exec(window.location.hash);
  cached = match ? match[1] : null;
  if (window.location.hash) {
    window.history.replaceState(null, "", window.location.pathname + window.location.search);
  }
  return cached;
}

export function useLinkToken(): string | null | undefined {
  return useSyncExternalStore(
    () => () => {},
    read,
    () => undefined, // server render: unknown until the browser reads the fragment
  );
}
