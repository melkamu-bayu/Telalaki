/**
 * Receiver tracking (API-055, FR-CUS-29/30), fetched by this server only.
 * - PUBLIC_API_URL: backend base URL as seen from this server (never sent to browsers).
 * Production refuses to run without it. The backend limits requests per client IP, so the
 * receiver's address is forwarded and this server must be one of the backend's trusted
 * forwarders (uvicorn --forwarded-allow-ips, DOC-20).
 */
export type PublicTrack = {
  reference: string;
  status: string;
  vehicle: { category: string; plate: string } | null;
  location: { lat: number; lng: number; heading_deg: number | null; recorded_at: string } | null;
  eta_s: number | null;
};

export type TrackResult =
  | { kind: "ok"; data: PublicTrack }
  | { kind: "gone" } // unknown, malformed or expired link: the backend does not tell them apart
  | { kind: "busy" } // rate limited
  | { kind: "error" };

/** The token alphabet and length the backend accepts (20-100 URL-safe characters). */
export const TOKEN = /^[A-Za-z0-9_-]{20,100}$/;

/** Statuses after which the page stops refreshing (the link expires 1 h later). */
export const FINAL = new Set(["DELIVERED", "COMPLETED", "CANCELLED", "DELIVERY_FAILED", "RETURNED"]);

export function apiUrl(env: NodeJS.ProcessEnv = process.env): string {
  const production = env.NODE_ENV === "production" && env.TELALAKI_ENV !== "local";
  const url = env.PUBLIC_API_URL ?? (production ? "" : "http://localhost:8000");
  if (!url) throw new Error("PUBLIC_API_URL is required in production");
  return url.replace(/\/$/, "");
}

export async function fetchTrack(
  token: string,
  forwardedFor: string | null,
  fetcher: typeof fetch = fetch,
  base: string = apiUrl(),
): Promise<TrackResult> {
  if (!TOKEN.test(token)) return { kind: "gone" };
  let res: Response;
  try {
    res = await fetcher(`${base}/v1/public/track/${encodeURIComponent(token)}`, {
      cache: "no-store",
      headers: {
        accept: "application/json",
        ...(forwardedFor ? { "x-forwarded-for": forwardedFor } : {}),
      },
      signal: AbortSignal.timeout(8000),
    });
  } catch {
    return { kind: "error" };
  }
  if (res.status === 404) return { kind: "gone" };
  if (res.status === 429) return { kind: "busy" };
  if (!res.ok) return { kind: "error" };
  return { kind: "ok", data: (await res.json()) as PublicTrack };
}

/** Receiver-facing status, in English and Amharic (the receiver's language is unknown). */
export const STATUS: Record<string, [string, string]> = {
  SEARCHING: ["Finding a driver", "ሾፌር በመፈለግ ላይ"],
  DRIVER_ASSIGNED: ["Driver on the way to pickup", "ሾፌሩ ወደ መጫኛ በመሄድ ላይ"],
  ARRIVED_AT_PICKUP: ["Driver at pickup", "ሾፌሩ መጫኛ ደርሷል"],
  LOADING: ["Loading the goods", "እቃው በመጫን ላይ"],
  IN_TRANSIT: ["On the way to you", "ወደ እርስዎ በመምጣት ላይ"],
  ARRIVED_AT_DROPOFF: ["The driver has arrived", "ሾፌሩ ደርሷል"],
  DELIVERED: ["Delivered", "ደርሷል"],
  COMPLETED: ["Delivered", "ደርሷል"],
  CANCELLED: ["Cancelled", "ተሰርዟል"],
  DELIVERY_FAILED: ["Delivery not completed", "ማድረስ አልተጠናቀቀም"],
  RETURNING: ["Goods returning to the sender", "እቃው ወደ ላኪው በመመለስ ላይ"],
  RETURNED: ["Goods returned to the sender", "እቃው ወደ ላኪው ተመልሷል"],
};

export function statusText(status: string): [string, string] {
  return STATUS[status] ?? [status, status];
}

/** Rounded minutes, at least 1. */
export function etaMinutes(seconds: number | null): number | null {
  return seconds == null ? null : Math.max(1, Math.round(seconds / 60));
}
