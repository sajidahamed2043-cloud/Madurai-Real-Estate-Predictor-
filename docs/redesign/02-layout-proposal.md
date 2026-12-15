# New Layout & Information Architecture Proposal (`02-layout-proposal.md`)

**Date:** 2026-12-15
**Design Palette (Locked):** Page `#F6F1E7`, Cards `#FFFFFF`, Borders `#E2D9C8`, Primary Text `#26221C`, Muted Text `#6B6358`, Primary Forest Green `#1F6F54`, Accent Terracotta `#C4622D`, Amber (`#B45309` / `#FEF3C7`) for synthetic/seeded provenance badges.
**Visual Direction:** Editorial civic-utility aesthetic — crisp hairlines, generous sand whitespace, tabular numbers, monochrome SVG icons only. **Strictly forbidden:** purple gradients, glassmorphism/blur, glowing blobs, emoji icons, raw API route names in UI copy, or filler text.

---

## 1. New Information Architecture (7 Tabs → 5 Focused Views)

The current 7 tabs wrap onto two rows at `1366×768` and stack 4 chrome bars (~280px) above the content. The proposed IA consolidates to **5 single-word top-level views** inside one compact 56px header bar, reducing chrome height by ~75% and eliminating duplicated forms and admin clutter from the buyer workflow.

| # | Top-Level View | Buyer Question Answered | Primary Action (1 per screen) | Target Visible Controls (Initial) | What Moves to Drawers / Secondary Panels |
|---|---|---|---|---|---|
| **1** | **Explore** *(default)* | *"What does land cost across Madurai, and what infrastructure is planned near each locality?"* | Select a locality or drop a pin | **5** (`2D Map \| 3D Columns` toggle, Land-type filter, `Drop Pin` toggle, Search/Jump locality, Map canvas) | Locality Inspector slide-over drawer (avg rate, classification, linked projects, `Valuate here →`, `Simulate →`); Buyer Projects list filterable in side drawer. |
| **2** | **Valuate** | *"Is this plot fairly priced, why, and what surrounds it?"* | **Estimate & Check Price** (single unified submit) | **6** (Location mode `Locality \| Map Pin`, Locality/Pin picker, Land Type, Plot Area, Road Width, Optional Asking Price + 1 primary button) | `Advanced Overrides (24)` in slide-over drawer; `SHAP Drivers`, `3-Way Guideline Check`, `Comparables`, `3D Plot & Surroundings`, and `Printable Report` organized cleanly in the results pane (collapsed/tabbed so nothing duplicates). |
| **3** | **Compare** | *"Between two plots I am considering, which is the better buy?"* | **Compare Plots** | **11** (Compact 2-column A/B form: 5 inputs each + 1 submit; collapses to summary strip after run so results take full width) | Full Comparables tables & detailed SHAP breakdowns collapsed inside expandable accordions per plot (eliminating horizontal table overflow at 1366px). |
| **4** | **What-If** | *"How could upcoming or hypothetical infrastructure shift prices here?"* | **Run Scenario** | **4** (Locality, Plot Area, `Exclude snapshot projects` toggle, `Run Scenario`; `Add hypothetical project` collapsed by default) | Hypothetical project fields (4 inputs) inside collapsible section; Assumptions table inside `<details>` drawer. |
| **5** | **Verify** | *"Does my Patta/Chitta match my plot inputs, and where does the project data come from?"* | **Upload Patta / Chitta** (Buyer default sub-view) | **4** (Dropzone/file picker, `Upload & Extract`, sub-view switcher `Document Check \| Data & Notices`) | `Data & Notices` sub-view houses admin/ops tools cleanly separated into 4 tabs/accordions (one open at a time): `Review Queue`, `Portal Monitor`, `Add Notice`, `Guideline Values` (wires the 3 unused guideline endpoints). |

### What Is Merged or Deleted (with Reasons)

| Change | Action | Reason |
|---|---|---|
| **SHAP Explanation tab** | **Deleted as top-level tab → merged into `Valuate` results** | Eliminated a duplicate 29-field form, the hardcoded `asking_price=8000` hack, and the broken `"Base Value: Not returned by /api/v1/valuation/fair-price"` placeholder card. |
| **Predict vs Check Fair Price** | **Merged into 1 form & 1 submit in `Valuate`** | Running both previously duplicated `ReliabilityCard` and the 5-row Comparable Parcels table on the same page. Asking price becomes optional: omitted → `/predict`, provided → `/fair-price`. |
| **Pin Valuation Panel** | **Merged into `Valuate` (`Map Pin` mode) + quick launch from `Explore`** | Eliminates duplicating the valuation form, 3-Way Comparison, and ReliabilityCard underneath the map. |
| **Patta upload-time compare fields** | **Merged into post-extraction `ScreeningChecklist`** | Removes two redundant "compare with my inputs" forms on the same screen. |
| **Projects & Notices monolith** | **Split:** buyer-facing projects → `Explore`; admin ops → `Verify → Data & Notices` | Separates land-buyer workflows from the 1,481-line admin review/scrape console; removes developer CLI strings (`scripts\reset_demo.ps1`). |
| **Persistent Evidence Key bar** | **Demoted to Header button → Slide-over Reference Drawer** | Reclaims ~44px of vertical height on every screen while keeping all 13 provenance definitions one click away. |
| **Repeated `.demo-chip` banners** | **Deleted from all 6 tabs → replaced by 1 global Data-Mode Pill** | Eliminates 6 redundant hardcoded disclaimers and prepares the shell for `Synthetic / Real / Mixed` data modes. |

---

## 2. Plain-Text Layout Sketches at `1366×768`

### Global Chrome (Shared Across All 5 Views — ~56px height)

```text
+---------------------------------------------------------------------------------------------------+
| MADURAI LAND   |  [Explore]  Valuate  Compare  What-If  Verify  | [Synthetic Data] [API OK] [Key] |
+---------------------------------------------------------------------------------------------------+
  ^ Brand (left)    ^ 5 single-word nav tabs (center-left)          ^ Data-Mode Pill   ^ Status ^ Drawer
```
*Offline banner (only appears when backend is unreachable, ~32px slim strip below header):*
```text
+---------------------------------------------------------------------------------------------------+
| ! Backend offline — showing cached reference localities. Valuation & checks paused.      [Retry]  |
+---------------------------------------------------------------------------------------------------+
```

---

### View 1: `Explore` (`1366×768`)

```text
+---------------------------------------------------------------------------------------------------+
| [Global Header — 56px]                                                                            |
+---------------------------------------------------------------------------------------------------+
| [ 2D Map | 3D Columns ]   [Locality Search v]   [All Types v]   [Drop Pin]    | 18 localities     |
+-------------------------------------------------------------------+-------------------------------+
|                                                                   | LOCALITY INSPECTOR (Drawer)   |
|                                                                   | (Collapsed until pin clicked) |
|                    MAIN CANVAS (~940 x 650)                       | ----------------------------- |
|                                                                   | Simmakkal          [x Close]  |
|        2D: Leaflet map (18 locality pins + project markers)       | Urban Core · Coords: Unverif. |
|        3D: Madurai Price-Column View (extruded centroid bars)     |                               |
|                                                                   | Avg Rate (Synthetic)          |
|        [Floating compact legend: price scale + data badge]        | Rs 9,428 / sq ft              |
|                                                                   |                               |
|                                                                   | [ Valuate a Plot Here -> ]    |
|                                                                   |                               |
|                                                                   | Nearby Projects (3)           |
|                                                                   | - Metro Ph 1 [Approved][News] |
|                                                                   |   Source link · Simulate ->   |
|                                                                   | - ...                         |
+-------------------------------------------------------------------+-------------------------------+
```
- **Primary action:** Click a locality (or `Drop Pin` → `Valuate this point`).
- **Collapsed by default:** Locality Inspector Drawer (opens on click), 3D Columns view (starts in fast 2D Leaflet), Project list filter drawer.
- **Required states:**
  - *Loading:* Skeleton placeholder over canvas + muted count `"Loading localities…"`.
  - *Empty:* Filtered search/projects shows inline `"No localities/projects match this filter"` + `Reset filter`.
  - *Error:* Non-blocking inline alert banner with `Retry` button.
  - *Offline:* Renders cached 18 reference centroids with explicit `"Unverified offline reference"` badge; disables `Drop Pin` valuation with tooltip.

---

### View 2: `Valuate` (`1366×768`)

```text
+---------------------------------------------------------------------------------------------------+
| [Global Header — 56px]                                                                            |
+---------------------------------------------------------------------------------------------------+
| PLOT INPUTS (Left Rail — 360px)           | VALUATION RESULTS (Right Workspace — ~960px)          |
| ----------------------------------------- | ----------------------------------------------------- |
| Mode: (o) By Locality   ( ) By Map Pin    | [Verdict: FAIR (-9.8%)] [ML Estimate]   [Report PDF]  |
|                                           |                                                       |
| Locality       [ Simmakkal            v ] |  Rs 9,428 / sq ft         Rs 1,62,51,484 total        |
| Land Type      [ Residential          v ] |  80% Range: Rs 8.3k–10.5k | 90% Range: Rs 7.9k–11.0k  |
| Plot Area      [ 1724        ] sq ft      |  Reliability: HIGH (5 comparable parcels)             |
| Road Width     [ 30          ] ft         | ----------------------------------------------------- |
| Asking Price   [ 8500        ] /sq ft opt | [Summary & 3-Way] [Why (SHAP)] [Plot & Area 3D] [Comps]
|                                           |                                                       |
| [   Estimate & Check Price (Primary)   ]  |  (Active sub-tab renders ONE focused view at a time)  |
|                                           |  Default tab: 3-Way Comparison (Guideline vs Asking   |
| > Autofill from Patta (if confirmed)      |  vs ML Estimate) + Top 3 plain-English price drivers  |
| > Derived context (7 landmarks) [Drawer]  |                                                       |
| > Advanced overrides (24)       [Drawer]  |  "Plot & Area 3D" tab:                                |
|                                           |   Left: 3D Plot Model (2D Footprint fallback)         |
|                                           |   Right: 3D Nearby Projects (2D Ring/Map fallback)    |
+-------------------------------------------+-------------------------------------------------------+
```
- **Primary action:** `Estimate & Check Price` (single button in left rail).
- **Collapsed by default:** `Derived context` drawer, `Advanced overrides (24)` drawer, `Why (SHAP)`, `Plot & Area 3D`, `Comparables` (each in clean result tabs), `Printable Report` overlay.
- **Required states:**
  - *Loading:* Left rail button spinner + skeleton cards in right workspace.
  - *Empty (initial):* Right workspace shows clean guided prompt (`"Enter plot details or drop a pin on Explore to generate an estimate"`).
  - *Error:* Inline field validation (e.g. area ≤ 0, out-of-coverage pin callout with Madurai bounds) + retryable error card.
  - *Offline:* Primary button disabled with inline `"Backend offline — reconnect to run valuation"`.

---

### View 3: `Compare` (`1366×768`)

```text
+---------------------------------------------------------------------------------------------------+
| [Global Header — 56px]                                                                            |
+---------------------------------------------------------------------------------------------------+
| COMPARE TWO PLOTS  [Edit Inputs ^] (auto-collapses to compact summary bar after Compare runs)     |
| +---------------------------------------------+ +-----------------------------------------------+ |
| | PLOT A                                      | | PLOT B                                        | |
| | Locality [Simmakkal v]  Type [Res v]        | | Locality [Goripalayam v]  Type [Res v]        | |
| | Area [1500]  Road [30]  Asking [opt]        | | Area [1500]  Road [30]  Asking [opt]          | |
| +---------------------------------------------+ +-----------------------------------------------+ |
|                                    [ Compare Plots (Primary) ]                                    |
+---------------------------------------------------------------------------------------------------+
| DELTA SUMMARY BAR:  Plot A Rs 9,428/sqft vs Plot B Rs 7,120/sqft (+32.4%) · Ranges: Non-overlapping
+---------------------------------------------------------------------------------------------------+
| KEY DIFFERENCE DRIVERS (Grouped SHAP Delta Bars — full width, clean labels)                       |
+-----------------------------------------------+---------------------------------------------------+
| PLOT A CARD                                   | PLOT B CARD                                       |
| Estimate + 80%/90% Range + 3-Way + Rel. Pill  | Estimate + 80%/90% Range + 3-Way + Rel. Pill      |
| > Show 5 Comparable Parcels (accordion)       | > Show 5 Comparable Parcels (accordion)           |
+-----------------------------------------------+---------------------------------------------------+
```
- **Primary action:** `Compare Plots`.
- **Collapsed by default:** Per-plot Comparable Parcels tables (expandable accordion, full-width modal/table when open so columns never clip at 1366px); input form collapses to a 1-line summary bar after results load.
- **Required states:** *Loading* (skeleton delta + 2 cards), *Empty* (initial prompt before first compare), *Error* (per-plot inline error callout + general error), *Offline* (banner + disabled submit).

---

### View 4: `What-If` (`1366×768`)

```text
+---------------------------------------------------------------------------------------------------+
| [Global Header — 56px]                                                                            |
+---------------------------------------------------------------------------------------------------+
| SCENARIO CONTROLS (Left Rail — 340px)     | SCENARIO IMPACT (Right Workspace — ~980px)            |
| ----------------------------------------- | ----------------------------------------------------- |
| Locality        [ Simmakkal           v ] | Baseline (ML Estimate): Rs 11,044 / sq ft             |
| Plot Area       [ 2400       ] sq ft      |                                                       |
| [x] Exclude projects in model snapshot    | +---------------+ +---------------+ +---------------+ |
|                                           | | LOW (+2.1%)   | |*BASE (+5.2%)* | | HIGH (+9.7%)  | |
| > Add hypothetical project (collapsed)    | | Rs 11,273     | | Rs 11,613     | | Rs 12,118     | |
|   (4 fields only when expanded)           | +---------------+ +---------------+ +---------------+ |
|                                           |                                                       |
| [     Run Scenario (Primary)          ]   | CONTRIBUTING PROJECTS (Base Scenario)                 |
|                                           | Name | Type | Stage | Dist | Uplift | Provenance      |
|                                           | ----------------------------------------------------- |
|                                           | > Assumptions & Snapshot Disclosure (collapsed)       |
+-------------------------------------------+-------------------------------------------------------+
```
- **Primary action:** `Run Scenario`.
- **Collapsed by default:** Hypothetical project form (4 fields), Assumptions table & Snapshot disclosure.
- **Required states:** *Loading* (skeleton scenario cards + table), *Empty* (initial prompt; also `"0 projects affect this locality"` message), *Error* (inline alert + retry), *Offline* (disabled submit + offline notice).

---

### View 5: `Verify` (`1366×768`)

```text
+---------------------------------------------------------------------------------------------------+
| [Global Header — 56px]                                                                            |
+---------------------------------------------------------------------------------------------------+
| Sub-view:  [ Document Check (Buyer) ]   [ Data & Notices (Admin / Ops) ]                          |
+---------------------------------------------------------------------------------------------------+
| (Default: Document Check)                                                                         |
| UPLOAD PATTA / CHITTA (Left — 420px)      | EXTRACTION & CONSISTENCY CHECK (Right — ~900px)       |
| ----------------------------------------- | ----------------------------------------------------- |
| Privacy note: Owner names auto-redacted.  | Extracted Fields [Unverified / Confirmed Badge]       |
| +---------------------------------------+ | Locality | Survey No | Area | Land Type | Confidence  |
| | Drop Patta/Chitta PDF or image here   | | [ Confirm Extraction ]  [ Reject ]  [ Show on Map ]   |
| +---------------------------------------+ |                                                       |
| [      Upload & Extract (Primary)     ]   | > View Redacted OCR Text (collapsed)                  |
|                                           | ----------------------------------------------------- |
|                                           | CONSISTENCY CHECKLIST (Unified post-confirm check)    |
|                                           | Compares against latest Valuation inputs (or 3 fields)|
+-------------------------------------------+-------------------------------------------------------+
```
*When `Data & Notices (Admin / Ops)` sub-view is selected:*
- Displays an inner horizontal pill switcher (`Review Queue` | `Portal Monitor` | `Add Notice` | `Guideline Values`) plus a single compact Admin Key pill in the top-right. **Only ONE operational card is rendered at a time**, replacing the 1,481-line 4-card monolith.

- **Primary action:** `Upload & Extract` (in Document Check); contextual primary action per sub-tab in Data & Notices.
- **Collapsed by default:** Redacted OCR text, Admin/Ops sub-view, Add Notice form.
- **Required states:** *Loading* (OCR progress spinner / queue skeleton), *Empty* (no file uploaded yet; empty queue state per filter), *Error* (file size/type validation, 409 conflict sync, 401/429 cooldown timer), *Offline* (disabled upload/actions + offline notice).

---

## 3. Global Elements

| Global Element | Placement | Behaviour & Data Source |
|---|---|---|
| **Navigation** | Top-left/center of single 56px sticky header | 5 tabs (`Explore`, `Valuate`, `Compare`, `What-If`, `Verify`). Active tab uses `#1F6F54` bottom indicator or solid forest pill. Never wraps at `1366px`; collapses to compact horizontal scroll or menu below `768px`. |
| **Data-Mode Indicator** | Top-right pill in header (replaces persistent full-width banner + 6 `.demo-chip`s) | Reads `/api/v1/report/meta` (`data_mode`: `synthetic` / `real` / `mixed`). **Amber** (`#FEF3C7` / `#92400E`) for `Synthetic Demo Data`, **Terracotta-tinted** for `Mixed Data`, **Forest Green** for `Real Verified Data`. Clicking opens a concise provenance summary popover. |
| **Backend Status / Offline Indicator** | Top-right compact dot + label next to Data-Mode Pill | Polls `GET /api/health` (30s + manual refresh click). Green dot `Online`, Amber `Degraded`, Red `Offline`. When offline, triggers a slim global offline strip with `Retry` and sets global connectivity context so all forms disable submits gracefully. |
| **Evidence Key** | Top-right `Evidence Key` button in header (and footer of Printable Report) | Opens a clean 360px right-hand slide-over drawer grouping the 13 evidence kinds into 3 clear buckets (*Model & Rules*, *Project & Portal Sources*, *User & Documents*). Only shows kinds actually used in the app (removing unused `asking_observed` until real asking-price data exists). |

---

## 4. Placement of the Three Planned 3D Views & 2D Fallbacks

*Hardware constraint (Dell 15, no dedicated GPU):* All 3D bundles (`three` / `@react-three/fiber` or pure lightweight `three`) must be **dynamically imported (`React.lazy`) only when the user clicks a 3D toggle**, capped at `devicePixelRatio <= 1.5`, rendered on-demand (no continuous 60fps spin loop), with automatic WebGL-unavailable detection falling back seamlessly to 2D.

| # | 3D View | Where It Sits | Default Mode | 2D Fallback (Always Available) | Data Required (from A7 Gaps) |
|---|---|---|---|---|---|
| **1** | **Madurai Price-Column View** | `Explore` main canvas (`2D Map \| 3D Columns` toggle in top toolbar) | **2D Map** (fast initial load) | Existing 2D Leaflet map with 18 locality markers & colour-coded price circles | `GET /localities` needs `is_synthetic`, `coords_verified`, and per-`land_type` price breakdown. Anchored at centroids (no polygons exist). |
| **2** | **Plot Model** *(area + road width)* | `Valuate` → Results → `Plot & Area 3D` sub-tab (left card, `2D Footprint \| 3D Plot` toggle) | **2D Footprint** (or lazy 3D on tab click) | Clean 2D scaled SVG top-down plot rectangle + adjacent road strip with exact `area_sqft` and `road_width_ft` dimensions + *"Schematic footprint"* caption | Uses `area_sqft` & `road_width_ft` (no frontage/depth/shape exists; must label schematic proportions clearly). |
| **3** | **Nearby Projects Around Plot** | `Valuate` → Results → `Plot & Area 3D` sub-tab (right card, `2D Radar \| 3D Context` toggle) | **2D Radar / Mini-Map** | 2D concentric distance-ring diagram (1 km / 3 km / 5 km) or mini Leaflet map plotting nearby projects with distance, stage, and provenance badges | **Requires new backend endpoint** (e.g. `GET /api/v1/infrastructure/projects/nearby?lat=&lng=&radius_km=5`) returning `latitude`, `longitude`, `distance_km`, `impact_radius_km`, `project_type`, `status`, and provenance fields. |

---

## 5. Design-System Primitives Needed (Phase 2)

No code yet — behaviour and responsibilities only:

1. **`AppShell` & `TopNav`**: Single-row 56px sticky header with brand mark, 5 nav items, Data-Mode pill, Health pill, and Evidence Key trigger; handles responsive collapse below 768px and global offline strip.
2. **`PageLayout` (Split / Canvas / Stacked)**: Standardized 1366px grid templates (`360px` left rail + fluid workspace for Valuate/What-If; full-bleed canvas + slide-over drawer for Explore; centered max-width stack for Compare/Verify).
3. **`Card` & `MetricStat`**: Crisp `#FFFFFF` surface with `1px solid #E2D9C8` border, zero drop-shadow clutter, tabular numerals (`font-variant-numeric: tabular-nums`), label, primary value, optional sub-value, and inline provenance slot.
4. **`Button`**: Four clear variants (`primary` forest `#1F6F54`, `secondary` sand outline, `accent` terracotta `#C4622D` for destructive/warning actions, `ghost`), built-in loading spinner state, disabled offline state.
5. **`FormField`, `Select`, `NumberInput`, `SegmentedControl`, `Checkbox`**: Consistent labels, inline unit suffixes (`sq ft`, `ft`, `₹/sq ft`), inline validation messages, and accessible focus rings.
6. **`ProvenanceBadge`**: Row-driven evidence pill replacing hardcoded badges; maps exact API provenance fields (`is_synthetic`, `is_sample`, `source_is_official`, `review_status`, `provenance_kind`) to the palette (amber reserved strictly for synthetic/seeded).
7. **`Drawer` & `Accordion`**: Right-hand slide-over panel (Locality Inspector, Evidence Key, Advanced 24-field Overrides) and collapsible sections (Comparables, Assumptions, Redacted OCR) to enforce progressive disclosure.
8. **`SubTabs`**: Lightweight segmented/underline tab bar for results sub-views (`Summary`, `Why (SHAP)`, `Plot & Area 3D`, `Comparables`) and Admin Ops sub-views.
9. **`DataTable`**: Responsive table with sticky header, right-aligned tabular numbers, built-in empty row state, and clean horizontal scroll indicator when narrow.
10. **`StateBanner` (`LoadingSkeleton`, `EmptyState`, `ErrorBanner`, `OfflineBanner`)**: Unified, non-technical feedback states with optional `Retry` action and monochrome SVG icons (zero emojis).
11. **`ViewModeToggle` (`2D | 3D`) & `WebGLBoundary`**: Standard toggle + error/capability boundary that lazy-loads 3D chunks and gracefully falls back to the 2D component on WebGL failure or low-power devices.

---

## 6. Risks & What to Cut If Time Runs Short

| Risk | Severity | Mitigation |
|---|---|---|
| **Dell 15 (no dedicated GPU) sluggishness with 3D** | High | Lazy-load 3D only on toggle; cap pixel ratio ≤ 1.5; render on-demand (invalidate on orbit/input change, no 60fps loop); keep 2D as default. |
| **3D Nearby Projects blocked by missing backend coordinates/endpoint** | High | Add `latitude`, `longitude`, `impact_radius_km` to `/infrastructure/projects` and add `/projects/nearby` in the Contract phase *before* 3D work starts. |
| **Real-data transition breaks hardcoded synthetic badges** | Medium | Enforce row-driven `ProvenanceBadge` + dynamic `data_mode` in `/report/meta` during Connectivity/Contract phases. |
| **Monolithic `NoticesPanel` (1,481 LOC) regressions during rewrite** | Medium | Preserve all existing admin/review endpoints and split into 4 focused sub-components (`ReviewQueue`, `PortalMonitor`, `AddNoticeForm`, `GuidelineManager`) with tests. |

**Priority Cut List (if time runs short, cut in this order):**
1. **Cut first:** 3D View #3 (*Nearby Projects Around Plot* in 3D) — the 2D distance-ring/mini-map fallback communicates distance, direction, and provenance just as clearly with zero GPU overhead.
2. **Cut second:** 3D View #2 (*Plot Model* in 3D) — since only `area_sqft` and `road_width_ft` exist (no frontage/depth/setback), a crisp 2D scaled SVG footprint is honest and fast.
3. **Cut third:** `Guideline Values` CSV upload UI in `Verify → Data & Notices` — CLI script `ingest_guideline_paste.py` already works; keep read-only guideline display in 3-Way Comparison.
4. **Never cut:** Unified `Valuate` screen (eliminating duplicate ReliabilityCard + dead SHAP Base Value card), single-row 5-tab `AppShell`, global `Data-Mode` & `Offline` connectivity layer, and row-driven `ProvenanceBadge`.

---

## 7. Honest Critique of Your Planned Phase Order

**Your planned order:**
`2: Design system + shell` → `3: Connectivity layer` → `4–7: Real-data readiness (contract, importer, source switch, retrain-and-compare)` → `8–10: Screen rewrites` → `11–13: 3D` → `14: Hardening`

### What Works Well
- **Putting 3D (Phases 11–13) near the end before Hardening (Phase 14) is the right call.** On a laptop without a dedicated GPU, 3D is the highest-risk, lowest-essentiality work; placing it after screen rewrites guarantees a complete, polished 2D product even if 3D scope is trimmed.
- **Putting the Data Contract (Phase 4) before Screen Rewrites (Phases 8–10) is smart** — screens shouldn't be rewritten twice once provenance fields and 3D coordinates are added to API responses.

### Two Specific Disagreements & Proposed Adjustments

1. **Swap or merge Phase 2 (Design System + Shell) and Phase 3 (Connectivity Layer):**
   - *Problem:* The new `AppShell` needs `DataModeIndicator` (from `/report/meta`) and global `Offline` state (from `/health` + network errors). If you build the shell before the connectivity layer, you will wire temporary state in Phase 2 and rewrite it in Phase 3.
   - *Recommendation:* Do **Phase 2: Connectivity Layer + Data/API Contract** (typed client, global health/offline context, fix duplicate mount fetches, remove unused `axios`, add missing API provenance + project coordinates/nearby endpoint), **then Phase 3: Design System + Shell** wired directly to the final connectivity layer.

2. **Split Real-Data Readiness (Phases 4–7) around Screen Rewrites:**
   - *Problem:* Running all four real-data phases (contract, importer, source switch, retrain-and-compare) *before* rewriting a single screen means ~4 phases of backend-only work with zero visible UI progress, and any delay in collecting real Madurai parcel/guideline data could stall the frontend redesign indefinitely.
   - *Recommendation:* Keep **Contract + API Provenance/3D Fields (Phase 4)** *before* Screen Rewrites so the rewritten UI is 100% real-data-ready from day one (reading per-row `is_synthetic`, `source_is_official`, `data_mode`). Then run **Screen Rewrites (Phases 5–7)** while the contract is fresh, followed by **Real-Data Importer, Source Switch & Retrain-and-Compare (Phases 8–10)** — which will then immediately light up the already-redesigned UI with zero frontend code changes, proving your core architectural goal!

**Recommended Revised Order:**
`2: Connectivity layer + API/Provenance/3D contract` → `3: Design system + AppShell` → `4–6: Screen rewrites (Explore, Valuate, Compare/What-If/Verify)` → `7–9: Real-data importer, source switch, retrain-and-compare` → `10–12: 3D views (lazy-loaded with 2D fallbacks)` → `13: Hardening & final visual QA`.
