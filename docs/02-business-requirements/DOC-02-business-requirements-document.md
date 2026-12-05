# DOC-02 — Business Requirements Document (BRD)

| Field | Value |
|---|---|
| Document ID | DOC-02 |
| Version | 1.1.0 |
| Date | 2026-12-05 |
| Status | Approved — development baseline |
| Owner | Business Analyst |
| Related | DOC-01, DOC-03, DOC-05, DOC-27, RTM |

## Table of contents
1. Introduction · 2. Business problem · 3. Business model summary · 4. Business actors · 5. Business requirements · 6. Business rules (summary) · 7. KPIs · 8. Gap analysis of the original brief · 9. Dependencies · 10. Acceptance

## 1. Introduction
This BRD captures **what the business needs** from Telalaki, independent of technology. Each business requirement (BR-xx) is traced to functional requirements (DOC-05) in the Requirements Traceability Matrix (`14-project-management/REQUIREMENTS-TRACEABILITY-MATRIX.md`).

## 2. Business problem
| Pain point | Affected party | Consequence |
|---|---|---|
| No reliable way to find a suitable vehicle quickly | Customers | Time lost at vehicle parks, overpaying brokers |
| Opaque, negotiated pricing | Customers, drivers | Distrust, disputes |
| No tracking or proof of delivery | Customers, receivers | Theft/damage risk, disputes |
| Idle time and empty return trips | Drivers | Lower income |
| Unknown driver identity / vehicle condition | Customers | Safety and trust issues |

## 3. Business model summary
Marketplace: customers pay a fare per trip; Telalaki retains a **commission** and optional service fee; the driver receives the remainder. Details in DOC-16 and DOC-27.

## 4. Business actors
| Actor | Description |
|---|---|
| Customer | Individual or business that books transport of goods. |
| Receiver | Person who receives goods at the drop-off (may be the customer). Not an app user; interacts by SMS (A-17). |
| Driver | Verified person who operates a registered vehicle and performs trips. |
| Vehicle owner | Owner of the vehicle (may be the driver) — recorded for verification (A-12). |
| Admin staff | Internal roles: Super Admin, Operations Manager, Driver Verification Officer, Dispatcher, Support Agent, Finance Officer, Analyst (see DOC-18 §4). |
| Payment provider | Chapa / telebirr / M-PESA (DOC-17). |

## 5. Business requirements
Priority: **M** = Must (MVP), **S** = Should (MVP if capacity), **C** = Could (post-MVP).

| ID | Requirement | Priority | Source |
|---|---|---|---|
| BR-01 | Customers shall be able to request transport of goods from a mobile app by specifying pickup, drop-off, cargo details and vehicle type. | M | [CONFIRMED] |
| BR-02 | The platform shall match each request with a nearby, available, verified driver whose vehicle suits the cargo. | M | [CONFIRMED] |
| BR-03 | Customers shall see an upfront price before confirming a booking. | M | [CONFIRMED] |
| BR-04 | Customers and admins shall track the driver and the trip in real time. | M | [CONFIRMED] |
| BR-05 | The platform shall accept cash and local digital payments. | M | [CONFIRMED] |
| BR-06 | Drivers and vehicles shall be verified and approved before they can receive jobs; expired documents shall suspend eligibility. | M | [CONFIRMED] |
| BR-07 | Pickup and delivery shall be evidenced digitally (photos, delivery code, timestamps, location). | M | [CONFIRMED] |
| BR-08 | Customers and drivers shall rate each other after each completed trip. | M | [CONFIRMED] |
| BR-09 | The platform shall calculate commission and driver earnings for each trip and pay drivers out. | M | [CONFIRMED] |
| BR-10 | Administrators shall manage customers, drivers, vehicles, trips, pricing, finances and configuration from a web portal. | M | [CONFIRMED] |
| BR-11 | Customers and drivers shall be able to raise complaints; staff shall manage disputes, incidents and lost/damaged cargo cases to resolution. | M | [CONFIRMED] |
| BR-12 | The business shall have daily/weekly/monthly/annual operational and financial reports. | M | [CONFIRMED] |
| BR-13 | Apps shall be available in English and Amharic and be extensible to further languages and countries. | M | [CONFIRMED] |
| BR-14 | The platform shall protect personal, location and payment data and comply with Ethiopian law. | M | [CONFIRMED] |
| BR-15 | Users shall receive timely notifications of trip and account events. | M | [CONFIRMED] |
| BR-16 | Cancellations shall follow a published policy, including fees and refunds where applicable. | M | [CONFIRMED] |
| BR-17 | The platform shall scale with growth in users, drivers and transactions and support future markets. | M | [CONFIRMED] |
| BR-18 | All administrative and financial actions shall be auditable. | M | [CONFIRMED] |
| BR-19 | Promotions/discounts shall be configurable. | S | [CONFIRMED] |
| BR-20 | Customers shall be able to book loading/unloading helpers. | S | [PROPOSED] (A-13) |
| BR-21 | Receivers who are not app users shall receive tracking link and delivery code by SMS. | M | [PROPOSED] (A-17) |
| BR-22 | Drivers with unsettled cash commission above a limit shall be blocked from going online until they settle. | M | [PROPOSED] (D-07) |
| BR-23 | Scheduled bookings, multi-stop trips, corporate accounts. | C | [PROPOSED] (DOC-28) |

## 6. Business rules (summary)
The detailed rules are in DOC-16 (pricing, commission, payments) and DOC-15 (workflows). Key rules:
1. A booking is accepted only within an active service area (polygon configured by Admin).
2. Only drivers in status `ACTIVE`, online, with a verified vehicle of a compatible category, with no blocking negative balance, and not on another trip, receive offers.
3. Upfront price is locked at booking except for the exceptions in DOC-16 §4.
4. Delivery is complete only after proof of delivery (D-11).
5. A customer with an unpaid completed trip cannot create another booking (D-06).
6. Commission rates and fares are versioned; each trip stores the exact price-rule version used.

## 7. Key performance indicators
| KPI | Definition |
|---|---|
| Requests | Bookings created per day |
| Match rate | Bookings reaching `DRIVER_ASSIGNED` ÷ bookings created |
| Time to match | Median seconds from creation to assignment |
| Completion rate | `COMPLETED` ÷ `DRIVER_ASSIGNED` |
| Cancellation rate | by customer / by driver / by system |
| GMV | Sum of final fares of completed trips |
| Net revenue | Commission + service fees − promo cost − refunds |
| Driver utilisation | Hours on trip ÷ hours online |
| Customer satisfaction | Mean customer rating of trips; complaint rate per 100 trips |
| Digital payment share | Digital-paid trips ÷ completed trips |

## 8. Gap analysis of the original brief
The brief was analysed for missing requirements. The following were **added** (all [PROPOSED]):
| Gap | Resolution |
|---|---|
| Who receives goods when customer is not present | Receiver contact + SMS delivery code (BR-21) |
| Loading labour, very common for moving goods | Helpers option (BR-20) |
| How cash commission is collected from drivers | Driver wallet + negative-balance limit (BR-22) |
| Service area definition | Polygon geofences in Admin (FR-ADM-PRC) |
| Addressing in areas without street names | Pin-drop + landmark notes + saved places |
| Prohibited goods | Prohibited-goods declaration at booking (Q-10) |
| Booking time-outs, driver no-shows, customer no-shows | Defined in DOC-15 exception flows |
| Data localisation law | Hosting decision D-03 |
| Tax treatment | Q-04 |
| Driver document expiry automation | Scheduled job + alerts (DOC-12, DOC-15) |
| Number privacy | Q-15 (masked calling post-MVP) |
| Fraud (fake trips, GPS spoofing, promo abuse) | DOC-18 §9 |

## 9. Dependencies
Payment merchant accounts (Q-06), SMS sender ID (Q-16), Google Maps billing account, Google Play developer account, hosting contract (Q-08), legal opinions (Q-01, Q-02, Q-04).

## 10. Acceptance
This BRD is accepted when the Sponsor approves BR-01…BR-22 and the priority assignments.
