# Diagram — Customer Journey

Version 1.1.0 · 2026-12-05 · Owner: UI/UX Designer · Related: DOC-11, DOC-15

## Journey map (emotional curve, pilot persona "Hanna")
```mermaid
journey
    title Customer journey — first booking
    section Discover & join
      Hears about Telalaki at Merkato: 3: Customer
      Installs app, chooses Amharic: 4: Customer
      Phone + OTP login: 4: Customer
    section Book
      Sets pickup by pin + landmark: 3: Customer
      Enters cargo, photos, helpers: 3: Customer
      Sees vehicle options and upfront price: 5: Customer
      Confirms with telebirr (digital): 4: Customer
    section Wait & track
      Searching for driver: 2: Customer
      Driver assigned, sees plate & rating: 5: Customer
      Tracks driver arriving: 4: Customer
    section Move goods
      Loading, pickup photos shared: 4: Customer, Driver
      Receiver gets SMS with code: 4: Receiver
      Delivery with code + photo: 5: Receiver, Driver
    section After
      Pays via Chapa checkout: 4: Customer
      Rates driver, gets receipt: 5: Customer
      Rebooks next week from history: 5: Customer
```

## Screen flow
```mermaid
flowchart LR
    S[Splash] --> L[Language] --> P[Phone] --> O[OTP] --> N[Name & Terms] --> H[Home map]
    H --> PK[Pickup picker] --> DR[Drop-off picker] --> CG[Cargo details] --> VC[Vehicle & price] --> RV[Receiver & payment] --> CF[Confirm]
    CF --> SR[Searching] --> AS[Driver assigned / tracking] --> DL[Delivered + POD] --> PY[Payment] --> RT[Rate] --> RC[Receipt]
    SR -->|no driver| ND[No driver found → retry]
    AS -->|cancel| CX[Cancel with fee preview]
    H --> HI[History] --> TD[Trip detail] --> RC
    H --> AC[Account] --> SP[Saved places]
    AC --> SU[Support] --> TK[Ticket thread]
```
