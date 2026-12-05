# DOC-20 — Deployment and DevOps Documentation

| Field | Value |
|---|---|
| Document ID | DOC-20 |
| Version | 1.2.1 |
| Date | 2026-12-05 |
| Status | Approved — provider-independent; hosting provider selected via RFP (D-03, ACT-03) |
| Owner | Cloud & DevOps Engineer |
| Diagrams | `../diagrams/deployment-architecture.md` |

## Table of contents
1. Environments · 2. Repository structure · 3. Git branching strategy · 4. CI/CD pipeline · 5. Infrastructure sizing · 6. Docker configuration · 7. Environment variables · 8. Database migrations in deployment · 9. Production deployment procedure · 10. Release readiness checklist · 11. Rollback procedures · 12. Mobile app release & Play Store requirements · 13. Web deployment · 14. Monitoring & centralized logging · 15. Backup, recovery & DR (summary) · 16. Application versioning

## 1. Environments
| Env | Purpose | Hosting | Deploy trigger | Data |
|---|---|---|---|---|
| `dev` (local) | Development | Docker Compose: postgres-postgis, redis, S3-compatible store (SeaweedFS; MinIO no longer publishes free images), ClamAV, mailpit, backend (hot reload), admin-web, public-web | Manual | Seed |
| `ci` | Automated tests | Ephemeral runners + Testcontainers | Every push/PR | Fixtures |
| `test` | QA functional testing, feature previews | K8s namespace `telalaki-test` | Merge to `main` (auto) | Synthetic |
| `staging` | Pre-production, UAT, load tests, provider sandboxes | K8s namespace `telalaki-staging`, prod-like topology at reduced scale | Release tag `vX.Y.Z-rc.N` (auto) | Synthetic/anonymised |
| `production` | Live | K8s `telalaki-prod` + data tier (DOC-07, deployment diagram) | Release tag `vX.Y.Z` + manual approval | Live |

## 2. Repository structure
Monorepo as in DOC-07 §15 (`apps/`, `packages/`, `infra/`, `docs/`, `.github/`). CODEOWNERS per area (backend, mobile, admin, infra, docs). Each app has its own README with run/test commands.

## 3. Git branching strategy — trunk-based
- `main` always releasable; short-lived feature branches `feat/<ticket>-<slug>`, `fix/…`, `chore/…`; PRs ≤ 400 lines preferred.
- Conventional Commits; squash merge; PR requires 1 approval (2 for `payments`, `ledger`, `identity`, `infra`), green CI, no unresolved comments.
- Feature flags (`features.*`) for incomplete features merged to `main`.
- Releases: tag `vX.Y.Z` on `main` (backend + web); mobile apps tagged `customer-vX.Y.Z+build`, `driver-vX.Y.Z+build`.
- Hotfix: branch from the release tag `hotfix/x.y.z+1`, cherry-pick to `main`.

## 4. CI/CD pipeline (GitHub Actions)
```mermaid
flowchart LR
    A[Push / PR] --> B[Lint & type check<br/>ruff, mypy, dart analyze, eslint, tsc]
    B --> C[Unit & integration tests<br/>pytest + Testcontainers, flutter test, vitest]
    C --> D[Security gates<br/>gitleaks, semgrep, pip-audit/npm audit/osv, license check]
    D --> E[Build images<br/>api/realtime/worker/scheduler share one image; admin-web; public-web]
    E --> F[Scan images Trivy + SBOM syft + sign cosign]
    F --> G{Branch?}
    G -- PR --> H[Report status]
    G -- main --> I[Push to registry → deploy test via Helm]
    I --> J[Smoke tests + API contract tests]
    J --> K["Tag rc → deploy staging → E2E, ZAP, performance (scheduled)"]
    K --> L[Tag release → manual approval → migrate job → deploy prod → smoke → monitor]
```
Mobile pipeline: analyze → test → golden tests → build signed AAB (per flavor `staging`/`prod`) → upload to Play Console internal track via fastlane (`supply`) → QA → promote to closed/open/production tracks. Signing keys held in Play App Signing; upload key in CI secret store.

## 5. Infrastructure sizing (initial production, Year-1 target) [BASELINE — validate with load tests]
| Component | Size |
|---|---|
| Kubernetes worker nodes | 3 × (4 vCPU, 16 GB RAM) across ≥ 2 failure domains |
| api | 2–6 pods × (1 vCPU, 1 GB) — HPA on CPU 60 % and p95 latency |
| realtime | 2–4 pods × (1 vCPU, 1 GB) |
| worker | 2–6 pods × (0.5 vCPU, 1 GB) by queue |
| scheduler | 1 pod × (0.25 vCPU, 512 MB) |
| admin-web / public-web | 2 pods each × (0.5 vCPU, 512 MB) |
| PostgreSQL | Primary 4 vCPU / 16 GB / 500 GB SSD (IOPS ≥ 3,000); replica same |
| Redis | 2 vCPU / 4 GB primary + replica + 3 Sentinels |
| Object storage | 1 TB initial, versioned |
| Monitoring stack | 1 node-equivalent (4 vCPU / 16 GB) + 500 GB storage |

## 6. Docker configuration
- Backend image: multi-stage (`python:3.12-slim` builder with uv/pip wheels → slim runtime), non-root UID 10001, read-only root FS, `tini` init; entrypoint selects process type via `TELALAKI_PROCESS=api|realtime|worker|scheduler|migrate`.
- Web images: `node:24-alpine` (Node 24 LTS, supported until April 2028) multi-stage, Next.js standalone output, non-root.
- Health endpoints: `/healthz` (liveness, no dependencies), `/readyz` (DB + Redis reachable).
- Images pinned by digest in Helm values; base images updated weekly by Renovate.
- Local `infra/docker/compose.yaml` provides all dependencies; `make dev` boots full stack with seed data.

## 7. Environment variables (12-factor; secrets via secret manager)
| Variable | Example / note | Secret |
|---|---|---|
| `TELALAKI_ENV` | `local` / `test` / `staging` / `production`. `production` enables the placeholder price guard (ADR-017), which no other variable can disable | – |
| `TELALAKI_PROCESS` | `api` | – |
| `DATABASE_URL` | `postgresql+asyncpg://…` | ✓ |
| `DATABASE_REPLICA_URL` | read replica | ✓ |
| `REDIS_URL` / `REDIS_SENTINELS` | | ✓ |
| `JWT_SIGNING_KEYS` | JWK set (current + previous) | ✓ |
| `OTP_PEPPER` | random 32 bytes | ✓ |
| `FIELD_ENCRYPTION_KEY_ID` | Vault transit key name | – |
| `VAULT_ADDR` / auth | | ✓ |
| `S3_ENDPOINT`, `S3_BUCKET_PRIVATE`, `S3_BUCKET_PUBLIC`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` | | ✓ (keys) |
| `STORAGE_PROVIDER` | `s3`; `none` is refused in staging and production | – |
| `S3_PUBLIC_ENDPOINT` | Host the apps upload to through signed URLs (the signature covers it); `https://` in staging and production. Defaults to `S3_ENDPOINT` | – |
| `S3_REGION` | default `us-east-1` | – |
| `S3_SERVER_SIDE_ENCRYPTION` | `true` required in staging and production (DOC-17 §8) | – |
| `MALWARE_SCANNER`, `CLAMAV_HOST`, `CLAMAV_PORT` | `clamav` (clamd, port 3310); `none` is refused in staging and production (DOC-18 §7) | – |
| `GOOGLE_MAPS_SERVER_KEY` | server-restricted | ✓ |
| `CHAPA_SECRET_KEY`, `CHAPA_WEBHOOK_SECRET`, `CHAPA_BASE_URL` | | ✓ |
| `TELEBIRR_APP_ID`, `TELEBIRR_SHORT_CODE`, `TELEBIRR_PRIVATE_KEY`, `TELEBIRR_PUBLIC_KEY` | Phase 2 | ✓ |
| `SMS_PRIMARY_PROVIDER`, `AFROMESSAGE_TOKEN`, `AFROMESSAGE_SENDER_ID`, `SMS_SECONDARY_*` | | ✓ |
| `FCM_PROJECT_ID`, `FCM_SERVICE_ACCOUNT_JSON` | | ✓ |
| `SMTP_HOST`, `SMTP_USER`, `SMTP_PASSWORD` | | ✓ |
| `SENTRY_DSN` | self-hosted GlitchTip/Sentry | ✓ |
| `OTEL_EXPORTER_OTLP_ENDPOINT` | | – |
| `CORS_ALLOWED_ORIGINS` | admin/public origins | – |
| `PUBLIC_TRACKING_BASE_URL` | `https://track.telalaki.et` | – |
| Admin web: `BACKEND_URL`, `SESSION_COOKIE_SECRET`, `NEXT_PUBLIC_MAPS_WEB_KEY` | | ✓ (secret) |
| Flutter (build-time `--dart-define`): `API_BASE_URL`, `WS_URL`, `SENTRY_DSN`, `FLAVOR` | Maps key in `AndroidManifest` via Gradle per flavor | – |
Business configuration lives in `system_settings`, not env vars.

## 8. Database migrations in deployment
1. Helm pre-upgrade hook runs `migrate` Job (`alembic upgrade head`) with `telalaki_migrator` credentials.
2. Migrations must be backward-compatible with the running version (expand/contract, DOC-09 §10).
3. Job failure aborts the release; no application pods are updated.
4. Data backfills run as worker tasks after deploy, idempotent and resumable.

## 9. Production deployment procedure
1. Confirm release readiness checklist (§10) and change ticket approved; announce in ops channel.
2. Verify last backup succeeded and WAL archiving healthy.
3. Create tag `vX.Y.Z` → pipeline builds/signs (already built at rc; promotion uses same digest).
4. Approver (Tech Lead + Ops Manager for business-impacting changes) approves production job.
5. Migration job runs → Helm rolling update (maxUnavailable 0, maxSurge 25 %); realtime pods drain WebSockets gracefully (30 s, clients reconnect).
6. Automated smoke tests (health, OTP to test number in sandbox mode flag, quote, create/cancel test trip in test service area, admin login).
7. Monitor dashboards 30 min (error rate, latency, WS connections, matching time, payment success). 
8. Close change ticket with release notes.
Deploy windows: Mon–Thu 10:00–15:00 EAT; avoid Friday/weekend and holiday peaks unless hotfix.

## 10. Release readiness checklist
- [ ] All CI gates green; no critical/high vulnerabilities
- [ ] Test exit criteria met (DOC-19 §5); UAT sign-off if business-facing
- [ ] Migrations reviewed (expand/contract), tested on staging snapshot
- [ ] Feature flags set; config changes documented
- [ ] Release notes (internal + driver/customer-facing if needed, en/am)
- [ ] Rollback plan confirmed
- [ ] On-call engineer assigned

## 11. Rollback procedures
| Situation | Action |
|---|---|
| Bad application release, no schema change | `helm rollback telalaki <prev-revision>` (≤ 5 min); verify smoke tests |
| Release with expand-only migration | Roll back application only (schema stays — compatible by design) |
| Destructive/contract migration problem | Never auto-downgrade; apply forward-fix migration; if data damaged → PITR to new cluster and controlled cut-over (DOC-26) |
| Feature misbehaviour | Turn off feature flag (immediate, no deploy) |
| Mobile release defect | Halt staged rollout in Play Console; ship hotfix build; raise `min_supported_version` only if critical |
| Config change error | Revert setting (history in audit log) |

## 12. Mobile app release & Play Store requirements
- Separate apps: **Telalaki** (`et.telalaki.customer`) and **Telalaki Driver** (`et.telalaki.driver`) — package names depend on domain decision (A-01).
- Requirements to prepare: Google Play developer account (organisation, D-U-N-S/verification as required by Google at the time), app signing via Play App Signing, target API level per current Play requirement, **Data safety** form, privacy policy URL, content rating, store listings in English and Amharic, screenshots per form factor.
- **Location permissions:** driver app uses a **foreground service of type `location`** while online; Play requires a foreground service declaration and justification video if applicable; avoid `ACCESS_BACKGROUND_LOCATION` unless Google's review requires it — if needed, prepare the permission declaration form and in-app prominent disclosure.
- Full-screen intent permission (Android 14+) declaration for offer alerts.
- Release tracks: internal (team) → closed testing (pilot users, ≥ 14 days if account rules require) → production staged rollout 10 % → 50 % → 100 % with crash-free ≥ 99.5 % gate.
- Versioning: `versionName` semver, `versionCode` monotonic (`YYMMDDNN`).
- In-app update: Play In-App Updates API (flexible) + server `min_supported_version` (forced).
- iOS (R2): App Store Connect, background location modes justification, privacy nutrition labels.

## 13. Web deployment
Admin and public web deployed as containers (same pipeline); static assets with content hashes and long cache; CDN optional (data residency check for cached personal data — tracking API responses `Cache-Control: no-store`). Admin protected additionally by optional IP allow-list / VPN for staff networks.

## 14. Monitoring & centralized logging
- **Metrics:** Prometheus scraping app `/metrics` (internal port), node exporter, postgres_exporter, redis_exporter, ingress metrics; business metrics (`trips_active`, `drivers_online`, `match_time_seconds`, `payment_success_ratio`, `offer_acceptance_ratio`).
- **SLOs & alerts:** API availability 99.5 % (multi-window burn-rate alerts), p95 latency, WS connection drop rate, Celery queue latency > 30 s, outbox backlog > 1,000, DB replication lag > 30 s, disk > 80 %, certificate expiry < 14 d, SMS failure ratio > 20 %, payment verification failures, matching time p95 > 120 s.
- **Logs:** JSON to stdout → Promtail → Loki; retention 90 days (security 1 year); PII masking in logger.
- **Tracing:** OpenTelemetry SDK (FastAPI, SQLAlchemy, httpx, Celery) → OTLP collector → Tempo (optional at MVP).
- **Errors:** Sentry SDK → self-hosted GlitchTip/Sentry; release health per app version.
- **On-call:** weekly rotation, runbooks in DOC-23, alert routing via Alertmanager to email + chat/SMS.

## 15. Backup, recovery & DR (summary)
See DOC-26. Daily full + continuous WAL (pgBackRest) to secondary site; Redis RDB snapshots (non-critical); object storage versioning + daily replication; configuration in Git (GitOps) enables cluster rebuild.

## 16. Application versioning
- Backend/web: SemVer `MAJOR.MINOR.PATCH` per release tag; API version independent (`/v1`).
- Mobile: SemVer + build number; compatibility matrix maintained (app version ↔ minimum API features).
- `GET /v1/catalog/app-config` returns `min_supported_version` and `latest_version` per app.
- CHANGELOG.md generated from Conventional Commits.
