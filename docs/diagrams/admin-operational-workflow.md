# Diagram — Admin Operational Workflow

Version 1.0.0 · 2026-12-05 · Owner: Operations / UI/UX · Related: DOC-13, DOC-23, DOC-25

## Daily operations loop
```mermaid
flowchart TB
    START([Shift start]) --> DASH[Dashboard: KPIs + alerts]
    DASH --> Q1{Alerts?}
    Q1 -- stuck trip / SOS / GPS lost --> TRIP[Trip detail → call driver/customer → reassign / cancel / escalate]
    Q1 -- payment failures --> FIN[Finance queue → verify with provider → resolve]
    Q1 -- none --> QUEUES
    TRIP --> QUEUES
    FIN --> QUEUES
    QUEUES[Work queues] --> DV[Driver applications ≤48 h SLA]
    QUEUES --> SUP[Support tickets by SLA]
    QUEUES --> INC[Incidents]
    DV --> DVR{Documents valid?}
    DVR -- yes --> APP[Approve driver & vehicle]
    DVR -- no --> CHG[Request changes with reason codes]
    SUP --> RES[Resolve / escalate / refund request]
    RES --> MC{Money action?}
    MC -- yes --> CHK[Finance checker approves]
    MC -- no --> CLOSE[Resolve ticket]
    CHK --> CLOSE
    INC --> INV[Investigate evidence & GPS] --> OUT[Outcome + driver action + compensation]
    CLOSE --> END([Shift handover note])
    OUT --> END
    APP --> END
```

## Weekly finance cycle
```mermaid
flowchart LR
    A[Mon 06:00 payout batch drafted] --> B[Finance maker review: holds, anomalies]
    B --> C[Checker approval]
    C --> D[Execute payouts]
    D --> E[Handle failures]
    E --> F[Provider settlement reconciliation]
    F --> G[Cash commission follow-up for negative wallets]
    G --> H[Weekly revenue report to management]
```

## Role responsibilities (RACI excerpt)
| Activity | Super Admin | Ops Manager | Verification Officer | Dispatcher | Support Agent | Finance Officer | Analyst |
|---|---|---|---|---|---|---|---|
| Approve drivers | I | A | R | – | – | – | – |
| Live monitoring & reassignment | I | A | – | R | C | – | – |
| Tickets & complaints | I | A | – | C | R | C | – |
| Refunds | I | C | – | – | R (request) | A/R (approve) | – |
| Pricing changes | A | R (maker) | – | – | – | C (checker) | C |
| Payout batches | I | I | – | – | – | A/R | – |
| Reports | I | C | – | – | – | C | R |
| Admin users & roles | A/R | C | – | – | – | – | – |
