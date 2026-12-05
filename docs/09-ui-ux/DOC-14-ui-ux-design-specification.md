# DOC-14 — UI/UX Design Specification and Design System

| Field | Value |
|---|---|
| Document ID | DOC-14 |
| Version | 1.2.0 |
| Date | 2026-12-05 |
| Status | Approved — brand and palette approved (Q-13) |
| Owner | UI/UX Designer |
| Related | DOC-11, DOC-12, DOC-13 (screen specs), `diagrams/*-journey.md` |

## Table of contents
1. Design principles · 2. Research & validation plan · 3. Colour palette · 4. Typography · 5. Spacing, grid, elevation · 6. Iconography & imagery · 7. Components · 8. Screen states · 9. Accessibility · 10. Localization (English/Amharic) · 11. Responsive rules · 12. Content style · 13. Design deliverables & handoff · 14. Acceptance criteria

## 1. Design principles
1. **Clarity over cleverness** — one primary action per screen; plain words; icons always paired with labels.
2. **Trust signals everywhere** — plate number, verified badge, upfront price, delivery code, receipts.
3. **Designed for real conditions** — sunlight readability (high contrast), one-handed use, large touch targets, weak networks, low-end devices.
4. **Bilingual from day one** — every layout tested in Amharic and English.
5. **Consistency** — one design system (`telalaki_ui` for Flutter, shadcn/Tailwind tokens for web) generated from shared design tokens.

## 2. Research & validation plan
| Activity | When | Participants |
|---|---|---|
| Contextual interviews at vehicle parks and markets | Phase 1 | 8 drivers, 8 customers |
| Device & network survey (models, Android versions, data cost sensitivity) | Phase 1 | Same |
| Clickable prototype tests (Figma) en/am | Phase 1 end | 5 per persona |
| Pilot usability sessions | Phase 8 | 10 per app |
Findings update this document (version bump).

## 3. Colour palette [PROPOSED]
Design tokens (light theme). Contrast ratios computed per WCAG 2.x.
| Token | Hex | Use | Contrast |
|---|---|---|---|
| `color.primary` | `#0B6E4F` (Telalaki green) | Primary buttons, active states, links | White text 6.25:1 ✓ |
| `color.primary.pressed` | `#095C42` | Pressed/hover | White 8.01:1 |
| `color.primary.container` | `#E8F5EF` | Selected chips, info surfaces | Primary text on it 5.58:1 ✓ |
| `color.accent` | `#F2A900` (cargo amber) | Highlights, offer countdown, map route | Dark text `#1A1A1A` 8.66:1 ✓ (never white text) |
| `color.text.primary` | `#1A1A1A` | Body text | On white 17.4:1 |
| `color.text.secondary` | `#5F6368` | Secondary text | On white 6.05:1 ✓ |
| `color.surface` | `#FFFFFF` | Backgrounds | — |
| `color.surface.variant` | `#F5F6F7` | Cards, inputs background | — |
| `color.border` | `#DADCE0` | Dividers, input borders (non-text) | — |
| `color.success` | `#1B5E20` | Success text/icons | White 7.87:1 |
| `color.warning` | `#B54708` | Warning text/icons | White 5.43:1 |
| `color.error` | `#C62828` | Errors, destructive buttons | White 5.62:1 |
| `color.info` | `#0B5394` | Informational | White 7.84:1 |
Dark theme (driver app night use): surface `#121212`, primary `#3DDC97` (10.6:1 on surface), text `#FFFFFF`. Status chip colours map: SEARCHING info, ASSIGNED/IN_TRANSIT primary, DELIVERED/COMPLETED success, DELIVERY_FAILED warning, CANCELLED/NO_DRIVER error-neutral.
Colour is never the only carrier of meaning (icons + text).

## 4. Typography
| Role | Mobile (sp) | Web (px) | Weight |
|---|---|---|---|
| Display (prices, codes) | 32 | 32 | 700 |
| Headline | 24 | 24 | 600 |
| Title | 20 | 18 | 600 |
| Body large | 16 | 16 | 400 |
| Body | 14 | 14 | 400 |
| Label / button | 16 | 14 | 600 |
| Caption | 12 | 12 | 400 |
Fonts: **Noto Sans Ethiopic** (Amharic) + **Noto Sans** (Latin) bundled for consistent rendering (OFL licence). Amharic line height ≥ 1.5 (Ethiopic glyphs are taller); minimum body size 14 sp, recommended 16 sp in the driver app. Numbers use Western Arabic numerals in both languages.

## 5. Spacing, grid, elevation
- 4-pt base; spacing tokens 4/8/12/16/24/32/48.
- Mobile: 16 dp horizontal margins; bottom sheets with 24 dp top radius; cards radius 12 dp.
- Web: 12-column grid, 24 px gutters, max content width 1440 px; sidebar 264 px (collapsed 72 px).
- Elevation: 0 (flat), 1 (cards), 3 (sheets/menus), 6 (dialogs).
- Touch targets ≥ 48×48 dp (customer), primary actions ≥ 56 dp height (driver).

## 6. Iconography & imagery
- Material Symbols Rounded (Apache 2.0) for UI icons; custom line illustrations for vehicle categories from motorcycle to truck (side silhouettes drawn to a common scale so size differences are obvious), for the eight **service tiles** (envelope, shopping bag, shop, sofa, refrigerator, home, warehouse, box) and for empty states. No passenger imagery: illustrations always show goods.
- Vehicle images are **illustrations**, not brand photos; no third-party logos except payment-method marks used under provider brand guidelines.

## 7. Components (shared library)
| Component | Variants / behaviour |
|---|---|
| Button | Primary, Secondary (outlined), Tertiary (text), Destructive; sizes M/L; loading state with spinner and disabled; full-width on mobile |
| Text field | Label above, helper text, error text, prefix (e.g., +251), counter; phone, number, multiline |
| OTP input | 6 boxes, autofill |
| Select / bottom-sheet picker | Searchable lists for make/model/plate region |
| Chip | Filter, choice, status (colour + icon) |
| Card | Trip card, driver card, vehicle option card (image, capacity guide, price, ETA, disabled state with plain-language reason and "Edit items" link) |
| Service tile | Illustration + label (2 lines max in Amharic), 2×4 grid on Home; selected state |
| Item line row / editor | Category icon, description, quantity, size (preset chip or L×W×H), weight, handling icons; edit sheet with preset chips and dimension fields; duplicate/delete |
| Size preset chip | Envelope · Small box · Medium box · Large box with outline drawing and max size |
| Handling icons | Fragile, Keep upright, Keep dry, Two-person lift — icon + label, used identically in customer and driver apps |
| Price breakdown | Line items, divider, total emphasised |
| Stepper / timeline | Trip status progression with timestamps |
| Map components | Pickup/drop-off pins (distinct shapes A/B), driver marker with heading, route polyline, recentre FAB |
| Countdown ring | Offer timer (accent colour, haptic at 5 s) |
| Photo capture tile | Empty/guide/preview/uploading/failed/uploaded |
| Signature pad | Clear/confirm |
| Banner | Offline, info, warning, error (persistent until resolved) |
| Snackbar/Toast | Success/info, 4 s |
| Dialog | Confirm, destructive confirm with reason |
| Empty state | Illustration + title + body + action |
| Skeleton | List, card, detail |
| Rating input | 5 stars + tags |
| Admin data table | Sorting, filtering, pagination, column chooser, bulk select (where allowed) |
| Admin KPI card | Value, delta vs previous period, sparkline |
| Admin document viewer | Zoom, rotate, compare |
| Maker-checker badge | "Pending approval by checker" |

## 8. Screen states (mandatory for every data-bound screen)
| State | Pattern |
|---|---|
| Loading | Skeleton for > 300 ms loads; spinner only inside buttons |
| Empty | Friendly illustration + explanation + primary action ("No deliveries yet — Send your first delivery") |
| Error | Plain-language message + retry; show `request_id` small for support; network errors distinct from server errors |
| Offline | Top banner; cached content with "Last updated hh:mm"; queued actions indicated |
| Success | Confirmation screen for money/booking; snackbar for minor saves |
| Partial / degraded | e.g., "Live location delayed", "Digital payments temporarily unavailable" |

## 9. Accessibility
- WCAG 2.2 AA (web) and equivalent mobile criteria (NFR-ACC-01).
- Semantic labels for all icons/buttons (Flutter `Semantics`, ARIA in web); focus order logical; visible focus ring on web.
- Dynamic type up to 200 %: layouts scroll rather than truncate; prices and codes never truncated.
- Motion: respect reduced-motion settings; no essential info conveyed only by animation.
- Audio cue for offers plus vibration plus visual (multi-sensory).
- Literacy support: icons + short labels; optional audio hints in driver app (post-MVP).

## 10. Localization (English / Amharic)
- Flutter: ARB files `app_en.arb`, `app_am.arb`; web: next-intl JSON; server templates per language (DOC-09 `notification_templates`).
- Keys namespaced by feature (`booking.cargo.weight.label`); ICU plural/select messages.
- **Professional translation + in-context review** by native speakers; glossary of fixed terms (Telalaki terms in GLOSSARY.md with Amharic equivalents to be approved). The Amharic strings in this documentation package are drafts.
- Text expansion: allow +30 % width; avoid fixed-width buttons.
- Date/time: default Gregorian with Amharic month names in `am` locale; **Ethiopian calendar display** for Amharic users in R2 (Q-14 resolved; architecture keeps UTC timestamps; formatting layer can switch).
- Currency: `ETB 1,158.00` (en), `1,158.00 ብር` (am).
- Future languages (Afaan Oromo, Tigrinya, Somali) require only resource files and `languages` row.

## 11. Responsive rules
| Surface | Breakpoints |
|---|---|
| Mobile apps | Compact phones 360×640 dp minimum; tablets get centered max-width 600 dp layouts |
| Admin web | ≥ 1280 full; 1024–1279 collapsed sidebar; 768–1023 tablet with stacked detail panels; < 768 limited read-only views |
| Public tracking page | Mobile-first, works on 320 px width, ≤ 200 KB initial JS |

## 12. Content style
Short sentences, active voice, no jargon ("Driver is on the way", not "Assignment confirmed"). Money always with currency. Errors say what happened and what to do. Same term for the same thing in both languages (glossary).

## 13. Design deliverables & handoff
1. Figma library mirroring §7 with tokens exported (JSON → Flutter theme + Tailwind config via Style Dictionary).
2. Hi-fi screens for every CS/DS/AS screen in en and am, including all §8 states.
3. Prototype flows for journeys in `diagrams/`.
4. Redlines via Figma Dev Mode; acceptance via design QA checklist per screen.

## 14. Acceptance criteria
1. Token-based theming implemented in both Flutter and web; no hard-coded colours/sizes in feature code (lint).
2. All screens pass accessibility checks and bilingual layout review.
3. Usability targets NFR-USE-01/02 met in prototype tests before development freeze of the flow.
