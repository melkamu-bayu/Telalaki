# DOC-23 — Operational Support and Maintenance Manual

| Field | Value |
|---|---|
| Document ID | DOC-23 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — contact list completed in Phase 8 |
| Owner | Operations Lead (business ops) & DevOps Engineer (technical ops) |

## Table of contents
1. Support model · 2. Business operations procedures · 3. Technical operations · 4. Monitoring & alert runbooks · 5. Maintenance schedule · 6. Change & release management · 7. Incident management · 8. Capacity management · 9. Contacts & escalation

## 1. Support model
| Tier | Who | Handles |
|---|---|---|
| L0 | Self-service (FAQ in apps, receipts, history) | Common questions |
| L1 | Support agents (phone + in-app tickets), en/am | Account, booking help, payment questions, complaints intake |
| L2 | Ops specialists / dispatchers / finance officers | Trip interventions, disputes, refunds, verification issues |
| L3 | Engineering on-call | Defects, outages, data fixes (via approved scripts only) |
Support hours (Q-09 resolved): 06:00–22:00 EAT daily for L1/L2 via in-app tickets and phone hotline; 24/7 on-call for P1 technical incidents and SOS escalation.

## 2. Business operations procedures
| Procedure | Steps (summary) | Reference |
|---|---|---|
| Driver verification | Work queue oldest-first; checklist; reason codes; 48 h SLA | DOC-25 §4, DOC-15 §2 |
| Live trip monitoring | Watch alerts; contact parties within 5 min for stuck trips; reassign if driver unresponsive 10 min | DOC-25 §6 |
| SOS handling | Call driver immediately; if no answer in 2 min call emergency contact; involve emergency services if needed; log | DOC-15 X17 |
| No-driver situations | Track unmet-demand areas; call nearby offline drivers (consent-based); feed into recruitment | DOC-15 X1 |
| Delivery failures | Contact customer ≤ 10 min; agree option; record in ticket | DOC-15 §15 |
| Complaints & disputes | SLA per priority; evidence review; resolution codes | DOC-15 §17 |
| Incidents | Severity triage; hold payout; investigation ≤ 5 business days | DOC-15 §18 |
| Cash reconciliation | Daily review of wallets below warning; weekly follow-up calls | DOC-25 §8 |
| Payouts | Monday batch review and approval by 12:00 EAT | DOC-25 §8 |
| Provider settlement reconciliation | Daily match of PROVIDER_CLEARING with provider reports | DOC-16 §11 |
| Document expiry | Weekly check of expiring list; proactive calls to top drivers | DOC-15 §20 |
| Data subject requests | Verify identity; export/delete via approved procedure within legal deadline | DOC-18 §10 |
| Law-enforcement requests | Forward to Legal; no disclosure without approval; log | DOC-18 L10 |

## 3. Technical operations
- **Access:** production via VPN/bastion + MFA; read-only DB access through replica with masked views; write fixes only via reviewed scripts executed by pipeline job ("data fix" runbook) with audit.
- **Configuration changes:** via Admin settings (audited) or GitOps PR for infra.
- **Secrets rotation:** schedule in DOC-18 §12; rotation runbook per provider.
- **Certificates:** auto-renewed; alert at 14 days.
- **Dependency updates:** Renovate weekly PRs; monthly patch release.

## 4. Monitoring & alert runbooks (excerpt)
| Alert | First checks | Actions |
|---|---|---|
| API 5xx rate > 2 % (5 min) | Recent deploy? Error tracker top issue; DB/Redis health | Roll back if deploy-related; scale; open incident if persists 10 min |
| p95 latency SLO burn | Slow queries (`pg_stat_statements`), CPU, external provider latency | Scale api; add index (via migration); enable circuit breaker |
| WS disconnect spike | Ingress/LB health, realtime pods, Redis pub/sub | Restart unhealthy pods; check Redis failover |
| Matching time p95 > 120 s | Online drivers count, dispatch queue latency | Scale dispatch worker; notify ops (supply issue vs technical) |
| Outbox backlog > 1,000 | Worker health, failing handler | Fix/skip poison message (with record), scale workers |
| Payment verification failures | Provider status page/API errors, credentials | Switch banner "pay cash"; contact provider; reconcile later |
| SMS failure ratio > 20 % | Provider DLRs, balance/credit | Fail over to secondary SMS provider; top up credit |
| DB replication lag > 30 s | Replica load, network | Move reports to primary off-peak or pause heavy exports |
| Disk > 80 % | Partition growth, logs | Extend volume; run retention jobs |
| Backup failed | pgBackRest logs, repository space | Re-run; fix; escalate if > 24 h without valid backup |

## 5. Maintenance schedule
| Task | Frequency |
|---|---|
| Review dashboards & error tracker | Daily |
| Partition creation & retention purge (automated) – verify | Weekly |
| Dependency & base-image updates | Weekly PRs, monthly release |
| Restore test | Monthly |
| Access review (admins, infra) | Quarterly |
| DR drill | Twice yearly |
| Penetration test | Annually + major changes |
| Pricing & settings review with business | Monthly |
| Fit-rule review (driver refusals for "goods do not fit", fill factor, fit matrix) | Monthly |
| Translation review of new strings | Each release |
| Capacity review | Monthly in year 1 |

## 6. Change & release management
Standard changes (config within ranges, template text) via Admin with audit; normal changes via release process (DOC-20 §9); emergency changes with post-facto review within 2 business days.

## 7. Incident management
Severity matrix and process: DOC-18 §15 (security) and below (operational).
| Sev | Definition | Response | Update cadence |
|---|---|---|---|
| P1 | Booking/tracking/payments unavailable for many users; data loss; security breach | 15 min, incident commander | Every 30 min to stakeholders; status banner |
| P2 | Major feature degraded; single provider down | 30 min | Every 60 min |
| P3 | Minor feature issue | Next business day | Daily |
| P4 | Cosmetic | Backlog | — |
Communication templates in en/am for customers/drivers (in-app banner, SMS for active trips). Post-incident review within 5 business days.

## 8. Capacity management
Track: online drivers peak, trips/day, location updates/s, WS connections, DB size growth, storage growth, SMS volume, Maps API usage vs budget. Scale triggers: sustained > 70 % of tested capacity → plan scale-up; update DOC-06 baseline.

## 9. Contacts & escalation (to be completed before pilot)
| Role | Name | Phone | Backup |
|---|---|---|---|
| Ops Manager | | | |
| Engineering on-call | rotation | | |
| DevOps lead | | | |
| Security lead | | | |
| Legal counsel | | | |
| Chapa merchant support | per contract | | |
| SMS provider support | per contract | | |
| Hosting provider NOC | per contract | | |
