# Diagram — System Context (C4 Level 1)

Version 1.0.0 · 2026-12-05 · Owner: Solution Architect · Source of truth for DOC-04/DOC-07

```mermaid
flowchart LR
    subgraph People
        C([Customer])
        R([Receiver<br/>no app])
        D([Driver])
        A([Admin staff<br/>7 roles])
    end

    subgraph Telalaki["Telalaki Platform"]
        CA[Customer App<br/>Flutter · Android/iOS]
        DA[Driver App<br/>Flutter · Android/iOS]
        AW[Admin Portal<br/>Next.js]
        PW[Public Web<br/>landing + tracking page]
        BE[(Backend Platform<br/>FastAPI · PostgreSQL/PostGIS · Redis)]
    end

    subgraph External["External systems"]
        GM[Google Maps Platform<br/>Places · Geocoding · Routes · Maps SDK]
        CH[Chapa<br/>payment gateway]
        TB[telebirr<br/>Phase 2 direct]
        SMS[SMS provider<br/>AfroMessage primary]
        FCM[Firebase Cloud Messaging]
        EM[Email provider]
        OS[(Object storage<br/>S3-compatible)]
        MON[Monitoring & error tracking]
    end

    C --> CA
    D --> DA
    A --> AW
    R -->|SMS link| PW
    CA <-->|HTTPS REST + WSS| BE
    DA <-->|HTTPS REST + WSS| BE
    AW <-->|HTTPS via BFF| BE
    PW -->|HTTPS| BE
    CA --> GM
    DA --> GM
    AW --> GM
    BE --> GM
    BE <-->|initialize / verify / webhooks / transfers| CH
    BE <-.->|Phase 2| TB
    BE --> SMS
    BE --> FCM
    BE --> EM
    BE <--> OS
    CA -->|pre-signed upload| OS
    DA -->|pre-signed upload| OS
    BE --> MON
    CA --> MON
    DA --> MON
    SMS -->|OTP, tracking link, delivery code| R
```
