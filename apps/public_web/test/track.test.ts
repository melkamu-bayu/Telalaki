import { describe, expect, it } from "vitest";

import { apiUrl, etaMinutes, fetchTrack, statusText } from "@/lib/track";

const TOKEN = "AbCdEfGhIjKlMnOpQrStUvWxYz012345_-";

function fake(status: number, body: unknown = null) {
  const calls: { url: string; init: RequestInit }[] = [];
  const fetcher = (async (url: string, init: RequestInit) => {
    calls.push({ url, init });
    return new Response(body == null ? null : JSON.stringify(body), { status });
  }) as unknown as typeof fetch;
  return { calls, fetcher };
}

describe("fetchTrack", () => {
  it("returns the trip and forwards the receiver's address, uncached", async () => {
    const data = { reference: "TL-24-000123", status: "IN_TRANSIT", vehicle: { category: "Pickup", plate: "AA 3-B12345" }, location: null, eta_s: 420 };
    const { calls, fetcher } = fake(200, data);
    const r = await fetchTrack(TOKEN, "196.188.1.2", fetcher, "http://api.test");
    expect(r).toEqual({ kind: "ok", data });
    expect(calls[0].url).toBe(`http://api.test/v1/public/track/${TOKEN}`);
    expect(calls[0].init.cache).toBe("no-store");
    expect((calls[0].init.headers as Record<string, string>)["x-forwarded-for"]).toBe("196.188.1.2");
  });

  it("does not call the backend for a malformed token", async () => {
    const { calls, fetcher } = fake(200, {});
    for (const bad of ["short", "x".repeat(101), "has/slash-and-more-characters", "a b c d e f g h i j k l m"]) {
      expect(await fetchTrack(bad, null, fetcher, "http://api.test")).toEqual({ kind: "gone" });
    }
    expect(calls).toHaveLength(0);
  });

  it("maps expired, rate-limited and failing answers", async () => {
    expect(await fetchTrack(TOKEN, null, fake(404).fetcher, "http://api.test")).toEqual({ kind: "gone" });
    expect(await fetchTrack(TOKEN, null, fake(429).fetcher, "http://api.test")).toEqual({ kind: "busy" });
    expect(await fetchTrack(TOKEN, null, fake(503).fetcher, "http://api.test")).toEqual({ kind: "error" });
    const down = (async () => {
      throw new TypeError("fetch failed");
    }) as unknown as typeof fetch;
    expect(await fetchTrack(TOKEN, null, down, "http://api.test")).toEqual({ kind: "error" });
  });
});

describe("config and text", () => {
  it("requires PUBLIC_API_URL in production only", () => {
    expect(() => apiUrl({ NODE_ENV: "production" } as NodeJS.ProcessEnv)).toThrow(/PUBLIC_API_URL/);
    expect(apiUrl({ NODE_ENV: "production", PUBLIC_API_URL: "https://api.example.et/" } as NodeJS.ProcessEnv)).toBe("https://api.example.et");
    expect(apiUrl({ NODE_ENV: "development" } as NodeJS.ProcessEnv)).toBe("http://localhost:8000");
  });

  it("labels statuses in both languages and rounds the ETA", () => {
    expect(statusText("IN_TRANSIT")).toEqual(["On the way to you", "ወደ እርስዎ በመምጣት ላይ"]);
    expect(statusText("SOMETHING_NEW")).toEqual(["SOMETHING_NEW", "SOMETHING_NEW"]);
    expect(etaMinutes(20)).toBe(1);
    expect(etaMinutes(430)).toBe(7);
    expect(etaMinutes(null)).toBeNull();
  });
});
