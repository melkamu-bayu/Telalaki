import type { NextConfig } from "next";
import createNextIntlPlugin from "next-intl/plugin";

// Static security headers (DOC-18 §5). The Content-Security-Policy with a per-request script
// nonce is set in src/proxy.ts.
const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
  { key: "Strict-Transport-Security", value: "max-age=31536000" },
];

const nextConfig: NextConfig = {
  output: "standalone", // small Docker image (DOC-20 §6)
  poweredByHeader: false,
  // Cache Components and partial prefetching are off: every admin page is rendered per request
  // behind a session check, and a nonce-based CSP cannot work with a prerendered static shell.
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default createNextIntlPlugin("./src/i18n/request.ts")(nextConfig);
