# DOC-28 — MVP Scope and Future Enhancement Roadmap

| Field | Value |
|---|---|
| Document ID | DOC-28 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Product Manager |

## 1. MVP definition
The MVP is the smallest product that lets real customers and businesses in Addis Ababa book, track, receive and pay for the delivery of goods, from a document to furniture, by verified drivers whose vehicle fits the goods, and lets Telalaki operate, support and get paid — safely and legally.

## 2. MVP scope (launch-essential)
| Area | Included in MVP | Ref |
|---|---|---|
| Accounts | Phone OTP login (C, D); admin email + password + TOTP | FR-AUTH-01…07, 09, 10 |
| Booking | One pickup, one drop-off, on-demand; service type; one or more items with size presets & photos; suitable vehicle category; helpers for large goods; receiver; order reference; upfront quote | FR-CUS-01…11, 13…16, 31…33 |
| Vehicles (D-17) | Pilot: motorcycle (gate Q-18), sedan and SUV/wagon (gate Q-17), cargo three-wheeler, pickup. Small/medium trucks built and seeded inactive | FR-ADM-CFG-02, FR-DRV-03 |
| Fit & pricing | Fit rules F1–F7; extended fare formula; fee catalogue; placeholder-price guard | FR-SYS-02, 16, 17; FR-ADM-PRC-07; FR-ADM-CFG-07, 08 |
| Matching | Automatic sequential offers to drivers whose own vehicle fits the goods; optional category upgrade (off by default); admin manual assign | FR-SYS-01, FR-SYS-16, FR-ADM-TRP-02 |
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
| Promo codes | R1.1 (may move into MVP if capacity) | "S" priority (helpers moved into the MVP by D-17) |
| Truck categories (small, medium) active | R1.1 or later, by configuration | Built in MVP; activated when supply and demand justify |
| Merchant accounts (business profile, staff, locations, reports) | R1.2 | D-18 |
| Merchant portal and API integration | R2 | D-18 |
| Large commercial vehicles | R3+ | Future expansion |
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
    R1 Pilot MVP : Android C/D apps : Admin portal : Cash + Chapa : Addis Ababa : Motorcycle to pickup : Helpers
    R1.1 : Promo codes : Direct telebirr : Truck categories : Performance tuning
    R1.2 : Merchant accounts
    R2 : iOS apps : Scheduled bookings : Multi-stop : In-app chat : Merchant API : More languages
    R3 : Corporate accounts : Fleet owners : Cargo insurance : New Ethiopian cities
    R4 : Intercity freight : New African market
```

## 5. MVP exit criteria
Pilot KPIs (DOC-01 §4, DOC-27 §5) achieved for 4 consecutive weeks; no open P1/P2 defects; legal items closed; support SLA met ≥ 90 %.
