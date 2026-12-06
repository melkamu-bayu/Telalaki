import { TOKEN, apiUrl } from "./track";

/**
 * The tracking token in what a receiver pastes: the SMS link (https://…/t/TOKEN, with or
 * without a query or trailing slash) or the bare token. Null when it is neither.
 */
export function trackToken(input: string | null | undefined): string | null {
  const text = (input ?? "").trim();
  if (!text || text.length > 500) return null;
  const fromLink = /\/t\/([^/?#\s]+)/.exec(text)?.[1];
  const token = fromLink ?? text;
  return TOKEN.test(token) ? token : null;
}

export type SiteConfig = {
  supportPhone: string | null;
  cities: { en: string; am: string }[];
};

/** Public, non-personal app configuration (API-014); null when the API is unreachable. */
export async function fetchSiteConfig(
  fetcher: typeof fetch = fetch,
  base: string = apiUrl(),
): Promise<SiteConfig | null> {
  try {
    const res = await fetcher(`${base}/v1/catalog/app-config`, {
      next: { revalidate: 300 },
      signal: AbortSignal.timeout(3000),
    });
    if (!res.ok) return null;
    const body = (await res.json()) as {
      support_phone: string | null;
      cities: { name_en: string; name_am: string }[];
    };
    return {
      supportPhone: body.support_phone,
      cities: body.cities.map((c) => ({ en: c.name_en, am: c.name_am })),
    };
  } catch {
    return null;
  }
}
