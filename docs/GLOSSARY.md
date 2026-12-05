# Telalaki — Glossary of Business and Technical Terms

Version 1.2.0 · 2026-12-05 · Amharic equivalents are **drafts** for translator review (DOC-14 §10).

## Business terms
| Term | Amharic (draft) | Definition |
|---|---|---|
| Telalaki | ተላላኪ | Product and brand name of the platform (formerly "DRY-Cargo"). |
| Customer | ደንበኛ | Person or business that books delivery or transport of goods. |
| Merchant | *(translator to provide, ACT-04)* | Business customer (supermarket, retail shop, furniture store, hotel…). Uses a normal customer account at MVP; dedicated merchant accounts from R1.2 (D-18). |
| Order reference | *(translator to provide, ACT-04)* | Optional reference (≤ 64 characters) a customer or merchant attaches to a booking, e.g. a shop's own order number. |
| Driver | አሽከርካሪ | Verified person who operates a registered vehicle and performs trips. |
| Receiver | ተቀባይ | Person who receives the goods at drop-off; may not have the app. |
| Vehicle owner | የተሽከርካሪ ባለቤት | Legal owner shown on the libre; may differ from the driver. |
| Trip / booking / delivery | ጉዞ / ትዕዛዝ | One delivery job from pickup to drop-off; identified by reference `TL-YYMMDD-NNNNN`. **Trip** is the internal and API name; customer-facing copy says **delivery** or **order**. |
| Pickup / drop-off | መጫኛ / ማውረጃ | Start and end locations of a trip. |
| Landmark note | የመለያ ምልክት ማስታወሻ | Free-text directions supplementing a map pin. |
| Vehicle category | የተሽከርካሪ ዓይነት | Bookable vehicle type (motorcycle, sedan, SUV/wagon, cargo three-wheeler, pickup, small/medium truck) with capacity limits and cargo-space attributes. |
| Vehicle class | *(translator to provide, ACT-04)* | Technical grouping of vehicle categories (TWO_WHEELER, PASSENGER_CAR, SUV_WAGON, THREE_WHEELER, PICKUP, TRUCK_SMALL, TRUCK_MEDIUM, TRUCK_LARGE) that drives required documents, photos and default rules. |
| Service type | *(translator to provide, ACT-04)* | Customer's entry point describing the job (express, shopping, shop to customer, furniture, appliance, household items, business, other goods). Sets defaults, never hard rules. |
| Item line | *(translator to provide, ACT-04)* | One kind of goods in a booking: category, description, quantity, weight per piece, dimensions and handling flags. |
| Size preset | *(translator to provide, ACT-04)* | Predefined item size (envelope, small/medium/large box) that fills dimensions and maximum weight. |
| Fit rules | *(translator to provide, ACT-04)* | Server checks F1–F7 deciding whether goods fit a vehicle category or a specific vehicle safely (DOC-15 §6.1). |
| Cargo space | *(translator to provide, ACT-04)* | Usable load space of a vehicle (carrier box, trunk and rear seat, enclosed cabin, open bed or closed box) with its dimensions. |
| Cargo category | የጭነት ዓይነት | Class of goods affecting handling and price surcharge. |
| Helper | ረዳት (ጫኝ) | Loader/unloader requested with the trip. |
| Floor-carry fee | *(translator to provide, ACT-04)* | Fee for carrying goods up or down floors without a lift (per floor). |
| Handling fee | *(translator to provide, ACT-04)* | Fee for special handling (e.g. fragile, keep upright) as configured per vehicle category. |
| Placeholder price | *(translator to provide, ACT-04)* | Development/test price with no commercial meaning; blocked in production (D-16). |
| Quote | የዋጋ ግምት | Server-calculated price offer valid for a limited time. |
| Upfront price | ቅድመ ዋጋ | Price shown and locked before booking. |
| Fare (F) | ታሪፍ | Transport fare incl. helpers, waiting and approved adjustments, before discount. |
| Total (T) | ጠቅላላ ክፍያ | Amount the customer pays (fare + service fee − discount). |
| Commission (K) | ኮሚሽን | Telalaki's percentage share of the transport fare. |
| Service fee (S) | የአገልግሎት ክፍያ | Optional fixed platform fee paid by the customer. |
| Driver earning (E) | የአሽከርካሪ ገቢ | Fare minus commission. |
| Waiting charge | የመቆያ ክፍያ | Fee for waiting beyond free minutes. |
| Cancellation fee | የመሰረዝ ቅጣት | Fee charged under the cancellation policy. |
| No-show | ያልተገኘ | Customer not present at pickup after the waiting period. |
| Delivery code | የማስረከቢያ ኮድ | 4-digit code shared with the receiver; entered by the driver to confirm delivery. |
| Proof of delivery (POD) | የማስረከብ ማረጋገጫ | Evidence of delivery: code, photo, optional signature, time and location. |
| Wallet | ዋሌት | Driver's account balance with Telalaki (positive = Telalaki owes the driver). |
| Blocking limit | የማገጃ ገደብ | Negative wallet balance at which the driver cannot go online. |
| Top-up | መሙላት | Driver payment to settle a negative balance. |
| Payout | ክፍያ ማስተላለፍ | Transfer of driver earnings to bank/mobile wallet. |
| Libre | ሊብሬ | Ethiopian vehicle ownership booklet. |
| Service area | የአገልግሎት ክልል | Map polygon where bookings are accepted. |
| Matching / dispatch | ማዛመድ | Selecting and offering a trip to suitable drivers. |
| Offer | የሥራ ጥያቄ | Exclusive time-limited proposal of a trip to one driver. |
| Incident | ክስተት | Damage, loss, accident or safety event related to a trip. |
| Dispute | ክርክር | Disagreement about fare, fee or service handled by support. |
| GMV | — | Gross merchandise value: sum of fares of completed trips. |
| Match rate | — | Share of bookings that get a driver assigned. |
| Maker-checker | — | Control where one person prepares and a different person approves an action. |

## Technical terms
| Term | Definition |
|---|---|
| ADR | Architecture Decision Record (DOC-08). |
| API / REST | HTTP JSON interface used by apps and admin (DOC-10). |
| BFF | Backend-for-frontend: the admin Next.js server layer holding sessions. |
| C4 model | Diagramming approach: context, containers, components. |
| Celery / Celery Beat | Python background job workers / scheduler. |
| Circuit breaker | Pattern that stops calling a failing provider temporarily. |
| Double-entry ledger | Accounting model where each transaction's entries sum to zero (ADR-011). |
| E.164 | International phone number format, e.g., +251911234567. |
| ETA | Estimated time of arrival. |
| FCM | Firebase Cloud Messaging (push notifications). |
| Foreground service | Android service with persistent notification used for location while online. |
| Geofence | Radius around a point used to validate arrival. |
| GiST index | PostgreSQL index type used for geographic data. |
| HPA | Kubernetes Horizontal Pod Autoscaler. |
| Idempotency key | Client-generated key ensuring a request is applied once. |
| JWT | JSON Web Token used as short-lived access token. |
| Modular monolith | Single deployable application with strictly separated modules (ADR-001). |
| MFA / TOTP | Multi-factor authentication / time-based one-time password (authenticator app). |
| OTP | One-time password sent by SMS for login. |
| Outbox | Table storing events in the same transaction for reliable asynchronous processing (ADR-014). |
| PITR | Point-in-time recovery of the database. |
| PostGIS | PostgreSQL extension for geographic data. |
| Pre-signed URL | Time-limited URL to upload/download an object directly to storage. |
| RBAC | Role-based access control. |
| Redis GEO | Redis data structure for nearest-location queries. |
| RPO / RTO | Recovery point / time objective. |
| Santim | 1/100 of an Ethiopian birr; unit for stored money. |
| SLO / SLA | Service level objective / agreement. |
| UUIDv7 | Time-ordered universally unique identifier. |
| Webhook | HTTP callback from a provider (e.g., payment result). |
| WebSocket (WSS) | Persistent bidirectional connection for real-time updates. |
| PDPP | Personal Data Protection Proclamation No. 1321/2024 (Ethiopia). |
| NBE | National Bank of Ethiopia. |
| ECA | Ethiopian Communications Authority. |
