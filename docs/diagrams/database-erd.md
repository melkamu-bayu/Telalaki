# Diagram — Database Entity Relationship Diagram

Version 1.1.0 · 2026-12-05 · Owner: Database Architect · Source DDL: `05-database-design/schema.sql` · Narrative: DOC-09

Split into domain views for readability. Column lists show keys and the most important attributes only; full columns are in `schema.sql`.

## 1. Identity, customers, drivers, fleet

```mermaid
erDiagram
    users ||--o| customers : "has profile"
    users ||--o| drivers : "has profile"
    users ||--o{ devices : owns
    users ||--o{ sessions : has
    devices ||--o{ sessions : "used by"
    customers ||--o{ saved_places : saves
    drivers ||--o{ driver_documents : uploads
    drivers ||--o{ driver_status_history : logs
    drivers ||--o{ vehicles : registers
    drivers |o--o| vehicles : "active_vehicle_id"
    vehicle_categories ||--o{ vehicles : classifies
    vehicle_categories ||--o{ city_vehicle_categories : "active in"
    vehicle_categories ||--o{ vehicle_category_cargo_rules : "fit matrix"
    cargo_categories ||--o{ vehicle_category_cargo_rules : "allowed on"
    vehicles ||--o{ vehicle_documents : has
    vehicles ||--o{ vehicle_photos : has
    drivers ||--o{ driver_performance_daily : "aggregated"
    cities ||--o{ drivers : "operates in"
    files ||--o{ driver_documents : stores
    files ||--o{ vehicle_photos : stores

    users { uuid id PK
        text phone_e164 UK
        text language_code FK
        text status }
    customers { uuid user_id PK,FK
        text status
        numeric rating_avg }
    drivers { uuid user_id PK,FK
        uuid city_id FK
        text status
        uuid active_vehicle_id FK
        uuid current_trip_id FK,UK
        bool is_online }
    vehicles { uuid id PK
        uuid driver_id FK
        uuid category_id FK
        text plate_number
        text status }
    vehicle_categories { uuid id PK
        text code UK
        text vehicle_class
        text cargo_space_type
        int max_weight_kg
        int max_pieces }
    vehicle_category_cargo_rules { uuid vehicle_category_id PK,FK
        uuid cargo_category_id PK,FK
        bool is_allowed }
    driver_documents { uuid id PK
        uuid driver_id FK
        text doc_type
        date expires_on
        text status }
```

## 2. Booking, dispatch, tracking, pricing

```mermaid
erDiagram
    customers ||--o{ quotes : requests
    quotes ||--o| trips : "locked by"
    customers ||--o{ trips : books
    drivers ||--o{ trips : performs
    vehicles ||--o{ trips : "used in"
    trips ||--|{ trip_stops : has
    trips ||--|| trip_cargo : carries
    trips ||--o{ trip_cargo_photos : has
    trips ||--o{ trip_status_history : logs
    trips ||--o{ trip_proofs : evidences
    trips ||--o{ trip_offers : offered
    drivers ||--o{ trip_offers : receives
    trips ||--o{ driver_assignments : assigned
    trips ||--o{ trip_location_points : tracked
    drivers ||--|| driver_locations : "latest position"
    trips ||--|{ trip_items : contains
    cargo_categories ||--o{ trip_items : classifies
    service_types ||--o{ trips : "booked as"
    service_types ||--o{ city_service_types : "active in"
    price_rule_sets ||--o{ price_service_adjustments : "per service type"
    price_rule_sets ||--o{ price_fee_items : "fee catalogue"
    price_rule_sets ||--|{ price_rules : contains
    price_rule_sets ||--o{ quotes : "priced by"
    commission_rules ||--o{ quotes : applies
    promotions ||--o{ quotes : discounts
    promotions ||--o{ promotion_redemptions : redeemed
    trips ||--o| promotion_redemptions : uses
    cities ||--o{ service_areas : contains
    cities ||--o{ price_rule_sets : "priced in"

    trips { uuid id PK
        text reference UK
        uuid quote_id FK,UK
        text status
        text payment_method
        text payment_status
        bigint final_total_santim
        int version }
    trip_offers { uuid id PK
        uuid trip_id FK
        uuid driver_id FK
        text status
        timestamptz expires_at }
    quotes { uuid id PK
        uuid rule_set_id FK
        uuid service_type_id FK
        jsonb items
        bigint total_santim
        timestamptz expires_at }
    trip_items { uuid id PK
        uuid trip_id FK
        uuid cargo_category_id FK
        int quantity
        int weight_per_piece_g
        bool keep_upright }
    price_rule_sets { uuid id PK
        int version
        text status
        bool is_placeholder }
```

## 3. Payments and ledger

```mermaid
erDiagram
    trips ||--o{ payments : "paid by"
    users ||--o{ payments : pays
    payments ||--o{ payment_attempts : logs
    payments ||--o{ refunds : refunded
    ledger_transactions ||--|{ ledger_entries : "balanced entries"
    ledger_accounts ||--o{ ledger_entries : posts
    users ||--o{ ledger_accounts : "owns wallet"
    trips ||--o{ ledger_transactions : generates
    payments ||--o{ ledger_transactions : settles
    drivers ||--o{ payout_methods : registers
    drivers ||--o{ payouts : receives
    payout_batches ||--o{ payouts : groups
    payout_methods ||--o{ payouts : "paid to"
    payouts ||--o{ ledger_transactions : posts

    payments { uuid id PK
        text purpose
        text method
        bigint amount_santim
        text status
        text provider_tx_ref UK }
    ledger_accounts { uuid id PK
        text account_type
        uuid owner_user_id FK
        bigint balance_santim }
    ledger_entries { uuid id PK
        uuid transaction_id FK
        uuid account_id FK
        bigint amount_santim }
```

## 4. Ratings, support, notifications, admin, audit

```mermaid
erDiagram
    trips ||--o{ ratings : rated
    users ||--o{ ratings : "gives/receives"
    users ||--o{ support_tickets : raises
    trips ||--o{ support_tickets : concerns
    support_tickets ||--o{ ticket_messages : contains
    support_tickets ||--o| incidents : "details"
    admin_users ||--o{ support_tickets : "assigned"
    users ||--o{ notifications : receives
    notification_templates ||--o{ notifications : renders
    admin_users ||--o{ admin_user_roles : has
    roles ||--o{ admin_user_roles : granted
    roles ||--o{ role_permissions : includes
    permissions ||--o{ role_permissions : "in"
    admin_users ||--o{ admin_sessions : has
    admin_users ||--o{ audit_logs : "acts (actor_id)"
```
