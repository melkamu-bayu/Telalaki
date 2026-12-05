# Diagram — Component Architecture (C4 Level 2/3)

Version 1.0.0 · 2026-12-05 · Owner: Solution Architect · Related: DOC-07 §6–§8

## Containers and backend modules

```mermaid
flowchart TB
    subgraph Clients
        CA[Customer App]
        DA[Driver App]
        AWB[Admin Portal browser]
        PWB[Public tracking page]
    end

    subgraph Edge
        LB[Load balancer / NGINX Ingress<br/>TLS · WAF rules · rate limit]
    end

    AWB --> BFF[admin-web<br/>Next.js BFF]
    PWB --> PUB[public-web<br/>Next.js]
    CA --> LB
    DA --> LB
    BFF --> LB
    PUB --> LB

    subgraph Backend["Backend modular monolith (one codebase)"]
        direction TB
        API[api process<br/>REST /v1]
        RT[realtime process<br/>WebSocket /v1/ws]
        WK[worker process<br/>Celery queues]
        SC[scheduler process<br/>Celery Beat]

        subgraph Modules
            ID[identity]
            ADM[admin / RBAC]
            CUS[customers]
            DRV[drivers]
            FLT[fleet]
            CAT[catalog]
            PRC[pricing]
            PRM[promotions]
            BKG[bookings<br/>state machine]
            DSP[dispatch<br/>matching]
            TRK[tracking]
            PAY[payments]
            LED[ledger]
            RAT[ratings]
            SUP[support]
            NOT[notifications]
            MED[media]
            REP[reporting]
            AUD[audit]
        end
        API --- Modules
        RT --- TRK
        RT --- DSP
        WK --- Modules
        SC --> WK
    end

    LB --> API
    LB --> RT

    subgraph Data
        PG[(PostgreSQL 16 + PostGIS<br/>primary + replica)]
        RD[(Redis 7<br/>GEO · pub/sub · cache · broker)]
        S3[(Object storage)]
    end

    Modules --> PG
    API --> RD
    RT <--> RD
    WK <--> RD
    MED --> S3

    subgraph Adapters["Integration adapters (ports)"]
        MAPS[MapsProvider]
        PAYP[PaymentProvider<br/>Chapa · telebirr]
        SMSP[SmsProvider]
        PUSH[PushProvider FCM]
        MAIL[EmailProvider]
    end
    PRC --> MAPS
    PAY --> PAYP
    NOT --> SMSP
    NOT --> PUSH
    NOT --> MAIL
```

## Key interaction: booking to assignment

```mermaid
sequenceDiagram
    autonumber
    participant C as Customer App
    participant API as api
    participant PG as PostgreSQL
    participant W as worker (dispatch)
    participant R as Redis
    participant RT as realtime
    participant D as Driver App
    C->>API: POST /v1/quotes
    API->>API: pricing engine (Routes API distance)
    API-->>C: quote (expires 10 min)
    C->>API: POST /v1/trips (quote_id, Idempotency-Key)
    API->>PG: insert trip SEARCHING + outbox(trip.created)
    API-->>C: 201 trip
    W->>PG: read outbox → start matching
    W->>R: GEOSEARCH online drivers near pickup
    W->>PG: insert trip_offer (driver 1, expires 20 s)
    W->>R: PUBLISH driver:{id} offer.new
    R-->>RT: message
    RT-->>D: offer.new (WS) + FCM fallback
    D->>API: POST /v1/driver/offers/{id}/accept
    API->>PG: conditional update trip (SEARCHING→DRIVER_ASSIGNED, version)
    API->>R: PUBLISH trip:{id} status
    RT-->>C: trip.status DRIVER_ASSIGNED
```
