# Test Plan — Admin Web Portal

| Field | Value |
|---|---|
| Document ID | TP-ADM |
| Version | 1.2.0 · 2026-12-05 |
| Owner | QA Engineer |
| Scope | DOC-13 screens AS-01…AS-37; FR-ADM; RBAC |
| Environment | Staging; Chrome, Edge, Firefox, Safari (latest 2) |

Status for all cases: **Not run**.

| ID | Scenario | Preconditions | Steps | Expected results | Priority | Req |
|---|---|---|---|---|---|---|
| TC-ADM-001 | Login with MFA | Admin with TOTP enrolled | Email+password → TOTP | Dashboard; session cookie httpOnly/Secure/SameSite=Strict | P1 | FR-AUTH-06 |
| TC-ADM-002 | Wrong password lockout | — | 5 wrong passwords | Account locked 15 min; audit entries | P1 | FR-AUTH-06 |
| TC-ADM-003 | MFA enrolment on invite | Invite email | Set password, scan QR, verify | Recovery codes shown once; MFA enabled | P1 | FR-AUTH-06 |
| TC-ADM-004 | Idle timeout | Logged in | Idle 30 min | Warning at 25; logout at 30 | P2 | FR-AUTH-06 |
| TC-ADM-005 | RBAC — menu & API | Support Agent role | Open Pricing URL; call pricing API | Menu hidden; page 403; API 403; audit of denial | P1 | DOC-18 §4 |
| TC-ADM-006 | Dashboard KPIs accuracy | Seeded data with known counts | Open dashboard (7 d) | KPIs equal SQL reference queries | P1 | FR-ADM-DSH-01 |
| TC-ADM-007 | Live map | 50 simulated online drivers, 10 trips | Open live map | Drivers & trips displayed; updates ≤ 2 s; filters work | P1 | FR-ADM-DSH-02 |
| TC-ADM-008 | Stuck trip alert | Trip LOADING > 90 min | Wait for job | Alert appears; link opens trip | P2 | FR-ADM-DSH-02, FR-SYS-07 |
| TC-ADM-009 | Customer search & masking | — | Search by partial phone | Results with masked phone; full number on detail | P2 | FR-ADM-CUS-01 |
| TC-ADM-010 | Suspend customer | customers.suspend | Suspend with reason | Status SUSPENDED; customer notified; audit with reason | P1 | FR-ADM-CUS-02 |
| TC-ADM-011 | Driver document review | Pending application | Approve ID, reject licence (BLURRY_IMAGE) | Statuses saved; driver sees reason | P1 | FR-ADM-DRV-01 |
| TC-ADM-012 | Approve driver guard | One mandatory doc pending | Click Approve | Disabled/blocked with message | P1 | FR-ADM-DRV-02 |
| TC-ADM-013 | Approve driver | All approved | Approve | ACTIVE; notifications sent; audit | P1 | FR-ADM-DRV-02 |
| TC-ADM-014 | Suspend driver with active trip | Driver on trip | Suspend | Blocked until trip completed/reassigned | P1 | FR-ADM-DRV-03 |
| TC-ADM-015 | Temporary suspension auto-reactivation | Suspended until T | Pass T | Driver ACTIVE automatically; notified | P2 | FR-ADM-DRV-03 |
| TC-ADM-016 | Vehicle approve/reject | Pending vehicle | Reject with MISMATCH | Driver sees reason; vehicle REJECTED | P1 | FR-ADM-VEH-01 |
| TC-ADM-017 | Trip detail completeness | Completed trip | Open detail tabs | Timeline, GPS replay, offers, photos, POD, ledger, audit present | P1 | FR-ADM-TRP-01 |
| TC-ADM-018 | Manual assign | Trip SEARCHING | Assign driver X with reason | Trip DRIVER_ASSIGNED to X; driver notified; audit | P1 | FR-ADM-TRP-02 |
| TC-ADM-019 | Reassign | Trip DRIVER_ASSIGNED | Reassign to Y | Old assignment ended REASSIGNED; Y assigned; X freed | P1 | FR-ADM-TRP-02 |
| TC-ADM-020 | Admin cancel with fee override | Trip ARRIVED_AT_PICKUP | Cancel with fee 0 | Trip CANCELLED; no fee; audit reason | P2 | FR-ADM-TRP-03 |
| TC-ADM-021 | POD override | Receiver lost code | Override with evidence | DELIVERED with method ADMIN_OVERRIDE | P1 | FR-ADM-TRP-04 |
| TC-ADM-022 | Price rule draft → publish (maker-checker) | Ops Manager + Finance | OM edits per-km & submits; OM tries publish; Finance publishes | OM blocked; Finance publish succeeds; new version active; old quotes unaffected | P1 | FR-ADM-PRC-01 |
| TC-ADM-023 | Price validation ranges | Draft | Enter negative base fare | Validation error | P2 | FR-ADM-PRC-01 |
| TC-ADM-024 | Simulator equals app quote | Same inputs | Simulate vs app quote | Identical breakdown | P1 | FR-ADM-PRC-06, FR-SYS-02 |
| TC-ADM-025 | Service area polygon | — | Draw polygon, activate | Booking inside allowed, outside rejected | P1 | FR-ADM-PRC-05 |
| TC-ADM-026 | Promotion limits | Promo total limit 2 | Three customers redeem | Third rejected | P2 | FR-ADM-PRC-04 |
| TC-ADM-027 | Refund below threshold | Digital payment | Finance refunds 500 ETB | Refund processed; ledger; customer notified | P1 | FR-ADM-FIN-02 |
| TC-ADM-028 | Refund above threshold needs checker | — | Requester tries to approve own 3,000 ETB refund | Blocked; second Finance approves | P1 | FR-ADM-FIN-02 |
| TC-ADM-029 | Cash reconciliation | Drivers with cash trips | Open report | Balances equal ledger sums; export works | P1 | FR-ADM-FIN-03 |
| TC-ADM-030 | Payout batch lifecycle | Wallets ≥ min | Generate → approve (other admin) → execute; simulate one failure | Successful payouts confirmed; failed reversed to wallet; notifications | P1 | FR-ADM-FIN-04 |
| TC-ADM-031 | Financial report export | — | Export daily settlement XLSX | File generated async; totals match ledger | P2 | FR-ADM-FIN-05 |
| TC-ADM-032 | Admin user & role management | Super Admin | Create role with custom permissions; assign | New admin limited accordingly | P1 | FR-ADM-CFG-01 |
| TC-ADM-033 | Categories bilingual | — | Edit cargo category am name | Apps show new name after cache refresh | P2 | FR-ADM-CFG-03 |
| TC-ADM-034 | Notification template preview & test | — | Edit am SMS template; preview; test-send | Variables rendered; SMS received; version incremented | P2 | FR-ADM-CFG-04, FR-SYS-06 |
| TC-ADM-035 | System setting range | config.settings | Set offer timeout 5 s | Rejected (min 10) | P2 | FR-ADM-CFG-05 |
| TC-ADM-036 | Reports correctness | Seeded data | Open each report | Values equal reference queries | P2 | FR-ADM-RPT-01 |
| TC-ADM-037 | Ticket SLA & workflow | New URGENT ticket | Assign, reply, resolve | SLA timer; statuses per DOC-15 §17; user sees replies | P1 | FR-ADM-SUP-01 |
| TC-ADM-038 | Incident with payout hold | Delivered trip | Create incident | Related driver earning held from payout until closed | P1 | FR-ADM-SUP-02 |
| TC-ADM-039 | Audit immutability | — | Attempt DB UPDATE on audit_logs as app role | Permission denied; hash chain verifies | P1 | FR-ADM-AUD-01, FR-SYS-09 |
| TC-ADM-040 | Accessibility | — | axe scan all main pages; keyboard-only flow | Zero serious violations; all actions reachable | P2 | NFR-ACC-01 |
| TC-ADM-041 | Admin password reset | Admin forgot password | Request reset; use link within 30 min; then reuse link | Password set; MFA still required; reused/expired link rejected | P2 | FR-AUTH-07 |
| TC-ADM-042 | Driver performance KPIs & flags | Driver with known trip outcomes | Open performance tab | Acceptance, cancellation, rating, on-time values correct; threshold flags shown | P2 | FR-ADM-DRV-04 |
| TC-ADM-043 | Commission & cancellation rule change | Maker + checker | Change commission 15 %→12 % effective tomorrow; change C2 fee | Applied only to trips quoted after effective time; checker ≠ maker | P1 | FR-ADM-PRC-02, FR-ADM-PRC-03 |
| TC-ADM-044 | Payments list & re-verify | Pending payment | Filter; open detail; Re-verify | Attempts listed (redacted); status refreshed from provider | P2 | FR-ADM-FIN-01 |
| TC-ADM-045 | Vehicle category management | config.catalog | Add category with bilingual names, capacity | Appears in apps; matching uses new capacity | P2 | FR-ADM-CFG-02 |
| TC-ADM-046 | Integrations status page | config.settings | Open page | Health and mode shown; no secret values exposed in UI or API response | P2 | FR-ADM-CFG-06 |
| TC-ADM-047 | Service types | config.catalog | Edit EXPRESS presets; deactivate BUSINESS for the city | Apps show changes after cache refresh; audit entries | P2 | FR-ADM-CFG-07 |
| TC-ADM-048 | Fit matrix | config.catalog | Disallow GROCERIES on MOTORCYCLE with reason | New quotes mark MOTORCYCLE `CATEGORY_NOT_ALLOWED` for groceries; audit entry | P1 | FR-ADM-CFG-08 |
| TC-ADM-049 | Approved-fee catalogue | pricing.edit + other admin with pricing.approve | Add fee item to draft rule set; publish | Fee appears as a named line in quotes and receipts only after publish; maker ≠ checker | P2 | FR-ADM-PRC-07 |
| TC-ADM-050 | Placeholder guard | Production-mode test environment | Try to publish a placeholder rule set; mark a set approved without reason | Publish refused `PRICING_NOT_APPROVED`; approval requires reason and different checker; banner shown while placeholder active | P1 | FR-SYS-17, FR-ADM-PRC-01 |
| TC-ADM-051 | Manual assign respects fit | FURNITURE trip SEARCHING; motorcycle and pickup drivers nearby | Open assign dialog; try motorcycle; assign pickup with override of F5 | Motorcycle cannot be assigned (F1); F5 override needs reason, audited and flagged | P1 | FR-ADM-TRP-02, FR-SYS-16 |
