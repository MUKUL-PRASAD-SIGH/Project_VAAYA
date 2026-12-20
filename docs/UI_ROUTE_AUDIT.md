# VAAYA interface audit

React/Vite, Tailwind plus authored CSS, History API (`App` and `useAppNavigation`). No separate alerts, profile, settings or map route. Forecasts, manual notes, OSM embed, reports and mission boards live inside the guide. Keep the existing API clients, participant identity, local trip storage and reviewer gates intact.

Baseline: Chrome at 1440, 1280, 768 and 390 px. Plan: unify navigation and forms, distinguish editorial guides from workspaces, then repeat the width and interaction checks. Each row was rendered before changes; access limitations below also apply to visual QA.

| URL | Component and workflow | Baseline problem → treatment | Test scope |
|---|---|---|---|
| `/`, `/index.html` | App / DestinationGrid: filter and open guides | Mobile link stack and ambiguous results → compact menu and explicit count | Both paths |
| `/destinations/:id` | DestinationHub: areas, places, map, weather, transit, sources, community and missions | Eleven links and competing art → grouped navigation, clear section links and metric cards | All four guides; partial services |
| `/trips` | TripPlanner: local itinerary, reorder stops, simulate impact | Tablet field clipping, crowded stop title → adaptable controls and itinerary layout | Local trip |
| `/rewards` | RewardsWallet: balances, badges, ledger, voucher shelf | Flat totals and isolated error → prominent balance and recovery | Profile unavailable |
| `/demo-partner` | DemoVoucherPartnerConsole: inspect demo codes and replay | Notice competes with fields → distinct demo warning and responsive form | Access form |
| `/review` | ReviewQueue: moderate reports | Floating access form → structured access panel and media cards | Locked |
| `/review/missions` | MissionReviewQueue: proposal decisions | Dense permission facts → grouped facts and actions | Locked |
| `/review/missions/evidence` | MissionEvidenceReviewQueue: completion review | Flat summary → metric tiles and manifest groups | Locked |
| `/review/sources` | SourceNoteReviewQueue: check references | Weak attribution → separate quotation and decision area | Locked |
| `/steward` | StewardWorkspace: proposals, rosters, labels, handover | Long forms → grouped fields and wrapping actions | Locked |
| `/steward/sources` | SourceObservationConsole: catalogue and manual notes | Narrow stacked controls → paired selectors and full-width evidence | Public catalogue |
| `/missions/:id/capture` | MissionCapture: check-ins, QR, evidence | Untitled error → recovery and safety panels | Unavailable mission, no capture data |
| Unknown destination and unmatched URL | App: return home | Bare text → recovery card | Both states |

## Post-change QA

All rows above rendered in Chrome at 390, 768, 1280 and 1440 px (18 URLs × 4 widths). No document overflow or flagged text-width problems in the measured elements. Mobile menu opening and Escape checked on every page with a header. Tested search, clear, guide navigation, source selection, adding/reordering/removing stops, reload persistence and simulated impact. Populated itinerary fit all four widths.

Remaining: HTTP 503 responses affected profile, missions, reports, source notes and impact where the staging DynamoDB/backend service returned 503. Authenticated decisions, QR/camera, live check-ins, populated rewards and redemption were not exercised in that live sweep. Screenshots cover initial viewports, not every nested state.

Branch fixes applied after the sweep:
- `DestinationContextMap.tsx` no longer marks the OpenStreetMap `<iframe>` `loading="lazy"` and adds a 5-second loading fallback, error handler, and dismissible loading overlay so mobile viewports do not get stuck behind `.map-loading`.
- `navigation.ts` now intercepts same-origin internal `<a>` clicks and normalizes query strings cleanly so SPA routes navigate without full-page reloads.
- `DemoVoucherPartnerConsole.tsx` keeps the partner access token in React state only (no `sessionStorage`) and adds a "Lock console" control.
