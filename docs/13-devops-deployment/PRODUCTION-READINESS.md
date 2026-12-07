# Production readiness — status and runbook additions

Companion to DOC-20 (deployment) and DOC-26 (backup and DR). DOC-20 remains the approved
plan; this file records what is implemented and verified, what is still open, and what needs
a decision or an account from the project owner. Last updated: 2026-12-07.

## 1. Status at a glance

| Area | Status | Evidence |
|---|---|---|
| Container images (api/realtime/worker/scheduler/migrate, admin-web, public-web) | **Done.** Non-root; OS security updates applied at build; npm/corepack removed from web runtimes | CI `security` workflow: Trivy, fixable HIGH/CRITICAL = 0 on all three images |
| Dependency and code scanning | **Done in CI.** pip-audit (locked runtime deps), Bandit (medium+), gitleaks, Trivy | CI `security` workflow green |
| Forwarded client address | **Enforced.** api/realtime refuse to start in staging/production without `FORWARDED_ALLOW_IPS` | §3; verified with the runtime image |
| Health | **Done.** `/healthz` (liveness), `/readyz` (PostgreSQL + Redis) | Integration tests; smoke test |
| Metrics | **Done.** Prometheus on internal `METRICS_PORT` (request counts and latency by route template; trips active/searching, drivers online, outbox backlog/age) | Unit + integration tests; scraped from the runtime image |
| Error tracking (Sentry/GlitchTip), tracing (OpenTelemetry) | **Not implemented.** Needs a DSN / collector from the chosen hosting | §6 |
| Smoke tests | **Done.** `infra/smoke/smoke.py` (read-only) | Passed against the local stack and the runtime image |
| Backup restore check | **Done** for logical dumps: `infra/backup/verify_restore.py` | Passed: 73 tables, counts equal, ledger invariants, `pg_amcheck`, grants |
| pgBackRest (daily full + WAL, PITR) | **Not set up.** Needs the database host and the secondary site | DOC-26 |
| Kubernetes manifests | **Base written** (`infra/k8s/base`, `infra/k8s/migrate`): all processes, PDBs, probes, non-root and read-only filesystem, default-deny NetworkPolicy. **Overlays not written**: they need the hosting (`infra/k8s/README.md` lists what each overlay must provide) | `make k8s-check`: kustomize build + kubeconform against Kubernetes 1.33, 22 resources valid (CI `security`) |
| Field-encryption key provider (staging/production) | **Blocker.** Only the local key provider exists and it is refused outside local/test, so staging and production **cannot start**. Vault transit or the hosting secret manager is an open decision (DOC-18 §6) | `core/security/field_encryption.py` |
| Alert rules | **Done** (`infra/monitoring/alerts.yml`): 5xx ratio, p95, scrape down, outbox stuck, trips searching, stale gauges. Alert **delivery** (Alertmanager receiver) needs the on-call channel | `make alerts-test`: promtool unit tests incl. non-firing cases (CI `security`) |
| Release artifacts and Android signing | **Done**, not yet exercised: `release.yml` builds signed AABs and scanned image tarballs with checksums on a version tag; release builds refuse to run without the upload key | `docs/13-devops-deployment/RELEASE.md`; CI checks the refusal and compiles release and profile APKs |
| HTTPS | Terminated at the ingress or load balancer. Web apps send HSTS; `smoke.py --production` requires https and HSTS | §5 |
| Migrations and rollback | DOC-20 §8 and §11 apply unchanged. Migrations run as the `migrate` process with the migrator role | Integration suite runs every migration from an empty database |

## 2. Object storage — recommendation (decision needed)

Constraints from the approved documents: data stays in Ethiopia unless legally approved
(D-03, DOC-18 L1, DOC-26 §2). The API needs S3 compatibility with presigned PUT/GET. Staging
and production require server-side encryption (`S3_SERVER_SIDE_ENCRYPTION=true`) and a
malware scanner. DOC-26 also asks for versioning, daily replication to a second site, and a
quarterly sample restore. MinIO no longer publishes free images (DOC-20 §1).

**Recommendation:**
1. **Preferred:** the S3-compatible object storage of the chosen in-country hosting provider, **if** it offers all of:
   - presigned URLs;
   - server-side encryption honouring the `x-amz-server-side-encryption: AES256` header;
   - bucket versioning;
   - replication or backup to a second site in Ethiopia.
2. **Otherwise:** self-hosted **SeaweedFS** (Apache-2.0; already used in local development and CI, so the code path is tested):
   - at least 3 volume servers across 2 failure domains, with replication `010` or better;
   - a filer on PostgreSQL or another HA store;
   - the S3 gateway behind TLS;
   - daily `weed filer.backup` to the secondary site.
   - **Before choosing:** confirm on a staging cluster that the deployed SeaweedFS version accepts the SSE header (the API sends it). If it does not, encryption has to move to the disk level, and the `S3_SERVER_SIDE_ENCRYPTION` rule needs an approved change.
3. Two buckets as in DOC-20 §7: `S3_BUCKET_PRIVATE` (documents, proofs, cargo photos; never public) and `S3_BUCKET_PUBLIC` (catalog icons).

This choice depends on which hosting provider you select, so it is listed in §8.

## 3. Proxy and forwarded addresses

- The API trusts `X-Forwarded-For` only from the addresses in `FORWARDED_ALLOW_IPS`, a comma-separated list of ingress/load-balancer addresses or CIDRs. uvicorn reads it; the default is 127.0.0.1.
- Rate limits (OTP, tracking), audit logs and abuse checks use that address. If it is unset behind an ingress, every visitor shares the ingress's address and one rate limit. `scripts/entrypoint.sh` therefore exits with code 78 in staging and production when it is missing.
- `*` is accepted with a warning: use it only if the API pods cannot be reached except through the ingress (e.g. Kubernetes NetworkPolicy).
- The public website calls the tracking API server-side and forwards the visitor's address. The public-web pods' address range must also be in `FORWARDED_ALLOW_IPS` (apps/public_web/README.md).
- Next.js builds absolute redirect URLs from its own host name. The public site's `/track` form therefore uses a relative page refresh (CHANGELOG 1.2.39). The admin portal's redirects were checked and stay relative.

## 4. Deployment procedure additions (to DOC-20 §9)

1. Images are built once per commit in CI and promoted by digest.
2. `TELALAKI_PROCESS=migrate` runs before application pods are updated. On failure, stop.
3. After the rollout:

       python infra/smoke/smoke.py --production \
         --api https://<api host> --public https://<public host> --admin https://<admin host>

   In production mode it fails if:
   - any URL is not https, or HSTS is missing;
   - API docs are reachable;
   - the support phone is unset, or terms/privacy are still drafts;
   - a protected admin page redirects to an internal host.

   Exit code 0 means pass.
4. DOC-20 §9 step 6's booking checks (OTP to a test number, quote, create/cancel a test trip) need a sandbox test account and provider sandboxes. They are not automated yet.
5. Rollback: DOC-20 §11 applies unchanged. Never downgrade the schema automatically.

## 5. HTTPS and secrets

- TLS terminates at the ingress or load balancer with an automatically renewed certificate. Alert at 14 days before expiry (DOC-20 §14).
- Admin and public web send `Strict-Transport-Security: max-age=31536000`. The API sits behind the same ingress, which should add HSTS for the API host.
- Every secret listed in DOC-20 §7 comes from the secret manager as environment variables. Nothing is baked into images; gitleaks runs in CI. The production settings refuse to start with the local SMS stand-in, without object storage, or without the malware scanner (tests cover each case).

## 6. Monitoring and alerting

Implemented: `METRICS_PORT` exposes the following (scrape inside the cluster only; never route it through the ingress):
- `telalaki_http_requests_total{app,method,route,status}` and `telalaki_http_request_duration_seconds` (histogram);
- `telalaki_trips_active`, `telalaki_trips_searching` and `telalaki_drivers_online`;
- `telalaki_outbox_backlog` and `telalaki_outbox_oldest_age_seconds`;
- `telalaki_gauges_last_success_timestamp` (alert when older than 5 minutes).

Alert rules (thresholds from DOC-20 §14, [BASELINE]), implemented and unit-tested in `infra/monitoring/alerts.yml`:

| Alert | Expression (sketch) |
|---|---|
| API 5xx ratio > 2 % for 10 min | `sum(rate(telalaki_http_requests_total{status=~"5.."}[10m])) / sum(rate(telalaki_http_requests_total[10m])) > 0.02` |
| p95 latency > 1 s for 10 min | `histogram_quantile(0.95, sum by (le) (rate(telalaki_http_request_duration_seconds_bucket[10m]))) > 1` |
| Outbox backlog > 1,000 or oldest > 5 min | `telalaki_outbox_backlog > 1000 or telalaki_outbox_oldest_age_seconds > 300` |
| Trips stuck searching | `telalaki_trips_searching > 20` for 15 min (tune after pilot) |
| Metrics stale | `time() - telalaki_gauges_last_success_timestamp > 300` |
| Readiness failing | Probe failures from Kubernetes or the uptime checker on `/readyz` |

Not implemented yet:
- Error tracking (Sentry/GlitchTip SDK): needs a DSN.
- OpenTelemetry tracing.
- Worker queue latency, SMS failure ratio and payment metrics. These wait for the live providers.

Logs are already JSON (structlog) to stdout, ready for Loki or any collector.

## 7. What a hosting decision unlocks

Once a provider is chosen (in-country, per D-03), the following can be written and tested against it:
- Kubernetes manifests or a Helm chart (or a VM layout);
- the ingress and TLS;
- NetworkPolicy;
- pgBackRest with WAL archiving to the secondary site;
- the object storage of §2;
- the Prometheus/Alertmanager/Loki stack;
- the `staging` environment, with a full restore drill per DOC-26 §4.

Nothing here has been deployed: no environment, credentials or approvals exist yet.

## 8. Needed from the project owner (external dependencies)

| Item | Needed for | Status |
|---|---|---|
| AfroMessage account, sender ID, token | OTP and SMS in staging/production (the local stand-in is refused there) | Pending |
| Chapa merchant account, secret and webhook secret | Digital payments, driver wallet top-up | Pending (cash works without it) |
| Google Maps API keys (server, Android, web) and billing | Routing distance and ETA, maps in apps and admin | Pending (straight-line fallback is used without it) |
| Final production prices and commission | Pricing rule sets; production refuses placeholder prices (ADR-017) | Pending |
| Legal: terms of service and privacy policy (en/am), counsel approval | App consent screens, store listings, public site links | Pending (drafts only) |
| Production hosting provider in Ethiopia, domain(s), DNS | Everything in §7; package names (A-01) | Pending |
| Object storage choice (§2) | Uploads in staging/production | Pending: depends on the hosting |
| Support phone number | Apps, public site footer (smoke test requires it) | Pending |
| Native Amharic review of all app and site text, **and translation of 128 driver-app strings that have no Amharic yet** (the whole onboarding flow plus a few common words; they show in English. List: `flutter gen-l10n` in `apps/driver_app` → `build/untranslated_messages.json`) | Release: an Amharic-speaking driver cannot complete onboarding in Amharic | Pending |
| Firebase project (FCM) | Push notifications (job offers while the app is in the background) | Pending. The Android 13+ notification permission is already requested, for the location notice |
| Google Play developer account (and Apple, R2) | Store release (DOC-20 §12) | Pending |
| Error-tracking DSN (self-hosted GlitchTip/Sentry) | §6 | Pending: depends on the hosting |
| Real Android test devices (e.g. Samsung A54, Tecno, Infinix) and the Android SDK | Running `docs/12-testing/ANDROID-DEVICE-TESTS.md` (20 cases) | Pending: owner arranging |
| Field-encryption key provider: Vault (transit) or the hosting secret manager | Staging and production start-up (§1) | **Decision needed** |
| Android upload key(s), and whether both apps share one | Signed release bundles (RELEASE.md §2) | Pending: created by the release owner, never by CI or in git |
| On-call channel for alerts (e-mail, SMS gateway, Telegram, etc.) | Alertmanager routing | Pending |
