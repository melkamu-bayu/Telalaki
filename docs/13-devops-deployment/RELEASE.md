# Release engineering runbook

Extends DOC-20 §9–§12 and §16. What exists in the repository: the release workflow
(`.github/workflows/release.yml`), signed-build configuration in both Android apps, the
migration process, smoke tests (`infra/smoke/smoke.py`) and the restore check
(`infra/backup/verify_restore.py`). **Not yet possible:** publishing images, uploading to Play
and deploying. These need a registry, a Play Console account and an environment.

## 1. Versions

- Backend, web and apps share one release version, `MAJOR.MINOR.PATCH`, with `-rc.N` for staging candidates (DOC-20 §16). The git tag is `vX.Y.Z` or `vX.Y.Z-rc.N`.
- Android `versionName` is the version. `versionCode` is `YYMMDDNN` (DOC-20 §12), set by the release workflow (`--build-name` and `--build-number`). It is monotonic as long as fewer than 100 release runs happen per day.
- `pubspec.yaml` versions are for local builds only. The workflow overrides them.
- The API version (`/v1`) is independent. Mobile compatibility is enforced with `min_supported_version` in app-config.

## 2. Android signing (keys never enter git)

Play App Signing (DOC-20 §12): Google holds the **app signing key**; we hold an **upload key** per app.

Create the upload key once per app, on a trusted machine, by the release owner:

    keytool -genkeypair -v -keystore telalaki-driver-upload.jks -alias upload \
      -keyalg RSA -keysize 4096 -validity 10000

- Store the `.jks` file and both passwords in the organisation's password manager or secret store, with a second copy offline. `*.jks`, `*.keystore` and `key.properties` are git-ignored, and gitleaks runs in CI.
- **Local release build** (release owner only): create `apps/<app>/android/key.properties` (git-ignored):

      storeFile=/absolute/path/telalaki-driver-upload.jks
      storePassword=…
      keyAlias=upload
      keyPassword=…

- **CI:** in GitHub → Settings → Environments → `release` (add required reviewers):

  | Name | Kind | Value |
  |---|---|---|
  | `TELALAKI_UPLOAD_KEYSTORE_B64` | secret | `base64 -w0 telalaki-<app>-upload.jks` |
  | `TELALAKI_UPLOAD_STORE_PASSWORD`, `TELALAKI_UPLOAD_KEY_ALIAS`, `TELALAKI_UPLOAD_KEY_PASSWORD` | secret | |
  | `TELALAKI_PROD_API_BASE_URL`, `TELALAKI_PROD_WS_URL` | variable | `https://…`, `wss://…` (the prod flavor refuses anything else) |

  One environment holds one key, so the two apps need either one shared upload key or two environments. A shared key is simpler; separate keys limit the impact of a leak. **Decision for the release owner.**
- Without a key, `flutter build apk|appbundle --release` stops with "No upload key", which CI checks on every change. `TELALAKI_ALLOW_DEBUG_SIGNING=true` allows a debug-signed release build for local tests only; Play rejects such builds.
- If the upload key is lost or leaked, ask Google Play support to reset it. The app signing key is unaffected.

## 3. Release artifacts

`release.yml`, on a version tag:
1. Checks the `release` environment has every secret and variable; it stops otherwise.
2. Runs the app tests, then builds **AAB** bundles (prod flavor, obfuscated, with debug symbols kept for crash decoding) and SHA-256 checksums.
3. Builds the three container images, scans them with Trivy (fixable HIGH/CRITICAL fail the release) and saves them as `.tar.gz` with `SHA256SUMS` and image IDs.
4. Keeps everything as workflow artifacts for 90 days. Only people with repository access can download them.

When a registry exists, the images step pushes by digest instead of saving tarballs. Deployments then reference digests, never tags (DOC-20 §6). When Play Console exists, the bundles go to the internal track first (DOC-20 §12).

## 4. Database migrations in a release

1. Every migration is **expand/contract** (DOC-09 §10): a release only adds or relaxes; removals ship one release later, after no running version uses the old shape.
2. CI runs every migration from an empty database (backend integration suite) and the reference schema check (`security` workflow).
3. **Before production:**
   - restore the latest production backup into staging (`verify_restore.py --dump …`);
   - run `TELALAKI_PROCESS=migrate` against it and time it;
   - run the integration smoke against staging.
4. **In production:** confirm the backup and WAL are healthy (DOC-26 §3). Then run the `migrate` process with the migrator credentials **before** updating application pods. On failure, stop: the old pods keep running on the unchanged schema.
5. Never run `alembic downgrade` in production (DOC-20 §11). Fix forward; if data is damaged, use PITR to a new cluster (DOC-26 §5).

## 5. Deployment runbook (when an environment exists)

| Step | Action | Check |
|---|---|---|
| 1 | Release readiness checklist (DOC-20 §10); change approved | |
| 2 | Tag `vX.Y.Z-rc.N` → artifacts; deploy to **staging** | `smoke.py` against staging (no `--production`), passes |
| 3 | UAT on staging; device tests (`docs/12-testing/ANDROID-DEVICE-TESTS.md`) with the rc build | Results recorded |
| 4 | Tag `vX.Y.Z` (same commit) → artifacts | Image IDs equal to the rc's |
| 5 | Backup check, then `migrate` | Exit code 0 |
| 6 | Roll out api, realtime, worker, scheduler, admin-web, public-web (max unavailable 0) | `/readyz` green on every pod |
| 7 | `python infra/smoke/smoke.py --production --api … --public … --admin …` | Exit code 0 |
| 8 | Watch the dashboards for 30 minutes (error rate, p95, outbox backlog, trips searching; PRODUCTION-READINESS §6) | No alert |
| 9 | Play: internal → closed → staged production rollout 10 % → 50 % → 100 % | Crash-free ≥ 99.5 % |

## 6. Rollback

| Situation | Action |
|---|---|
| Smoke test fails, no schema change | Redeploy the previous release's image digests; run the smoke test again |
| Release included an expand-only migration | Roll back the application only; the schema stays (compatible by design) |
| Data damaged | Stop writes (scale the api and worker to 0), PITR to a new cluster, then a controlled cut-over (DOC-26) |
| Mobile defect | Halt the staged rollout in Play Console; hotfix; raise `min_supported_version` only if critical |
| Config or price error | Revert the setting in the admin portal (audit log has the history) |

Keep the previous release's artifacts until the next release has run for 7 days.

## 7. First-time production setup

1. Run `infra/db/bootstrap-roles.sql` once with the DBA account (passwords from the secret manager).
2. Run `migrate`.
3. Create the first Super Admin with:

       python -m telalaki.entrypoints.admin_bootstrap --email … --name "…"

   Hand the printed single-use invite link (72 h) to that person over a secure channel; they set a password and an authenticator app. There are no default credentials.
4. Configure in the admin portal:
   - approved prices and commission (production refuses placeholder prices);
   - cities and service areas;
   - support phone;
   - published legal versions.
