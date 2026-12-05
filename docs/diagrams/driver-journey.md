# Diagram — Driver Journey

Version 1.1.0 · 2026-12-05 · Owner: UI/UX Designer · Related: DOC-12, DOC-15

## Journey map (persona "Abebe")
```mermaid
journey
    title Driver journey — onboarding to first payout
    section Onboard
      Learns about Telalaki at vehicle park: 3: Driver
      Registers with phone + OTP (Amharic): 4: Driver
      Uploads ID, licence, libre, insurance, photos: 2: Driver
      Waits for review (≤48 h): 2: Driver
      Approved, completes training checklist: 4: Driver
    section Work
      Goes online: 4: Driver
      Receives offer with net earning: 5: Driver
      Navigates to pickup with Google Maps: 4: Driver
      Loads cargo, takes photos: 3: Driver
      Delivers, enters receiver code: 4: Driver
      Collects cash / sees digital payment: 4: Driver
    section Money
      Sees earnings and commission clearly: 4: Driver
      Settles cash commission via top-up: 3: Driver
      Receives weekly payout: 5: Driver
```

## Screen flow
```mermaid
flowchart LR
    S[Splash] --> L[Language] --> P[Phone] --> O[OTP] --> OB[Onboarding checklist]
    OB --> PD[Personal + selfie] --> ID[ID & licence] --> VH[Vehicle] --> VD[Vehicle docs & photos] --> SB[Submit]
    SB --> ST[Application status]
    ST -->|approved| HM[Home: online toggle]
    ST -->|changes requested| OB
    HM --> OF[Offer full-screen 20 s]
    OF -->|accept| TP[To pickup] --> AP[At pickup] --> LD[Loading + photos] --> TR[In transit] --> AD[At drop-off] --> POD[Delivery code + photo] --> CS[Cash confirm / payment status] --> RT[Rate customer] --> HM
    OF -->|decline/timeout| HM
    HM --> EA[Earnings] --> WL[Wallet] --> PO[Payouts]
    HM --> JB[Jobs history]
    HM --> DC[Documents & expiry]
    HM --> SP[Support / SOS]
```
