# Kubernetes manifests

`base/` is provider-neutral and schema-checked in CI (`make k8s-check`). It is **not
deployable on its own**: each environment needs an overlay, which is written once the
hosting provider is chosen (PRODUCTION-READINESS §7). Nothing has been deployed.

| Path | Contents |
|---|---|
| `base/` | api, realtime (2 replicas, PDB, `/readyz` readiness), worker, scheduler (1 replica, `Recreate`: Celery beat must never run twice), admin-web, public-web, clamav; default-deny ingress NetworkPolicy; non-root, read-only root filesystem, no capabilities, no service-account token |
| `migrate/` | The migration Job, applied by the release pipeline before the rollout (RELEASE.md §4) |

## What an overlay (`overlays/<env>/`) must provide

| Item | How |
|---|---|
| Namespace | `namespace:` |
| Images | `images:` with **digests** from the release workflow (never tags) |
| `telalaki-app-secrets` | External Secrets from Vault or the hosting secret manager: `DATABASE_URL` (application role), `REDIS_URL`, `OTP_PEPPER`, `JWT_SIGNING_KEYS`, `S3_ACCESS_KEY`, `S3_SECRET_KEY` and the provider credentials. Never in git |
| `telalaki-migrator` | Secret with the migrator role's `DATABASE_URL` |
| Field-encryption key provider | **Blocked**: no staging/production provider exists yet (PRODUCTION-READINESS §8) |
| `telalaki-config` (merge) | `TELALAKI_ENV`, `FORWARDED_ALLOW_IPS` (the ingress controller's pod or node CIDR; the api and realtime refuse to start without it), `CORS_ALLOWED_ORIGINS`, `ADMIN_WEB_BASE_URL`, `PUBLIC_TRACKING_BASE_URL`, `REALTIME_PUBLIC_URL`, `S3_ENDPOINT`, `S3_PUBLIC_ENDPOINT`, `S3_BUCKET_PRIVATE`, `SMS_PROVIDER`, `EMAIL_PROVIDER` |
| `telalaki-web-config` (merge) | `ADMIN_WEB_ORIGIN` (https), `ADMIN_MEDIA_ORIGIN` |
| Migrate Job | Patch `TELALAKI_ENV` (the placeholder `set-by-overlay` is refused at start) |
| Ingress and TLS | Hosts for api, realtime (WebSocket timeouts), admin, public site; cert-manager or the provider's certificates; HSTS. Never route port 9100 |
| NetworkPolicies | Allow the ingress controller's namespace to api, realtime, admin-web and public-web; allow Prometheus to port 9100 |
| Scaling | HPA for api and realtime once load tests give targets (DOC-20 §6) |
| Database, Redis, storage | Managed or operator-run (CloudNativePG with WAL archiving is the default plan; DOC-26) |
| Monitoring | Load `infra/monitoring/alerts.yml`; Alertmanager routes `severity: page` and `severity: ticket` to the on-call channel |
