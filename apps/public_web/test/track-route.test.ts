import { NextRequest } from "next/server";
import { describe, expect, it } from "vitest";

import { GET } from "../src/app/track/route";

const TOKEN = "AbCdEfGhIjKlMnOpQrStUv_-12";

async function follow(link: string): Promise<{ target: string | undefined; res: Response; html: string }> {
  const res = GET(new NextRequest(`http://0.0.0.0:3001/track?link=${encodeURIComponent(link)}`));
  const html = await res.text();
  return { target: /content="0;url=([^"]+)"/.exec(html)?.[1], res, html };
}

describe("/track", () => {
  it("moves on to the tracking page with a relative address", async () => {
    const { target, res } = await follow(`https://telalaki.et/t/${TOKEN}`);
    expect(target).toBe(`/t/${TOKEN}`);
    expect(res.headers.get("location")).toBeNull();
    expect(res.headers.get("cache-control")).toBe("no-store");
    expect(res.headers.get("referrer-policy")).toBe("no-referrer");
  });

  it("sends anything else back to the form, never echoing the input", async () => {
    const { target, html } = await follow(`"><script>alert(1)</script>`);
    expect(target).toBe("/?track=invalid#track");
    expect(html).not.toContain("<script>");
  });
});
