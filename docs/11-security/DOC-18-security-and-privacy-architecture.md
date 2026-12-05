# DOC-18 — Security and Privacy Architecture

| Field | Value |
|---|---|
| Document ID | DOC-18 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — §11 items marked [TO VERIFY] require legal confirmation before pilot |
| Owner | Cybersecurity Specialist |
| Baselines | OWASP ASVS 4.0 L2, OWASP MASVS L1, OWASP API Security Top 10 (2023), CIS Benchmarks for Kubernetes/Linux |

## Table of contents
1. Security objectives · 2. Threat model · 3. Authentication & OTP protection · 4. Authorization (RBAC) · 5. API & application security · 6. Transport & data encryption · 7. Secure file uploads · 8. Payment security · 9. Fraud & abuse controls · 10. Location & personal data protection · 11. Ethiopian legal & regulatory requirements · 12. Secrets, infrastructure & access management · 13. Logging, audit & monitoring · 14. Vulnerability management · 15. Incident response · 16. Backup security · 17. Security acceptance criteria

## 1. Security objectives
Confidentiality of personal, location and financial data; integrity of trips, prices and ledger; availability of booking and tracking; accountability of every admin and money action; legal compliance.

## 2. Threat model (STRIDE summary)
| Asset / actor | Threat | Example | Primary controls |
|---|---|---|---|
| Customer accounts | Spoofing | SIM swap / OTP interception, OTP brute force | OTP rate limits & attempt caps, device binding of sessions, refresh-token reuse detection, notify on new device login |
| Driver accounts | Spoofing / fraud | Account sharing, fake documents, identity substitution | Live selfie, manual document review, duplicate checks, periodic selfie re-verification (post-MVP), device change alerts |
| Admin accounts | Elevation | Phishing → admin takeover | MFA (TOTP), IP allow-list option, short sessions, least privilege, maker-checker on money |
| Payments | Tampering | Client-modified amounts, fake success redirects, webhook forgery, replay | Server-side amounts, provider verify before success, signed webhooks, idempotency, unique success constraint |
| Trips | Repudiation / tampering | Driver marks delivered without delivery; fake GPS | Delivery code, photo with server metadata, geofence, `is_mock` detection, audit trail |
| GPS data | Information disclosure | Customer stalking driver / driver stalking customer after trip | Location shared only during active trip; public link expires; no historical location exposed to users |
| Personal data | Disclosure | IDOR on trips/files; over-broad admin access | Object-level authorisation on every query, signed short-lived file URLs, PII masking, restricted-data view audit |
| Platform | DoS | OTP SMS pumping, request floods | Ingress rate limits, per-phone/IP/device OTP limits, CAPTCHA-free risk scoring (post-MVP), autoscaling |
| Supply chain | Tampering | Malicious dependency | Lock files, Dependabot/Renovate, SCA scanning, signed images, SBOM |

## 3. Authentication & OTP protection (FR-AUTH)
- OTP: 6 digits from CSPRNG; stored as HMAC-SHA256 with server pepper; TTL 5 min; 5 attempts; constant-time compare; single use.
- Send limits: per phone, per IP, per device (DOC-10 §9); global SMS spend circuit breaker (alert + throttle when hourly SMS volume > 3× baseline) to counter **SMS pumping**.
- Phone numbers validated to Ethiopian mobile ranges only (no premium/international numbers) — reduces pumping risk.
- Tokens: access JWT 15 min (ES256, `kid` key rotation every 90 days, previous key valid for verification 24 h); refresh token 256-bit opaque, hashed (SHA-256) in `sessions`, rotation on every use, **reuse detection revokes the whole family** and forces re-login.
- Mobile token storage: Android Keystore-backed encrypted storage (flutter_secure_storage); never in logs or plain prefs.
- New-device login → push/SMS notice to user.
- Admin: Argon2id (memory ≥ 64 MiB, iterations ≥ 3, parallelism 1 — tune to ~250 ms), password policy: ≥ 12 chars, breached-password check (k-anonymity HIBP API **or** offline list — choose per data-residency review), lockout 5 failures / 15 min with exponential delay, TOTP mandatory (RFC 6238), recovery codes (10, hashed), session idle 30 min / absolute 12 h, re-auth (MFA) for highly sensitive actions (role changes, payout execution).

## 4. Authorization (RBAC)
- Backend enforces every permission via dependency injection guard `require(permission)`; plus **object-level checks** (customer only own trips; driver only own trips/offers; city-scoped admin roles only their city).
- System roles and default permissions:

| Permission \ Role | Super Admin | Ops Manager | Verification Officer | Dispatcher | Support Agent | Finance Officer | Analyst |
|---|---|---|---|---|---|---|---|
| dashboard.view | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ |
| trips.view / trips.monitor | ✓ | ✓ | – | ✓ | ✓ | ✓ | ✓ (view) |
| trips.dispatch | ✓ | ✓ | – | ✓ | – | – | – |
| trips.cancel | ✓ | ✓ | – | ✓ | ✓ | – | – |
| trips.pod_override | ✓ | ✓ | – | ✓ | – | – | – |
| customers.view | ✓ | ✓ | – | ✓ | ✓ | ✓ | – |
| customers.suspend | ✓ | ✓ | – | – | – | – | – |
| drivers.view | ✓ | ✓ | ✓ | ✓ | ✓ | ✓ | – |
| drivers.verify | ✓ | ✓ | ✓ | – | – | – | – |
| drivers.approve | ✓ | ✓ | ✓ | – | – | – | – |
| drivers.suspend | ✓ | ✓ | – | – | – | – | – |
| vehicles.view / vehicles.verify | ✓ | ✓ | ✓ | view | view | – | – |
| pricing.view | ✓ | ✓ | – | – | – | ✓ | ✓ |
| pricing.edit (maker) | ✓ | ✓ | – | – | – | – | – |
| pricing.approve (checker) | ✓ | – | – | – | – | ✓ | – |
| promotions.manage | ✓ | ✓ | – | – | – | – | – |
| config.service_areas / config.catalog | ✓ | ✓ | – | – | – | – | – |
| config.templates | ✓ | ✓ | – | – | – | – | – |
| config.settings | ✓ | – | – | – | – | – | – |
| finance.view | ✓ | view | – | – | – | ✓ | ✓ |
| finance.refund (request) | ✓ | ✓ | – | – | ✓ | ✓ | – |
| finance.adjust (maker) | ✓ | – | – | – | – | ✓ | – |
| finance.approve (checker) | ✓ | – | – | – | – | ✓ | – |
| finance.payouts | ✓ | – | – | – | – | ✓ | – |
| support.view / support.manage | ✓ | ✓ | – | ✓ | ✓ | view | – |
| support.incidents | ✓ | ✓ | – | – | ✓ | – | – |
| reports.view | ✓ | ✓ | – | – | – | ✓ | ✓ |
| reports.export | ✓ | ✓ | – | – | – | ✓ | ✓ |
| admins.manage | ✓ | – | – | – | – | – | – |
| audit.view | ✓ | – | – | – | – | – | – |
| pii.view_restricted (ID images, full account numbers) | ✓ | – | ✓ | – | – | ✓ (accounts) | – |
- Maker-checker: the same admin cannot approve their own request (DB `CHECK` + service rule).
- Quarterly access review of admin accounts; deprovision within 24 h of staff exit.

## 5. API & application security
- Input validation with Pydantic strict types; reject unknown fields; length limits on all strings; enum whitelists.
- **SQL injection:** SQLAlchemy parameterised queries only; raw SQL forbidden except reviewed, parameterised reporting queries; DB role least privilege (DOC-09 §9).
- **XSS:** React auto-escaping; no `dangerouslySetInnerHTML` except sanitized (DOMPurify) template previews; strict CSP (`default-src 'self'`; maps domains whitelisted; nonces for scripts); notification templates rendered with sandboxed engine and auto-escape.
- **CSRF:** admin cookies `SameSite=Strict`, `Secure`, `HttpOnly`; BFF requires custom header + Origin check on state-changing routes; mobile APIs use bearer tokens (not cookies).
- Security headers: HSTS (1 year, preload after stabilisation), X-Content-Type-Options, Referrer-Policy `strict-origin-when-cross-origin`, Permissions-Policy, frame-ancestors 'none'.
- CORS: only admin and public web origins for respective endpoints; none for mobile API.
- Mass assignment prevention: explicit request schemas per action.
- SSRF: no user-supplied URLs fetched server-side (webhook URLs are configuration).
- Error handling: Problem Details without stack traces; unique request ID.
- Rate limiting: DOC-10 §9.
- OWASP API Top 10 checklist enforced in code review template.

## 6. Transport & data encryption
- TLS 1.2+ (prefer 1.3), modern cipher suites, certificates via cert-manager (ACME) or provider CA; internal service traffic within cluster encrypted where crossing nodes/sites (WireGuard/mesh or TLS to DB and Redis).
- At rest: encrypted volumes (LUKS or provider disk encryption, AES-256) for DB, Redis persistence, object storage (SSE); backups encrypted (pgBackRest AES-256-CBC with separate key).
- **Field-level encryption** (AES-256-GCM via envelope encryption with a KMS/Vault transit key) for: national ID numbers, payout account numbers, admin TOTP secrets, and the **trip delivery code** (encrypted copy for display to the customer; verification uses a separate HMAC, attempts limited — FR-DRV-12). The code is deleted from the trip when it reaches a terminal status.
- Mobile: no sensitive data cached unencrypted; screenshots of OTP and payment screens blocked via `FLAG_SECURE` (customer payment, driver wallet).
- Certificate pinning not used at MVP (DOC-04 §3.4); reconsider after launch.

## 7. Secure file uploads
Pre-signed URLs scoped to exact key, content type and max size; allowed MIME (JPEG, PNG, HEIC, WebP, PDF); server verifies magic bytes; images re-encoded (strips active content and EXIF; capture metadata kept server-side in `files`); PDF sanitised or rasterised for viewing; ClamAV scan before `CLEAN`; files never served from the API domain; download via short-lived signed URL after authorisation; no public bucket listing.

## 8. Payment security
- Hosted checkout only (no card data); amounts and references generated server-side.
- Webhooks: signature verification, timestamp tolerance, IP allow-list if published, deduplication, then **server-to-server verify** call before state change.
- Reconciliation jobs (DOC-16 §11); alerts on mismatches.
- Refunds/adjustments/payouts with maker-checker and limits; payout method change → OTP + 24 h cooling + notification to driver (prevents account-takeover payout theft).
- Provider credentials in secret manager; separate sandbox and live keys; live keys never in non-production.

## 9. Fraud and abuse controls
| Fraud pattern | Control |
|---|---|
| Fake trips (driver + accomplice customer) to farm promos | Promo limits per device/phone, first-trip promos require new device install ID + phone, anomaly report (same device pairs, short trips) |
| GPS spoofing | `is_mock` flag, speed/teleport checks, geofence + photo evidence, manual review |
| Cash commission evasion | Wallet blocking limit; customer receipt shows driver must confirm cash; ratings prompt asks "Did you pay cash of ETB X?" mismatch → case |
| Off-platform deals after first trip | Phone numbers visible only during active trip (masked calling later Q-15); policy & driver incentives |
| Fake driver documents | Officer training, checklist, duplicate detection, optional in-person inspection, (later) Fayda verification |
| OTP SMS pumping | §3 limits and spend circuit breaker |
| Account takeover via SIM swap | New device notice, payout cooling period, support verification for phone change without old SIM |

## 10. Location & personal data protection (privacy by design)
- **Data minimisation:** collect only fields listed in DOC-05; DOB and ID only for drivers; receivers only name + phone.
- **Purpose limitation:** location used for matching, tracking, safety, dispute resolution; not sold or shared for advertising.
- **Visibility rules:** customer sees driver location only from assignment to delivery; driver sees exact pickup address only after acceptance; public tracking shows plate, first name, live position, ETA — no customer data; link expires.
- **Retention:** DOC-04 §5.3; GPS raw points 180 days then down-sampled; automated purge jobs.
- **Data subject rights:** access/export (support-assisted at MVP, JSON/PDF export), rectification (profile edit), deletion/anonymisation (FR-AUTH-09) subject to legal retention.
- **Consent & notices:** privacy notice in en/am at registration; version tracked; marketing opt-in separate; driver consent for background location/foreground service explained.
- **Staff access:** need-to-know, masked by default, restricted-data views audited.
- **DPIA** (data protection impact assessment) to be completed before pilot for tracking and driver verification processing.

## 11. Ethiopian legal and regulatory requirements
> Status legend: **[CONFIRMED-PUBLIC]** = existence and key content verified in public sources on 2026-12-05 (legal interpretation still required); **[TO VERIFY]** = must be confirmed by Ethiopian legal counsel before relying on it; **[ASSUMPTION]** = working assumption.

| # | Area | Requirement / question | Status | Owner |
|---|---|---|---|---|
| L1 | Personal data | **Personal Data Protection Proclamation No. 1321/2024** adopted 4 April 2024, in force 24 July 2024; enforced by the **Ethiopian Communications Authority**; requires personal data collected in Ethiopia to be stored on servers in Ethiopia, with cross-border transfers only under specified conditions; defines sensitive personal data. → hosting D-03, DPIA, registration/notification duties, breach notification timelines, data subject rights procedures, DPO appointment need. | [CONFIRMED-PUBLIC] existence & localisation principle; obligations detail [TO VERIFY] | Legal |
| L2 | Road transport | **Road Transport Proclamation No. 1274/2022** gives the **Ministry of Transport and Logistics** authority to regulate freight and passenger transport via directives; freight operators are subject to licensing/commercialisation directives. Whether Telalaki needs a licence (e.g., as a logistics/freight intermediary or technology platform) and whether individual owner-operators may be onboarded (Q-02). | [CONFIRMED-PUBLIC] proclamation; applicability [TO VERIFY] | Legal |
| L3 | City regulation | Addis Ababa City Council granted the **Addis Ababa Transport Bureau** a mandate over app-based ride-hailing (reported 2022). Whether this extends to cargo apps; any registration, data-sharing or vehicle-plate (code) requirements. | [CONFIRMED-PUBLIC] passenger ride-hailing mandate (news report); cargo applicability [TO VERIFY] | Legal |
| L4 | Payments | Payment gateways are licensed by the **National Bank of Ethiopia** (Chapa holds such a licence). Telalaki collecting customer funds and paying drivers (holding balances) may raise **payment-service / e-money** questions; preferred structure: funds collected by licensed provider and settled to Telalaki merchant account; driver wallet is an accounting record of payables, not stored value. | [CONFIRMED-PUBLIC] NBE licensing of gateways; Telalaki structure [TO VERIFY] | Legal / Finance |
| L5 | Tax | **VAT Proclamation No. 1341/2024** (standard rate 15 %, rules on electronic platforms) — VAT base on fares vs commission, invoicing/receipt rules, registration thresholds; withholding on payments to drivers; income tax for platform. (Q-04) | [CONFIRMED-PUBLIC] proclamation & 15 % rate; application [TO VERIFY] | Tax advisor |
| L6 | Electronic transactions & consumer | Validity of electronic contracts/signatures for Terms acceptance and POD signatures; consumer protection obligations (price display, complaints). Relevant proclamations to be identified by counsel. | [TO VERIFY] | Legal |
| L7 | Insurance | Compulsory third-party motor insurance for vehicles (required document); goods-in-transit insurance options (Q-05). | [TO VERIFY] | Legal |
| L8 | Labour classification | Drivers as independent contractors vs employees; contract design. | [TO VERIFY] / [ASSUMPTION] A-04 | Legal |
| L9 | Telecom / SMS | Sender ID registration and A2P SMS rules (via provider); marketing SMS consent. | [TO VERIFY] | Ops |
| L10 | Cybercrime & lawful requests | Procedure for law-enforcement data requests (logging, legal review before disclosure). | [TO VERIFY] | Legal |
| L11 | Business licence | Trade licence category for the operating company; foreign-ownership limits if any investor is foreign (logistics sector rules have changed recently). | [TO VERIFY] | Legal |
| L12 | App stores | Google Play policies: data safety form, location permission declarations, financial features. | [CONFIRMED] policy existence; details checked at submission | Mobile lead |
| L13 | Passenger cars and SUVs carrying goods for hire (Q-17) | Whether privately registered cars/SUVs may carry third-party goods for payment; plate/code class, insurance cover for commercial goods carriage. Until answered, SEDAN and SUV_WAGON are inactive in production (D-17). | [TO VERIFY] | Legal |
| L14 | Motorcycle couriers (Q-18) | Rules on commercial use of motorcycles in Addis Ababa (including any restrictions on motorcycle operation in the city), licence class, insurance. Until answered, MOTORCYCLE is inactive in production (D-17). | [TO VERIFY] | Legal |

**Launch gate:** L1–L5, L7, L8, L11 must be resolved (written legal opinion) before pilot (DOC-21 Phase 8). L13 and L14 gate only the activation of the affected vehicle categories, not the pilot.

## 12. Secrets, infrastructure & access management
- Secrets in Vault or provider secret manager → synced to Kubernetes via External Secrets; never in Git, images or CI logs (secret scanning gate: gitleaks).
- Separate credentials per environment; rotation: DB 90 days, provider keys annually/on staff change, JWT keys 90 days.
- Kubernetes: RBAC, namespaces per env, NetworkPolicies (default deny; DB reachable only from app pods), Pod Security "restricted", non-root containers, read-only root FS, resource limits, image scanning (Trivy), signed images (cosign) and admission verification.
- Production access: SSO + MFA for cloud/cluster consoles; bastion/VPN; break-glass accounts sealed and audited; no shared accounts.

## 13. Logging, audit & monitoring
- Security events logged: logins (success/failure), OTP sends/failures, token reuse detection, permission denials, admin actions, payment state changes, webhook signature failures, file scan results.
- Audit log: append-only, hash-chained (`audit_logs.row_hash`), daily anchor hash exported to WORM storage; retention ≥ 5 years [ASSUMPTION — legal].
- PII never logged in plain text (phone masked, no OTPs, no tokens).
- Alerts: brute-force patterns, spikes in OTP sends, mass data export, admin logins from new country/IP, webhook signature failures.

## 14. Vulnerability management
| Activity | Frequency |
|---|---|
| SAST (Semgrep, Bandit, ESLint security rules, dart analyze) | Every PR |
| SCA / dependency scanning (pip-audit, npm audit, osv-scanner) | Every PR + daily |
| Container scanning (Trivy) | Every build + daily on running images |
| DAST (OWASP ZAP baseline against staging) | Nightly; full scan before release |
| Mobile security testing (MobSF + manual MASVS L1 checklist) | Each release candidate |
| External penetration test (API, admin, apps) | Before pilot launch; annually; after major changes |
| Patch SLAs | Critical 72 h, High 7 d, Medium 30 d, Low 90 d |

## 15. Incident response
Phases: Prepare → Detect & triage → Contain → Eradicate → Recover → Post-incident review.
| Severity | Example | Response |
|---|---|---|
| SEV-1 | Data breach, payment fraud in progress, production down | Incident commander within 15 min; exec + legal notified; containment first |
| SEV-2 | Partial outage, suspected account takeover wave | Response within 30 min |
| SEV-3 | Single-user security issue | Next business day |
Playbooks: credential leak, admin account compromise, payment webhook abuse, data exfiltration, ransomware/DR invocation, SMS pumping. Breach notification to regulator/data subjects per PDPP timelines (L1 — confirm with counsel). Evidence preservation (logs immutable, snapshots). Post-mortem within 5 business days, blameless, actions tracked.

## 16. Backup security
Encrypted backups with keys in a separate trust domain; backup repository credentials write-only from production (no delete); immutable retention (object lock) for 35 days; restore tests in isolated staging with access controls equal to production; backup access audited.

## 17. Security acceptance criteria
1. ASVS L2 checklist completed with evidence for API/admin; MASVS L1 for apps.
2. Penetration test: no open critical/high findings; mediums with accepted plan.
3. All secrets in secret manager; gitleaks clean history.
4. RBAC matrix tests: 100 % of admin endpoints covered by allow/deny tests.
5. DPIA approved; legal launch gate (§11) closed.
