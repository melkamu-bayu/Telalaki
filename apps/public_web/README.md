# Telalaki (public_web)

Next.js (App Router, TypeScript strict, Tailwind). Port 3001. Requires Node 24 (see `.nvmrc` at the repository root).

```sh
npm ci
npm run dev        # http://localhost:3001
npm run lint
npm run typecheck
npm test           # unit tests (vitest)
npm run build
```

Pages:
- `/` placeholder, `/healthz`.
- `/t/{token}`: the receiver's tracking page (API-055, FR-CUS-29/30). Rendered per request on this server, never cached or indexed, refreshed every 15 s until the delivery ends. No map yet (no Google Maps key).

Configuration (server-only environment):
- `PUBLIC_API_URL`: backend base URL as seen from this server. Required in production; defaults to `http://localhost:8000` in development.
- The backend rate-limits tracking per client IP. This server forwards the receiver's `X-Forwarded-For`, so in deployment it must be in the backend's trusted forwarders (uvicorn `--forwarded-allow-ips`), or all receivers share one limit.

Security: a per-request nonce Content-Security-Policy is set in `src/proxy.ts` (DOC-18 §5).
