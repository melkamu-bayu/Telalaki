# DOC-28 — MVP Scope and Future Enhancement Roadmap

| Field | Value |
|---|---|
| Document ID | DOC-28 |
| Version | 1.1.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Product Manager |

## 1. MVP definition
The MVP is the smallest product that lets real customers in Addis Ababa book, track, receive and pay for goods transport by verified drivers, and lets Telalaki operate, support and get paid — safely and legally.

## 2. MVP scope (launch-essential)
| Area | Included in MVP | Ref |
|---|---|---|
| Accounts | Phone OTP login (C, D); admin email + password + TOTP | FR-AUTH-01…07, 09, 10 |
| Booking | One pickup, one drop-off, on-demand; cargo details & photos; vehicle category; receiver; upfront quote | FR-CUS-01…07, 09…11, 13…16 |
| Matching | Automatic sequential offers; admin manual assign | FR-SYS-01, FR-ADM-TRP-02 |
| Tracking | Live map in app; receiver SMS + public tracking page | FR-CUS-18, 29, 30 |
| Trip execution | Arrive, load, pickup photos, deliver with code + photo; offline queue | FR-DRV-09…16 |
| Payments | Cash; digital via Chapa after delivery; receipts | FR-CUS-21, 25; FR-SYS-05 |
| Driver money | Earnings, wallet, cash commission settlement, weekly payout | FR-DRV-17…19; FR-ADM-FIN-03, 04 |
| Ratings | Both directions | FR-CUS-23, FR-DRV-20 |
| Support | Tickets, incidents, SOS | FR-CUS-26, 27; FR-DRV-22; FR-ADM-SUP-01, 02 |
| Notifications | Push, SMS, inbox | FR-CUS-28, FR-SYS-06 |
| Admin | Dashboard, live map, customers, drivers, vehicles, trips, pricing, finance, config, reports, audit | FR-ADM-* (M) |
| Platform | Localization en/am, audit, rate limits, monitoring, backups | DOC-06, DOC-18, DOC-20 |

## 3. Explicitly deferred
| Feature | Target release | Reason |
|---|---|---|
| Helpers option, promo codes | R1.1 (may move into MVP if capacity) | "S" priority |
| Direct telebirr integration | R1.1 | Chapa covers telebirr at MVP; direct integration reduces fees |
| iOS apps | R2 | A-03 |
| Scheduled bookings | R2 | Requires reservation & driver commitment logic |
| Multi-stop trips | R2 | Pricing & POD complexity |
| In-app chat, masked calling | R2 | Provider availability (Q-15) |
| Fayda national-ID e-verification | R2 | Q-07 |
| Corporate accounts, invoicing, credit | R3 | A-09 |
| Fleet-owner portal | R3 | A-12 |
| Cargo insurance product | R3 | Q-05 |
| Intercity / long-haul, load bidding | R3+ | Different operating model |
| Dynamic (surge) pricing | R3+ | Trust priority |
| Driver subscriptions | R3+ | Business model test |
| Additional languages (Afaan Oromo, Tigrinya, Somali) | R2–R3 | Translation resources |
| New countries | R4 | Legal entity per market |

## 4. Enhancement roadmap
```mermaid
timeline
    title Telalaki release roadmap (indicative)
    R1 Pilot MVP : Android C/D apps : Admin portal : Cash + Chapa : Addis Ababa
    R1.1 : Helpers : Promo codes : Direct telebirr : Performance tuning
    R2 : iOS apps : Scheduled bookings : Multi-stop : In-app chat : More languages
    R3 : Corporate accounts : Fleet owners : Cargo insurance : New Ethiopian cities
    R4 : Intercity freight : New African market
```

## 5. MVP exit criteria
Pilot KPIs (DOC-01 §4, DOC-27 §5) achieved for 4 consecutive weeks; no open P1/P2 defects; legal items closed; support SLA met ≥ 90 %.
