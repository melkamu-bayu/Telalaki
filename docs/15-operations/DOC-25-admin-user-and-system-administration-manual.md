# DOC-25 — Admin User and System Administration Manual

| Field | Value |
|---|---|
| Document ID | DOC-25 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — screenshots to be added after UI freeze |
| Owner | Technical Documentation Specialist / Operations Lead |
| Audience | All Telalaki admin roles; Part B for Super Admins and DevOps |

## Part A — Admin user manual

### 1. Access and security
- Accounts are created by a Super Admin (invitation email). Set a strong password (≥ 12 characters) and enrol an authenticator app (TOTP). Store recovery codes safely.
- Never share accounts. Sessions end after 30 minutes of inactivity.
- Every action you take is recorded in the audit log with your name, time and reason.
- Personal data must be used only for the task at hand; do not copy customer or driver data outside the portal.

### 2. Navigation
Sidebar sections appear according to your role (DOC-18 §4). Use global search for trip references (TL-…), phone numbers, plates and ticket numbers (TK-…).

### 3. Dashboard & live operations (Ops Manager, Dispatcher)
- Review the alert panel continuously: stuck trips, SOS, GPS lost, payment failures.
- Live map: click a driver or trip for quick actions. Colours: green idle, amber offered, blue on trip.

### 4. Driver verification (Verification Officer)
1. Open **Drivers → Applications** (oldest first; SLA timer shown).
2. For each document: check readability, name consistency across documents, validity dates, licence class vs vehicle category, photo matches selfie.
3. Confirm extracted fields (document number, expiry).
4. Approve or reject each item with a reason code; add a helpful note in plain language (the driver sees it).
5. Review the vehicle (plate vs libre, photos required for its class, category, capacity, **declared cargo space against the cargo-space photos** — correct it if needed, insurance and inspection validity).
6. When all mandatory items are approved, click **Approve driver**. Use **Request changes** for fixable issues and **Reject** only for ineligible or fraudulent applications.
7. Check the duplicates panel for re-used IDs, plates or phones.

### 5. Customer and driver account actions (Ops Manager)
- **Suspend:** choose temporary (end date) or indefinite, enter reason. A driver on an active trip must finish or be reassigned first.
- **Reactivate:** confirm the issue is resolved; enter reason.
- **Deactivate (drivers):** permanent — only for serious violations after investigation.

### 6. Trip interventions (Dispatcher)
| Situation | Action |
|---|---|
| Trip searching too long | Use **Assign** to pick a nearby eligible driver after calling them |
| Driver unresponsive (> 10 min) | Call; if unreachable, **Reassign** with reason |
| Receiver has no code | Verify by calling the customer; use **POD override** with evidence |
| Delivery failed | Follow DOC-15 §15 options; record agreement in the ticket |
| Customer requests cancellation by phone | Cancel on behalf with correct fee rules; note the call |

### 7. Support desk (Support Agent)
- Work tickets by SLA (URGENT first). Use canned responses in the customer's language.
- Link tickets to trips; review timeline, GPS replay, photos and POD before deciding.
- Money outcomes (refund, fee waiver, adjustment) are requested by you and approved by Finance.
- Close with a resolution code; the user can reopen within 3 days.

### 8. Finance (Finance Officer)
- **Daily:** payment failures list; provider clearing reconciliation; refund approvals.
- **Cash reconciliation:** review drivers below warning limit; record follow-ups.
- **Adjustments:** create (maker) with reason and linked trip/ticket; another Finance Officer approves (checker).
- **Weekly payouts:** Monday — review generated batch, check held amounts and anomalies (very large balances, new payout accounts), approve (different user), execute, handle failures.
- **Reports:** export daily settlement and revenue reports for accounting.

### 9. Pricing and promotions (Ops Manager = maker, Finance = checker)
1. Create a draft rule set from the active version.
2. Edit parameters (per vehicle category, per service type, fee catalogue); use the **Simulator** to compare typical deliveries per service type (envelope by motorcycle, shopping by car, furniture by pickup).
   - Prices marked **PLACEHOLDER** are examples only. They cannot be published in production. Marking a rule set approved requires the Owner's written price approval and is done by Finance (checker).
3. Submit; the checker reviews the diff and publishes now or schedules.
4. Promotions: set clear limits (total, per user, dates, categories); monitor usage.

### 10. Configuration (Super Admin / Ops Manager)
Categories (bilingual names), notification templates (always preview both languages and test-send), service areas (draw carefully; check active trips before deactivating), system settings (within allowed ranges, always with reason).

### 11. Reports (Analyst, managers)
Select report, period, city/category filters; export for offline analysis. Figures are refreshed hourly (daily metrics finalised at 02:00 EAT).

## Part B — System administration manual

### 12. Admin account administration (Super Admin)
- Invite users with the minimum role required; city-scope roles where applicable.
- Quarterly access review: remove unused accounts; confirm role assignments with managers.
- Offboarding: deactivate the same day; revoke sessions.
- MFA reset: only after identity verification by a second manager; recorded in audit.

### 13. Roles and permissions
Default roles and permissions: DOC-18 §4. Custom roles may be created by combining permissions; system roles cannot be edited. Avoid granting both maker and checker permissions to the same person except Super Admin (who should not routinely perform finance approvals).

### 14. Platform settings reference
DOC-13 §11 lists all keys, defaults and ranges. Changes take effect within 60 seconds (cache invalidation).

### 15. Integration administration
- Integrations status page shows health; credentials are changed only by DevOps via the secret manager (never in the portal).
- Switching payment or SMS provider (e.g., failover) is controlled by settings `payments.primary_provider` / `sms.primary_provider` (DOC-13 §11).

### 16. Technical administration (DevOps)
- Deployments, rollbacks: DOC-20 §9–§11.
- Backups & restore: DOC-26.
- Monitoring & runbooks: DOC-23 §4.
- Data fixes: only via reviewed scripts in the "data-fix" pipeline; never manual SQL on production.
- Log access: Grafana/Loki with role-based access; PII masked.

### 17. Audit
Use **Audit log** to investigate who changed what. The hash-chain indicator must show "Verified"; any break is a security incident (DOC-18 §15).
