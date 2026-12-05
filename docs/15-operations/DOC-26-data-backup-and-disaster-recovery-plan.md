# DOC-26 — Data Backup and Disaster Recovery Plan

| Field | Value |
|---|---|
| Document ID | DOC-26 |
| Version | 1.1.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Cloud & DevOps Engineer |
| Targets | RPO ≤ 5 min (DB), RTO ≤ 4 h (full production) — NFR-DR-01/02 |

## 1. Scope
PostgreSQL (system of record), object storage (documents/photos/receipts), Redis (reconstructable), configuration (Git), secrets (Vault/secret manager), monitoring data (best-effort).

## 2. Backup policy
| Data | Method | Frequency | Retention | Location | Encryption |
|---|---|---|---|---|---|
| PostgreSQL | pgBackRest full | Daily 01:00 EAT | 35 daily + 12 monthly | Secondary site repository (+ optional offline copy weekly) | AES-256, key separate |
| PostgreSQL WAL | Continuous archiving | Continuous (archive_timeout 60 s) | 35 days | Secondary site | AES-256 |
| PostgreSQL logical dump | `pg_dump` of critical schemas (ledger, trips) | Weekly | 12 weeks | Secondary site | AES-256 |
| Object storage | Versioning + replication | Continuous versioning; replication daily | Versions 90 days; replica mirrors retention rules | Secondary bucket/site | SSE |
| Redis | RDB snapshot | Hourly | 48 h | Local volume | Disk encryption |
| Kubernetes manifests, Helm values, IaC | Git (GitOps) | Every change | Forever | Git hosting + mirror | — |
| Secrets | Vault snapshots / provider backup | Daily | 30 days | Secondary site, restricted | Encrypted |
| Audit hash anchors | Export to WORM storage | Daily | ≥ 5 years | Secondary site object lock | — |
All backup sites must remain inside Ethiopia unless legal approval (D-03, DOC-18 L1).

## 3. Backup monitoring
Alerts on: failed backup job, WAL archive lag > 5 min, repository capacity > 80 %, replication failure of object storage. Weekly report of backup status to DevOps lead.

## 4. Restore testing
| Test | Frequency | Success criteria |
|---|---|---|
| Automated restore of latest full + WAL to staging-restore cluster; integrity checks (row counts, ledger invariants, `pg_amcheck`) | Monthly | Restore completes < 2 h; invariants pass |
| Point-in-time recovery to a random timestamp | Quarterly | Data matches expected snapshot |
| Object storage restore of random sample (100 files) | Quarterly | Checksums match |
| Full DR drill (rebuild production in DR capacity, switch DNS) | Twice per year | RTO ≤ 4 h achieved |

## 5. Disaster scenarios and procedures
| Scenario | Impact | Procedure | Target |
|---|---|---|---|
| D1 Pod/node failure | Partial | Kubernetes reschedules; HPA | Automatic, minutes |
| D2 PostgreSQL primary failure | Writes down | Promote replica (Patroni automatic or manual runbook), repoint services, rebuild new replica | ≤ 15 min |
| D3 Redis failure | Live positions/presence lost temporarily | Sentinel failover; drivers re-publish positions within seconds; rebuild caches | ≤ 5 min |
| D4 Data corruption / bad migration / accidental deletion | Integrity | Stop writes (maintenance mode), PITR to new cluster before the event, validate, switch, reconcile post-event transactions from logs/provider reports | ≤ 4 h |
| D5 Primary site total loss | Full outage | Declare disaster → provision DR cluster from IaC → restore DB from backups + WAL → restore object storage replica → deploy from registry → switch DNS (TTL 60 s) → validate → communicate | RTO ≤ 4 h, RPO ≤ 5 min |
| D6 Ransomware / compromise | Full | Isolate, invoke incident response (DOC-18 §15), restore from immutable backups into clean environment, rotate all secrets | Case-by-case |
| D7 Provider outage (payments/SMS/maps) | Degraded | Fallbacks per DOC-17; status banner | Immediate |

## 6. DR roles
Incident commander (on-call lead), DB lead, platform lead, communications (Ops Manager — customer/driver messaging in en/am), business approver (Sponsor) for declaring disaster.

## 7. Business continuity during outage
- Apps show maintenance banner from status endpoint (served from separate static host).
- Driver app keeps offline actions; drivers instructed via SMS on active trips.
- Support hotline message updated.
- After recovery: reconcile payments with provider reports, replay outbox, verify active trips with drivers.

## 8. Plan maintenance
Reviewed after each drill, incident, or architecture change; at least twice per year.
