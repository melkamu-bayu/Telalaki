import { describe, expect, it } from "vitest";

import { fetchSiteConfig, trackToken } from "../src/lib/site";

const TOKEN = "AbCdEfGhIjKlMnOpQrStUv_-12";

describe("trackToken", () => {
  it("takes the token from the SMS link or alone", () => {
    expect(trackToken(`https://telalaki.et/t/${TOKEN}`)).toBe(TOKEN);
    expect(trackToken(`  https://telalaki.et/t/${TOKEN}/?utm=x  `)).toBe(TOKEN);
    expect(trackToken(`telalaki.et/t/${TOKEN}#top`)).toBe(TOKEN);
    expect(trackToken(TOKEN)).toBe(TOKEN);
  });

  it("refuses anything else", () => {
    for (const bad of [null, "", "hello", "https://evil.example/x", `../../${TOKEN}`, "a".repeat(600), "short"]) {
      expect(trackToken(bad)).toBeNull();
    }
    expect(trackToken(`https://telalaki.et/t/${TOKEN}<script>`)).toBeNull();
  });
});

describe("fetchSiteConfig", () => {
  it("reads the support phone and cities", async () => {
    const fake = (async (url: string) => {
      expect(url).toBe("http://api/v1/catalog/app-config");
      return new Response(
        JSON.stringify({ support_phone: "+251111000000", cities: [{ name_en: "Addis Ababa", name_am: "አዲስ አበባ" }] }),
      );
    }) as unknown as typeof fetch;
    expect(await fetchSiteConfig(fake, "http://api")).toEqual({
      supportPhone: "+251111000000",
      cities: [{ en: "Addis Ababa", am: "አዲስ አበባ" }],
    });
  });

  it("is null when the API fails, so the page still renders", async () => {
    const down = (async () => {
      throw new TypeError("fetch failed");
    }) as unknown as typeof fetch;
    const error = (async () => new Response("", { status: 503 })) as unknown as typeof fetch;
    expect(await fetchSiteConfig(down, "http://api")).toBeNull();
    expect(await fetchSiteConfig(error, "http://api")).toBeNull();
  });
});
