# Diagram — Deployment Architecture

Version 1.1.0 · 2026-12-05 · Owner: DevOps Engineer · Related: DOC-20, DOC-26, ADR-008

Hosting is **provider-agnostic**. Default target (D-03): in-country data centre/cloud with a Kubernetes cluster (managed if offered, otherwise k3s on VMs). A secondary site/zone holds backups and the DR standby.

```mermaid
flowchart TB
    U[Users: apps & browsers] --> DNS[DNS<br/>api / ws / admin / track .telalaki.et]
    DNS --> LB[Public load balancer<br/>TLS termination optional]

    subgraph Primary["Primary site — Production (in-country)"]
        LB --> ING[NGINX Ingress Controller<br/>cert-manager · rate limits]
        subgraph K8s["Kubernetes cluster — namespace telalaki-prod"]
            ING --> APIP[api ×2-6<br/>HPA]
            ING --> RTP[realtime ×2-4]
            ING --> ADW[admin-web ×2]
            ING --> PBW[public-web ×2]
            WKP[worker ×2-6<br/>per queue]
            SCP[scheduler ×1]
            subgraph Obs["monitoring namespace"]
                PROM[Prometheus + Alertmanager]
                GRAF[Grafana]
                LOKI[Loki + Promtail]
                ERR[GlitchTip / Sentry]
            end
        end
        subgraph DataTier["Data tier (VMs or managed)"]
            PGP[(PostgreSQL primary<br/>PostGIS)]
            PGR[(PostgreSQL replica<br/>reports / failover)]
            RDS[(Redis primary + replica<br/>Sentinel)]
            MINIO[(Object storage<br/>MinIO cluster or provider S3)]
        end
        APIP --> PGP
        RTP --> RDS
        WKP --> PGP
        APIP --> RDS
        WKP --> RDS
        APIP --> MINIO
        PGP -->|streaming replication| PGR
    end

    subgraph Secondary["Secondary site — Backup & DR"]
        BK[(pgBackRest repository<br/>full + WAL)]
        OSR[(Object storage replica)]
        DRK[DR cluster capacity<br/>cold/warm standby]
    end

    PGP -->|WAL archive continuous| BK
    MINIO -->|daily replication| OSR

    subgraph CI["CI/CD"]
        GH[GitHub Actions] --> REG[Container registry]
        REG -->|Helm upgrade| K8s
    end

    subgraph ExtSvc["External SaaS"]
        GMP[Google Maps]
        CHP[Chapa]
        SMSX[SMS provider]
        FCMX[FCM]
    end
    APIP --> GMP
    WKP --> CHP
    WKP --> SMSX
    WKP --> FCMX
```

## Environments
| Environment | Footprint | Data |
|---|---|---|
| Development | Docker Compose on laptops (postgres+postgis, redis, minio, mailpit) | Seed data |
| Test (CI) | Ephemeral containers per pipeline | Fixtures |
| Staging | Small K8s namespace mirroring prod topology (1 replica each) | Anonymised/synthetic, sandbox providers |
| Production | As above | Live |
