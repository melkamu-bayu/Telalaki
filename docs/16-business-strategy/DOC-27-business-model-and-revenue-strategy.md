# DOC-27 — Business Model and Revenue Strategy

| Field | Value |
|---|---|
| Document ID | DOC-27 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — commission 15 % approved (D-09); all prices and fare-based figures are [PLACEHOLDER — NOT FOR PRODUCTION] (D-16) |
| Owner | Product Manager / Finance |

> **v1.2.0:** The commission rate (15 %) and service fee (0) are approved (D-09). All fares, fees and unit-economics figures are **[PLACEHOLDER — NOT FOR PRODUCTION]** (D-16) until the Owner approves pilot prices from the market survey (Q-19, ACT-06).

## 1. Business model canvas (summary)
| Block | Content |
|---|---|
| Customer segments | (1) Individuals sending documents, parcels and personal goods; (2) supermarkets, grocery and retail shops delivering to customers; (3) furniture and appliance stores; (4) hotels, offices and other businesses (B2B); (5) households moving selected items; later (6) corporates with invoicing |
| Value proposition | The right vehicle for any goods, from a document on a motorcycle to a sofa on a pickup; verified drivers, upfront prices, tracking, proof of delivery, digital receipts; order references for businesses |
| Driver value proposition | More jobs for many vehicle types (including ordinary passenger cars and motorcycles), only jobs the vehicle can carry, less idle time, transparent commission, quick payouts, no broker fees |
| Channels | Android app, word of mouth, driver referral, vehicle-park activation teams, social media (Telegram, TikTok, Facebook), partnerships with supermarkets, shops, furniture stores and hotels |
| Customer relationships | Self-service app, phone/in-app support, ratings |
| Revenue streams | Commission on fare; service fee per booking; (later) merchant plans, subscriptions for drivers, corporate account fees, insurance commissions, advertising |
| Key resources | Platform, driver network, brand, operations team |
| Key activities | Driver acquisition & verification, marketplace balancing, support, payments |
| Key partners | Payment providers, SMS provider, Google Maps, insurers (later), driver associations |
| Cost structure | Staff, hosting, maps API, SMS, payment fees, marketing/incentives, support |

## 2. Revenue streams
| Stream | Mechanism | MVP | Baseline |
|---|---|---|---|
| Commission | % of fare (before promo), deducted from driver earning | Yes | 15 % |
| Booking service fee | Fixed fee added to customer total | Configurable, default off | 0 ETB |
| Cancellation fee share | Commission applied to cancellation fees paid to drivers | Yes | same % |
| Driver subscription (alternative to commission) | Weekly fee for reduced commission | No (R3) | — |
| Corporate accounts | Monthly invoicing, premium support | No (R3) | — |

## 3. Unit economics model (illustrative)
Per completed trip, pickup furniture delivery, 12 km, fare 1,000 ETB **[PLACEHOLDER — NOT FOR PRODUCTION]**. Express (motorcycle/sedan) jobs have far lower fares, so per-job SMS, maps and payment costs weigh more; the finance team must model both job types before approving pilot prices:
| Line | ETB |
|---|---|
| Fare (GMV) | 1,000.00 |
| Commission 15 % | 150.00 |
| Payment fee (digital trips only, rate per Chapa contract — unknown, Q-06; model 2 %) | −20.00 |
| Maps API cost per trip (quote + tracking display; verify with Google pricing) | −X |
| SMS (OTP amortised + 2 receiver SMS) | −Y |
| Promo cost (if any) | −Z |
| **Contribution** | 150 − 20 − X − Y − Z |

The finance team must populate X, Y, Z from contracted prices before approving the commission rate.

## 4. Pricing strategy
- **Upfront, rule-based pricing** (DOC-16) — transparency is a key differentiator against negotiated pricing.
- Price parameters set from a **market survey** of current prices per vehicle category, service type and distance band, including courier and shop-delivery prices (ACT-06). Until the Owner approves them, all prices are placeholders and are blocked in production (D-16).
- **No surge pricing at MVP** (trust). Supply-demand multipliers may be introduced later with a visible indicator.

## 5. Go-to-market (pilot)
1. **Supply first:** onboard 150–300 verified drivers across the pilot vehicle categories (D-17) before customer marketing; on-site onboarding desks at vehicle parks, and recruitment of car and motorcycle owners (subject to Q-17/Q-18).
2. **Demand seeding:** target trading hubs (e.g. Merkato, Piassa), supermarkets, furniture and appliance stores, hotels and offices; first-trip promo; referrals.
3. **Driver incentives:** reduced commission during first weeks [BASELINE], guaranteed minimum for online hours (optional — requires budget approval).
4. **Pilot success gates:** match rate ≥ 80 %, completion ≥ 90 %, rating ≥ 4.5, < 3 complaints per 100 trips.

## 6. Competitive positioning
Ethiopia has passenger ride-hailing services and some delivery/logistics apps. A competitor scan (current players, their vehicle categories, prices and commission) is a Phase 1 task — **no competitor facts are asserted here** to avoid fabrication.

## 7. Expansion strategy
Vehicle expansion: activate small and medium trucks by configuration when supply and demand justify, then large commercial vehicles. Geographic expansion follows: Addis Ababa → regional cities (e.g., Adama, Hawassa, Bahir Dar, Dire Dawa, Mekelle) → intercity → other African markets. The architecture supports this through data-driven `countries/cities/service_areas`, currency per country, language packs and pluggable payment providers (ADR-009).

## 8. Financial risks
See DOC-22 (R-BUS-xx): low driver supply, price war, cash commission leakage, payment fees, regulatory change.
