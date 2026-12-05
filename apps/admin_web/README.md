# Telalaki Admin (admin_web)

Next.js (App Router, TypeScript strict, Tailwind). Port 3000. Requires Node 24 (see `.nvmrc` at the repository root).

```sh
npm ci
npm run dev        # http://localhost:3000
npm run lint
npm run typecheck
npm run build
npm test           # Vitest: BFF unit tests
```

## Sign-in (Milestone 2.5)
Screens: sign-in (AS-01), two-step verification and invite enrolment with QR code and recovery
codes (AS-02), forgot and reset password (AS-03), and a portal frame whose menu shows only the
sections the admin's roles allow. The sections themselves are placeholders until their
milestones; opening one without permission shows "access denied".

**BFF (DOC-07 §5.3):** the browser talks only to `/bff/auth/*` route handlers on this server.
They call the Admin API with the admin's session token, which lives in an `HttpOnly`, `Secure`,
`SameSite=Strict` cookie (`__Host-tl_admin`; the pre-MFA token in `__Host-tl_admin_mfa`, 5 min).
JavaScript never sees a token. State-changing calls need the `X-Telalaki-CSRF: 1` header and a
same-origin `Origin` (DOC-18 §5). Every portal page checks the session with the backend, so
revocation, deactivation and the 30-minute idle timeout apply at once; the browser warns at 25
minutes (TC-ADM-004).

**Security headers:** `src/proxy.ts` sets a per-request Content-Security-Policy with a script
nonce. Cache Components and partial prefetching are therefore off: a prerendered shell cannot
carry a nonce, and every admin page is rendered per request anyway.

| Variable (server only) | Purpose |
|---|---|
| `ADMIN_API_URL` | Backend base URL from this server, e.g. `http://api:8000`. Default `http://localhost:8000` in development. |
| `ADMIN_WEB_ORIGIN` | The portal's public origin for the CSRF check. Must be `https://` in staging and production. |
| `ADMIN_MEDIA_ORIGIN` | Optional. Origin of the object store serving signed review images (for example `http://localhost:8333` locally). Added to the CSP `img-src`; without it document and vehicle images do not load. |

Local run: `make up` for the backend, then `npm run dev`. Create the first Super Admin with the
backend's `admin_bootstrap` command (see `apps/backend/README.md`), open the printed invite link,
and read reset emails at http://localhost:8025.

**Deployment note:** the backend limits sign-in attempts per client IP. The BFF forwards the
browser's address in `X-Forwarded-For`; the API must trust it only from the admin-web pods
(uvicorn `--forwarded-allow-ips`), otherwise all admins share the BFF's address.
