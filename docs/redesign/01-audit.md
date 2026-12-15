# Frontend, Connectivity & Data-Readiness Audit (`01-audit.md`)

**Date:** 2026-12-15
**Branch:** `docs/redesign-audit` (branched from `main` @ `9239682`, which includes `fix/notice-provenance-ui` commits `3497857` and `10ccc2c`)
**Scope:** Read-only code, schema, build, test, and live-browser audit of `frontend/` and `backend/`. Zero app code, dependency, or test changes made.

---

## A1. Screen Inventory

**Routing & State Management Reality Check:**
- **Router:** None (`react-router-dom` is not installed). Navigation is local React state (`activeTab`, `reportOpen`) in `frontend/src/App.jsx`.
- **Redux & Recharts:** **Neither is installed nor used** in `frontend/package.json`. All state is local React hooks (`useState`, `useEffect`, `useCallback`, `useMemo`, `useRef`) plus one custom hook (`src/hooks/useParcelLocationForm.js`).
- **Modals:** 0 traditional modals exist.

| # | Screen / Surface | Type | File(s) | Purpose | API Calls (Method + Path) | State Mgmt (Redux Slices) | Interactive Controls (Count & Breakdown) |
|---|---|---|---|---|---|---|---|
| 0 | **Global Shell** | Shell / Header / Nav / Collapsible Bar | `src/App.jsx`, `src/components/EvidenceKey.jsx`, `src/components/HealthBadge.jsx` | Demo banner, collapsible 13-kind Evidence Key, API/DB health pill, 7-tab switcher | `GET /api/health` (mount + 30s poll + click), `GET /api/v1/localities`, `GET /api/v1/infrastructure/projects` | None (React `useState`) | **9** (1 Evidence Key toggle, 1 health refresh `↻`, 7 tab buttons; +13 focusable badge spans when key open) |
| 1 | **Madurai Map** (`map`, default) | Tab 1 | `src/components/MaduraiMap.jsx` | Interactive Leaflet map of 18 Madurai locality pins + "Valuate a point" pin-drop mode | None directly (consumes `App` state) | None (React `useState` + lifted props) | **20+** (1 `Valuate a point` toggle, 18 locality markers, 1 map-click handler in pin mode, Leaflet zoom `+`/`−`) |
| 1a | **Locality Side Panel** | Slide-in Aside (Map) | `src/components/SidePanelLocality.jsx` | Selected locality synthetic avg rate, urban/rural label, coords, linked projects | None | None (props) | **1 + 2N** (1 close `×`; per project: 1 external link + 1 `Simulate in What-If →`) |
| 1b | **Pin Valuation Panel** | Bottom Panel (Map) | `src/components/PinValuationPanel.jsx`, `ThreeWayComparison.jsx`, `ReliabilityCard.jsx` | Valuate an arbitrary dropped `(lat, lng)` pin | `POST /api/v1/valuation/pin` | None (React `useState`) | **6** (1 select, 3 number inputs, `Clear pin`, `Valuate this point`) |
| 2 | **Valuation & Fair Price** (`valuation`) | Tab 2 | `src/components/ValuationPanel.jsx`, `ParcelLocationInputs.jsx`, `ReliabilityCard.jsx`, `ThreeWayComparison.jsx` | Predict parcel price/sq ft & total; run Fair-Price check with conformal ranges, 3-way comparison, reliability/comparables, SHAP summary; open report | `GET /api/v1/localities/{id}/context`, `POST /api/v1/valuation/predict`, `POST /api/v1/valuation/fair-price` | None (`useParcelLocationForm` + `useState`) | **9 base (+24+ advanced)** (2 selects, 3 number inputs, 4 buttons: `Create report`, `Advanced (24)`, `Predict Valuation`, `Check Fair Price`; conditional `Autofill from Patta/Chitta`, `Reset all`, 24 inputs + 24 resets) |
| 3 | **Compare Plots** (`compare`) | Tab 3 | `src/components/ComparePlotsPanel.jsx`, `ThreeWayComparison.jsx`, `ReliabilityCard.jsx`, `ErrorNotice.jsx` | Side-by-side Plot A vs Plot B estimates, conformal overlap, grouped SHAP deltas, 3-way check, reliability | `POST /api/v1/valuation/compare` | None (React `useState`) | **11** (2×[2 selects + 3 number inputs] + 1 `Compare Plots` button) |
| 4 | **SHAP Explanation** (`explanation`) | Tab 4 | `src/components/ExplanationPanel.jsx`, `ParcelLocationInputs.jsx` | Per-parcel LightGBM TreeExplainer SHAP contribution bars & table | `GET /api/v1/localities/{id}/context`, `POST /api/v1/valuation/fair-price` (hardcoded asking=8000, tol=10) | None (`useParcelLocationForm` + `useState`) | **6 base (+24+ advanced)** (2 selects, 2 number inputs, `Advanced (24)`, `Explain Parcel (SHAP)`; +24 inputs/resets in drawer) |
| 5 | **What-If Simulator** (`simulator`) | Tab 5 | `src/components/SimulatorPanel.jsx` | Rule-based Low/Base/High infrastructure scenario overlay + optional custom hypothetical project | `POST /api/v1/simulation/scenarios` | None (React `useState` + `prefill` prop) | **5 base (+4 hypo + 4 post-result)** (Locality select, Plot Area, 2 checkboxes, `Run Scenario Overlay`; +4 hypo inputs; +3 scenario cards + 1 `<details>` toggle) |
| 6 | **Patta / Chitta** (`documents`) | Tab 6 | `src/components/DocumentsPanel.jsx`, `ScreeningChecklist.jsx` | Image/PDF English OCR, owner-line redaction, Confirm/Reject review, map fly-to, consistency screening checklist | `POST /api/v1/documents/upload`, `POST /api/v1/documents/{id}/review`, `GET /api/v1/documents/{id}` (on 409), `POST /api/v1/documents/{id}/screen` | None (React `useState` + lifted props) | **6 base (+4 post-upload + 1–4 post-confirm)** (file input, 2 selects, 2 text inputs, `Upload & Extract`; +4 review/text/map buttons; +`Compare` button & optional 3 inputs) |
| 7 | **Projects & Notices** (`notices`) | Tab 7 | `src/components/NoticesPanel.jsx` (1,481 LOC), `ErrorNotice.jsx` | 4-card admin/review workspace: (A) Portal Monitor, (B) Review Queue, (C) Add Real Notice, (D) Approved & Seeded Projects | `GET/POST /api/v1/infrastructure/scrape/run(s)`, `GET/POST /api/v1/infrastructure/notices`, `GET/PATCH /notices/{id}`, `POST /notices/{id}/approve\|reject`, `GET /api/v1/infrastructure/projects` | None (30+ `useState` hooks in 1 file) | **13 base + per-row/collapsible** (Admin key input, Card A: 2 + links, Card B: 7 + 4–6 per notice up to 20 rows, Card C: 1 toggle + 9 form controls, Card D: 4 + 2 per project) |
| 8 | **Valuation Report** (`reportOpen`) | Full-view Overlay | `src/components/ValuationReport.jsx`, `ReliabilityCard.jsx`, `ThreeWayComparison.jsx`, `ErrorNotice.jsx` | Printable A4 valuation report combining latest valuation, scenario, screening, evidence key, and metadata | `GET /api/v1/report/meta` | None (React `useState` + lifted snapshots) | **2** (`Back to Valuation`, `Print / Save as PDF`) |

---

## A2. Clutter Inventory

### Per-Screen Clutter Matrix

| Screen | Inputs Visible at Once | Cards / Sub-Sections Visible | Repeated Elements | Redundant / Developer / Filler Copy | Badges Visible | Hardcoded Values Shown or Sent |
|---|---|---|---|---|---|---|
| **Global Shell** | 0 | 4–5 stacked top chrome bars (~280px of 768px viewport; 7 tabs wrap to **2 rows** at 1366px) | Demo disclaimer repeated in top banner AND `.demo-chip` inside 6 tabs | Subtitle + demo banner + Evidence Key helper text all stacked before content | 1 health pill (+13 badges when key expanded) | Hardcoded `"Demo data: synthetic parcels and projects..."` banner |
| **Projects & Notices** | 3–4 base; **12+ with Add form** + up to **20 inline locality selects** | 4–5 stacked major cards (Admin bar + Portal Monitor [6 metrics] + Review Queue [up to 20 cards] + Add Notice + Projects grid) | Locality `<select>` appears **3 separate times**; `PROJECT_TYPES`/`STATUSES` redefined with different keys than `SimulatorPanel` | Empty-state copy mentions PowerShell `scripts\reset_demo.ps1` and `data/seed/infrastructure_projects.json`; emoji `↗️` icons next to portal links | Up to **7 badges per notice card**, 4 on monitor run, 5 per project | `PAGE_SIZE=20`, 16 types, 6 statuses, `BLOCKED_SAMPLE_HOSTS` |
| **Valuation & Fair Price** | **5** base (**29** with Advanced drawer) | Auto-derived 7-landmark card + Predict result box + Fair-Price form + Fair-Price result box (~10+ sub-cards) | **`ReliabilityCard` & Comparable Parcels (5) table rendered TWICE** on the same screen when both Predict & Fair-Price run; `ParcelLocationInputs` duplicated with SHAP tab | `.demo-chip` repeats top banner; calibration note + synthetic disclaimer + helper prose | Up to **16+ `EvidenceBadge`s** + verdict + reliability chips | `askingPrice="8500"`, `DEFAULT_PARCEL_FEATURES` (29 Simmakkal defaults), fallback `"Simmakkal"`, fallback date `"2026-10-01"` |
| **Compare Plots** | **10** (2×5 identical columns) | 2 input fieldsets + Summary (3 metrics + SHAP deltas) + 2×(2 metrics + 3-Way + Reliability/Comparables) = **~15+ sub-cards** | Plot A and Plot B duplicate 5-field forms, 2-card metrics, 3-Way, and Reliability tables (tables overflow horizontally inside 2-col cards at 1366px) | Exposes raw API path `POST /api/v1/valuation/compare` in intro copy; `.demo-chip` | ~12+ `EvidenceBadge`s | Default area `"1500"`, `landType="residential"`, static `MADURAI_LOCALITIES` |
| **Patta / Chitta** | **5** base (**8** if ScreeningChecklist shows inline inputs) | Privacy banner + Upload box + Optional compare fieldset + Extracted Fields (confidence bar + 2 warnings + 4 metrics + OCR toggle) + ScreeningChecklist | **Two overlapping "compare with what I entered" forms** on the same tab (upload-time fieldset + post-confirm `ScreeningChecklist`) | Privacy banner + helper prose + `.demo-chip` | 2–3 badges + confidence bar | `MAX_UPLOAD_BYTES=10MB`, `LOW_CONFIDENCE=0.5`, `"industrial"` option absent from valuation forms |
| **What-If Simulator** | **4** base (**8** with hypothetical project) | Form + ML Baseline + 3 scenario cards + Per-Project Contributions table + Assumptions `<details>` + snapshot disclosure + disclaimers | Project types/statuses duplicated from `NoticesPanel` | Exposes raw API path `POST /api/v1/simulation/scenarios` in intro copy; `.demo-chip` | 2 header badges + 1–2 per project row | `localityId="1"`, `"Hypothetical project"`, `"metro_or_rail"`, `"tendered"`, `"1.5"` |
| **SHAP Explanation** | **4** base (**28** with Advanced drawer) | Form + 7-landmark card + 2 metric cards + horizontal bar chart + table | Entire `ParcelLocationInputs` form duplicated from Valuation tab | Exposes raw path `/api/v1/valuation/fair-price`; **placeholder metric card literally prints `"Base Value: Not returned by /api/v1/valuation/fair-price"`** | 3–4 badges + `.demo-chip` | Hardcoded `asking_price_per_sqft: 8000, tolerance_pct: 10` |
| **Madurai Map** | **0** base (**4** in `PinValuationPanel`) | Map + optional `SidePanelLocality` (Leaflet popup slightly tucks behind side panel at 1366px) + optional `PinValuationPanel` | `PinValuationPanel` duplicates Valuation/Fair-Price form, 3-Way Comparison, and ReliabilityCard below map | Minimal | 2–8 badges when side panel / pin panel open | `MADURAI_CENTER`, `DEFAULT_ZOOM=12`, `areaSqft="1500"`, `"Default 30 ft"` |
| **Valuation Report** | 0 | Up to 10–11 print sections (mixed numbered `1–3` and unnumbered sections) | Repeats Evidence Key & disclaimers | `.demo-chip` repeats top banner | 8–10+ badges | Hardcoded evidence kinds in key |

### Top 5 Most Cluttered Screens (Ranked)

| Rank | Screen | Primary Reasons |
|---|---|---|
| **1** | **Projects & Notices** (`NoticesPanel.jsx`) | 1,481-line monolith, 30+ state variables, 4–5 stacked admin/buyer cards, 3 duplicated locality selects, up to 7 badges per notice, up to 20 inline selects, developer CLI copy (`scripts\reset_demo.ps1`). |
| **2** | **Valuation & Fair Price** (`ValuationPanel.jsx`) | Two separate forms + two separate result stacks that duplicate `ReliabilityCard` + Comparable Parcels table, 5→29 inputs, 7-landmark card, and 16+ badges at once. |
| **3** | **Compare Plots** (`ComparePlotsPanel.jsx`) | 10 visible inputs expanding into ~15+ sub-cards/tables; Comparable Parcels tables overflow horizontally inside the 2-column grid at 1366×768. |
| **4** | **Patta / Chitta** (`DocumentsPanel.jsx` + `ScreeningChecklist.jsx`) | Two overlapping user-comparison mechanisms on one screen, 5→8 inputs, privacy callout + confidence bar + 2 warnings + 4 metric cards + OCR box + checklist. |
| **5** | **What-If Simulator** (`SimulatorPanel.jsx`) | 4→8 inputs, baseline card, 3 clickable scenario cards, multi-chip contributions table, assumptions table, snapshot disclosure, and multi-bullet disclaimers. |

---

## A3. Backend Connectivity Audit

**Live Verification Summary (Backend `127.0.0.1:8001` + Frontend `localhost:5173`):**
- Header reported `API: ONLINE | DB: Connected (sqlite)`.
- **0 failed HTTP requests (4xx/5xx)** and **0 console errors** observed across all read-only flows.
- **0 dead buttons** found in code or live click-through.
- **Offline handling gap:** `src/api/client.js` attaches `err.isNetworkError = true` on `fetch()` failure, but only **4 components** (`HealthBadge`, `MaduraiMap`, `SidePanelLocality`, `ComparePlotsPanel`) have explicit offline UI states/fallbacks. All other components rely on generic `catch (err) { setError(err.message); }`.

### Control-by-Control Connectivity Matrix

| Component | Control | API Call / Action | Loading | Empty | Error | Offline (Explicit) |
|---|---|---|---|---|---|---|
| `HealthBadge` | `↻` Refresh / 30s poll | `GET /api/health` | Yes | N/A | Yes | **Yes** (`OFFLINE` pill) |
| `App` | Mount + health recovery | `GET /api/v1/localities`, `GET /api/v1/infrastructure/projects` | Partial (no shell spinner) | Yes | Yes | **Yes** (static fallback on map) |
| `MaduraiMap` | 18 Locality markers, `Valuate a point`, canvas click | Local selection / pin drop | N/A | N/A | Yes (`localitiesError`) | **Yes** (18 static centroids) |
| `SidePanelLocality` | `×`, external link, `Simulate in What-If →` | Local / external | N/A | Yes (0 projects msg) | N/A | **Yes** (`API offline` labels) |
| `PinValuationPanel` | `Valuate this point` | `POST /api/v1/valuation/pin` | Yes | Yes | Yes (`out_of_coverage` callout) | No (generic catch) |
| `ParcelLocationInputs` | Locality `<select>` | `GET /api/v1/localities/{id}/context` | Yes | Yes | Yes | No (falls back to readonly `"Simmakkal"`) |
| `ValuationPanel` | `Predict Valuation` | `POST /api/v1/valuation/predict` | Yes | Yes | Yes | No (generic catch) |
| `ValuationPanel` | `Check Fair Price` | `POST /api/v1/valuation/fair-price` | Yes | Yes | Yes | No (generic catch) |
| `ValuationPanel` | `Autofill from Patta/Chitta`, `Create report` | Local (+ `/context` if locality changes) | Yes (context) | N/A | Yes (context) | No |
| `ComparePlotsPanel` | `Compare Plots` | `POST /api/v1/valuation/compare` | Yes | Yes | Yes (per-plot + general) | **Yes** (`ErrorNotice` + static list) |
| `ExplanationPanel` | `Explain Parcel (SHAP)` | `POST /api/v1/valuation/fair-price` | Yes | **No** (renders empty `<tbody>`) | Yes | No (generic catch) |
| `SimulatorPanel` | `Run Scenario Overlay` | `POST /api/v1/simulation/scenarios` | Yes | Yes | Yes | No (generic catch) |
| `DocumentsPanel` | `Upload & Extract` | `POST /api/v1/documents/upload` | Yes | Yes | Yes (client + API) | No (generic catch) |
| `DocumentsPanel` | `Confirm Extraction` / `Reject` | `POST /api/v1/documents/{id}/review` (+ `GET` on 409) | Yes | N/A | Yes (409 sync) | No (generic catch) |
| `ScreeningChecklist` | `Compare with my valuation inputs` | `POST /api/v1/documents/{id}/screen` | Yes | **No** (no empty `checks` msg) | Yes | No (generic catch) |
| `NoticesPanel` (A) | `Run check now` + `Preview only` | `POST /api/v1/infrastructure/scrape/run` + `GET .../scrape/runs` | Yes | Yes | Yes (401/409/429 timer/422) | No (generic catch) |
| `NoticesPanel` (B) | Status pills, `Show sample`, pagination | `GET /api/v1/infrastructure/notices` | Yes | Yes | Yes | No (generic catch) |
| `NoticesPanel` (B) | `Show full text` | `GET /api/v1/infrastructure/notices/{id}` | Yes | N/A | Yes | No (generic catch) |
| `NoticesPanel` (B) | `Save locality`, `Approve`, `Reject` | `PATCH /notices/{id}`, `POST /notices/{id}/approve\|reject` | Yes | N/A | Yes | No (generic catch) |
| `NoticesPanel` (C) | `Stage notice for review` | `POST /api/v1/infrastructure/notices` | Yes | N/A | Yes (client + 422 field errors) | No (generic catch) |
| `NoticesPanel` (D) | Source pills, Locality filter, `Retry` | Local filter / `GET /api/v1/infrastructure/projects` | Yes | Yes | Yes (`Retry` btn) | No (generic catch) |
| `ValuationReport` | Mount / `Print / Save as PDF` | `GET /api/v1/report/meta` / `window.print()` | Yes | Yes (no-valuation guard) | Yes (`metaError`) | No (generic catch) |

### Route Cross-Check (26 Backend Endpoints vs 22 Active Frontend Calls)

| Category | Endpoints | Notes |
|---|---|---|
| **UI calls with NO matching backend route** | **0** | All 22 active frontend API calls map to valid FastAPI routes. |
| **Backend endpoints NEVER used by the UI (4)** | `POST /api/v1/simulation/infra-uplift`<br>`GET /api/v1/guideline-values`<br>`POST /api/v1/guideline-values`<br>`POST /api/v1/guideline-values/import` | `simulateInfraUplift` is exported in `client.js:188` but never called. All 3 guideline-values endpoints have zero UI surface (blocking real TNREGINET/SRO data management from the app). |
| **Unused code / dead helpers** | `axios` in `package.json`, `provenanceLabel` in `SidePanelLocality.jsx` & `NoticesPanel.jsx`, `asking_observed` in `evidenceKinds.js` | Dead code/dependencies to clean up in Phase 2/3. |

---

## A4. Data-Source Labelling Audit

### Evidence Kinds Defined (`src/data/evidenceKinds.js` — 13 Kinds)
`synthetic`, `ml_estimate`, `rule_based`, `seeded_project`, `user_entered`, `doc_unverified`, `doc_confirmed`, `notice_pending`, `notice_approved`, `news_note`, `system_log`, `official_lookup`, `asking_observed` *(defined & shown in `EvidenceKey`, never used on any data surface)*.

### Badge Provenance Audit Across Surfaces (8 Views + Global Key)

| Surface / Component | Badges Rendered | Read from Row / API Data or Assumed by Screen? | Synthetic-as-Real or Real-as-Synthetic Risk |
|---|---|---|---|
| `App.jsx` & 6 tab `.demo-chip`s | Demo synthetic banners | **Assumed (hardcoded)** | Real data loaded later will still display `"Demo data: synthetic parcels and projects"`. |
| `MaduraiMap` / `SidePanelLocality` | Locality Avg Rate (`synthetic`), Urban/Rural (`rule_based`), Coords (**no badge**) | **Assumed** for locality stats; **Read from API** for linked projects (`source_kind`, `source_is_official`) | Offline static centroids (`MADURAI_LOCALITIES`) render without any badge; any project with `source_kind !== "approved_notice"` is assumed `"seeded_project"`. |
| `ValuationPanel` / `ParcelLocationInputs` | Predicted/Total (`ml_estimate`), Asking (`user_entered`), Verdict/Ranges (`rule_based`), Context/Shares (`synthetic`), Snapshot (`seeded_project`) | **Assumed (hardcoded)** on every badge | Hardcoded `"synthetic"` and `"2026-10-01"` snapshot fallback ignore future real datasets. |
| `PinValuationPanel` | Verdict/Estimate/Ranges (hardcoded); Derived Context (`landmarks`, `project_snapshot`) | **Read from API** for `derived_context.provenance` (with fallback); **Assumed** for estimate/verdict | Safe today, but top-level estimate still assumes synthetic training data. |
| `ThreeWayComparison` (Valuation, Pin, Compare, Report) | Guideline (`official_lookup` vs `user_entered`), Asking (`user_entered`), ML (`ml_estimate`) | **Partially read:** checks `guideline.has_source_url` only | **High risk:** Checks `has_source_url`, NOT `source_is_official`. Any non-official URL gets badged `"Official source, manually collected"`, while a real DB guideline row without a URL gets mislabelled `"User input"`. |
| `ReliabilityCard` (Valuation, Pin, Compare, Report) | Reliability (`rule_based`), Comparable Parcels (`synthetic`) | **Assumed (hardcoded)** — ignores `comparables.items[].is_synthetic` returned by API! | When real comparables exist, they will still be badged `"Synthetic data"`. |
| `SimulatorPanel` | Baseline (`ml_estimate`), Overlay (`rule_based`), Project contributions (`provenance_kind`) | **Read from API (whitelisted to 5 kinds)** for contributions | `VALID_EVIDENCE_KINDS` omits `user_entered` and `official_lookup`; a user hypothetical project falls back to `"seeded_project"`. |
| `DocumentsPanel` / `ScreeningChecklist` | Extracted Fields (`doc_confirmed` / `doc_unverified`), Checklist (`rule_based`) | **Read from API** (`doc.review_status`) | Rejected documents (`review_status === "rejected"`) are mislabelled `doc_unverified` ("not yet confirmed"). |
| `NoticesPanel` | Portal Monitor (`system_log`), Review Queue (`is_sample`, `review_status`, `source_is_official`), Projects (`source_kind`, `source_is_official`) | **Read from API** | Rejected real notices (`review_status === "rejected"`) are mislabelled `notice_pending` ("Unreviewed notice"). |
| `ValuationReport` | Section badges + Report Evidence Key | **Assumed** per section; key checks `guideline.has_source_url` | Key unconditionally lists `ml_estimate`, `rule_based`, `synthetic` even if sections are omitted. |

### API Responses Carrying Origin / Source Info Today

| Endpoint | Provenance / Origin Fields Returned | Missing for Full Row-Level Honesty |
|---|---|---|
| `GET /api/v1/localities` | **None** | `is_synthetic`, `coords_verified`, `data_source` |
| `GET /api/v1/localities/{id}/context` | `as_of_date`, `note` | `is_synthetic`, `provenance` |
| `POST /api/v1/valuation/predict`, `/fair-price`, `/compare` | `comparables.items[].is_synthetic`, `guideline.has_source_url`, `guideline.as_of_date` | Top-level `model_data_origin` (`synthetic`/`real`/`mixed`), `guideline.source_is_official`, `guideline.source_note` |
| `POST /api/v1/valuation/pin` | `derived_context.provenance`, `comparables.items[].is_synthetic`, `guideline.has_source_url` | Top-level `model_data_origin`, `guideline.source_is_official` |
| `GET /api/v1/report/meta` | `is_synthetic_training_data` (hardcoded `True`), `trained_on`, `project_snapshot_as_of_date`, `guideline_as_of_range` | Dynamic `data_mode` (`synthetic`/`real`/`mixed`) derived from active dataset/model metadata |
| `POST /api/v1/simulation/scenarios` | `contributions[].provenance_kind`, `in_model_snapshot`, `assumptions_used[].source_note` | `is_synthetic`, `source_url`, `source_is_official` |
| `GET /api/v1/infrastructure/projects` | `source_authority`, `verified`, `is_synthetic`, `provenance_status`, `source_url`, `source_is_official`, `source_kind` | `latitude`, `longitude`, `impact_radius_km` (needed for 3D) |
| `GET/POST/PATCH /api/v1/infrastructure/notices*` | `source_name`, `source_url`, `source_is_official`, `review_status`, `is_sample`, `extracted_at`, `published_date` | Complete |
| `GET/POST /api/v1/guideline-values` | `source_url`, `source_note`, `as_of_date`, `is_sample`, `created_at` | `source_is_official`, structured `source_name` |
| `POST/GET /api/v1/documents*` | `upload_timestamp`, `review_status` | `is_sample` (if demo docs ever seeded) |

---

## A5. Performance Baseline

| Metric | Current Measurement | Notes |
|---|---|---|
| **Vite Build Output** (`vite v6.4.6`, 97 modules, 4.81s) | `dist/index.html`: **0.45 kB** (gzip `0.30 kB`)<br>`dist/assets/index-A2KivSEg.css`: **60.34 kB** (gzip `14.46 kB`)<br>`dist/assets/index-DPjk4pUS.js`: **437.49 kB** (gzip `127.61 kB`) | **1 monolithic JS chunk** — zero code splitting. |
| **Heaviest Dependencies** (`package.json`) | `react` (`18.3.1`), `react-dom` (`18.3.1`), `leaflet` (`1.9.4`), `react-leaflet` (`4.2.1`), `axios` (`1.7.9`, **unused**) | No Redux, no Recharts. `axios` is dead weight in `package.json`. |
| **Code Splitting / Lazy Loading** | **None** (`0` uses of `React.lazy`, `Suspense`, or dynamic `import()`) | All 18 components + Leaflet + 1,481-line `NoticesPanel` load upfront. |
| **3D Libraries Installed** | **None** (no `three`, `@react-three/fiber`, `mapbox-gl`, `deck.gl`, etc.) | Must be lazy-loaded via dynamic `import()` when introduced (Dell 15, no dedicated GPU). |
| **Initial Load Behaviour** | Fires **3 parallel requests** on mount (`GET /api/health`, `GET /api/v1/localities`, `GET /api/v1/infrastructure/projects`) + OSM map tiles + 30s health poll | Race condition: `HealthBadge` resolving healthy before `/localities` or `/projects` finish can trigger duplicate fetches via `handleBackendHealthy` (`App.jsx:78-85`). |

---

## A6. Screenshots Captured (`docs/redesign/screenshots/before/`)

Captured live at **1366×768** (plus **400×844** narrow viewport for Valuation) with FastAPI on `:8001` and Vite on `:5173`:

| # | Filename | Screen / State Captured | Viewport |
|---|---|---|---|
| 01 | `01-map-initial.png` | Initial load (`Madurai Map` + 2-row wrapping tabs + 4 top chrome bars) | 1366×768 |
| 02 | `02-evidence-key.png` | Expanded `Evidence key` (all 13 badge kinds) | 1366×768 |
| 03 | `03-map-locality-panel.png` | `Madurai Map` with `Simmakkal` side panel & Leaflet popup overlap | 1366×768 |
| 04 | `04-map-pin-form.png` | Dropped map pin + `Valuate Selected Point` form | 1366×768 |
| 05 | `05-map-pin-results.png` | Pin Valuation results (`₹3,801.59/sq ft`, reliability, comparables, context) | 1366×768 |
| 06 | `06-valuation-initial.png` | `Valuation & Fair Price` initial view | 1366×768 |
| 07 | `07-valuation-results.png` | `Valuation & Fair Price` after Predict + Fair-Price (duplicate ReliabilityCard) | 1366×768 |
| 08 | `08-valuation-results-lower.png` | `Valuation & Fair Price` lower results (3-Way, calibration, SHAP summary) | 1366×768 |
| 09 | `09-valuation-report.png` | Printable `Valuation Report` overlay | 1366×768 |
| 10 | `10-shap-initial.png` | `SHAP Explanation` initial view | 1366×768 |
| 11 | `11-shap-results.png` | `SHAP Explanation` results (including `"Base Value: Not returned..."` card) | 1366×768 |
| 12 | `12-compare-initial.png` | `Compare Plots` initial 10-input form | 1366×768 |
| 13 | `13-compare-results.png` | `Compare Plots` results (Simmakkal vs Goripalayam; table horizontal overflow) | 1366×768 |
| 14 | `14-simulator-initial.png` | `What-If Simulator` initial form | 1366×768 |
| 15 | `15-simulator-results.png` | `What-If Simulator` Low/Base/High scenario overlay & contributions | 1366×768 |
| 16 | `16-documents-initial.png` | `Patta / Chitta` initial view | 1366×768 |
| 17 | `17-notices-initial-empty-pending.png` | `Projects & Notices` initial view (Portal Monitor + empty Pending queue) | 1366×768 |
| 18 | `18-notices-all-notice9.png` | `Projects & Notices` (`All` filter showing notice #9 with repaired dates) | 1366×768 |
| 19 | `19-notices-expanded-notice9.png` | `Projects & Notices` with notice #9 expanded full text + projects list | 1366×768 |
| 20 | `20-notices-empty-rejected-and-add-form.png` | Empty `Rejected` queue state + expanded `Add a Real Notice` form | 1366×768 |
| 21 | `21-valuation-validation-error.png` | HTML5 validation error state (`Plot Area = 0`) | 1366×768 |
| 22 | `22-valuation-narrow-400px-top.png` | `Valuation & Fair Price` top chrome & form at narrow viewport | 400×844 |
| 23 | `23-valuation-narrow-400px-results.png` | `Valuation & Fair Price` results & scrollable comparables table at narrow viewport | 400×844 |

---

## A7. Facts Needed for 3D (Current Reality & Gaps)

| 3D Requirement | What Exists Today | Synthetic or Real? | Gaps to Close Before 3D |
|---|---|---|---|
| **Per-locality price** (for 3D Madurai price columns) | `GET /api/v1/localities` returns `avg_price_per_sqft` (mean across `app.state.parcels_df` loaded from `data/processed/parcels_with_projects.csv`). `POST /simulation/scenarios` returns LightGBM mean prediction per locality. | **100% synthetic** (derived from `ml/data_generation/localities.py` assumed base rates). | Mixes residential/commercial/agricultural into one mean; no `is_synthetic`, `parcel_count`, `median`, `min`/`max`, per-`land_type` price, or guideline median on `GET /localities`. |
| **Locality coordinates** (for 3D Madurai price columns) | `Locality` table (`localities`, 18 rows) & `GET /localities` return **centroid points only** (`latitude`, `longitude`, `zone_type`). All 18 have `coords_verified = False`. | Approximate reference centroids (`coords_verified=False`). | **No polygons/GeoJSON boundaries or radius** anywhere; `coords_verified` not exposed in API. (3D columns must anchor at centroids, not extruded polygons, unless boundaries are added.) |
| **Plot inputs** (for 3D plot model) | `area_sqft` and `road_width_ft` exist on `/predict`, `/fair-price`, `/pin`, `/compare`. | User-entered (defaults from locality typical values). | **No frontage, depth, aspect ratio, orientation/facing, corner-plot flag, setback, or FSI.** 3D plot model must derive a schematic rectangular footprint (e.g. standard aspect ratio from `area_sqft`) + adjacent road strip from `road_width_ft` and clearly label dimensions as schematic. |
| **Nearby projects** (for 3D context around a plot) | `GET /api/v1/infrastructure/projects` returns seeded + approved projects with `source_authority`, `verified`, `is_synthetic`, `provenance_status`, `source_url`, `source_is_official`, `source_kind`, `distance_km_to_locality`. `POST /valuation/pin` returns only 1 nearest-project summary + counts within 3/5 km. | Mixed: 32 seeded/synthetic + 1 approved real news notice (#9 / project #13). | **No `(lat, lng, radius_km)` nearby-projects endpoint.** `GET /infrastructure/projects` omits `latitude`, `longitude`, and `impact_radius_km` (even though DB/JSON have them) and omits `project_points` corridor waypoints. `distance_km_to_locality` is centroid distance (or `0.0` for approved notices), not distance to the user's plot. |

---

## A8. Data-Readiness Gap Check (Table by Table)

**Critical architectural finding:** Default ML training (`ml/training/train.py`) and FastAPI runtime (`app.state.parcels_df`) read `data/processed/parcels_with_projects.csv` directly, **bypassing the `parcels` and `localities` SQLite tables**. Accepting real data later with zero code changes requires unifying the training/runtime read path behind a provenance-aware repository/contract.

| Table (`dev.db` rows) | ORM Model | Feeds Training? | Feeds UI? | Origin / Synthetic Flag? | `source_name`? | `source_url`? | Collected / Published Date? | Gaps for Real Data Later |
|---|---|---|---|---|---|---|---|---|
| `localities` (18) | `backend/app/models/locality.py` | Indirect (FK) | Yes (FKs) | Partial (`coords_verified`) | No | No | No | API reads CSV instead of table; all 18 `coords_verified=False`; no source metadata or boundaries. |
| `parcels` (6,000) | `backend/app/models/parcel.py` | **No** (CSV) | **No** (CSV) | Yes (`is_synthetic`) | **No** | **No** | **No** | **Biggest gap:** missing `source_name`, `source_url`, `collected_at`/`transaction_date`, `provenance_status`; bypassed by training & runtime. |
| `infrastructure_projects` (13) | `backend/app/models/infrastructure_project.py` | No (dict) | Yes | Yes (`is_synthetic`, `is_verified`, `provenance_status`) | Yes | Yes | Partial (`announced_date`, etc.; no `created_at`) | Good provenance schema; add `created_at`/`ingested_at` and expose coords + `impact_radius_km` in API. |
| `project_stage_histories` (35) | `backend/app/models/infrastructure_project.py` | No | No | Partial (`provenance_status`) | Yes | Yes | Yes (`effective_from`, `recorded_at`) | Good schema, not yet exposed by any API router. |
| `project_points` (18) | `backend/app/models/infrastructure_project.py` | No | No | Inherits parent | No | No | No | Corridor waypoints not exposed in API. |
| `infrastructure_notices` (9) | `backend/infrastructure/models.py` | No | Yes | Yes (`is_sample`) | Yes | Yes | Yes (`extracted_at`, `published_date`) | Ready for real notices. |
| `scrape_runs` (0) | `backend/infrastructure/models.py` | No | Yes | `dry_run` only | Yes | Partial (`category_urls_json`) | Yes (`started_at`, `finished_at`) | Ready as-is (operational audit log). |
| `guideline_values` (0) | `backend/guideline/models.py` | No (excluded) | Yes | Yes (`is_sample`) | Partial (`source_note`) | Yes | Yes (`as_of_date`, `created_at`) | Ready for real TNREGINET/SRO data; add `source_is_official` / structured `source_name` and wire UI. |
| `patta_chitta_documents` (1) | `backend/app/models/patta_chitta_document.py` | No | Yes | No | No | No | Yes (`upload_timestamp`) | Add `is_sample` if sample docs are ever seeded. |
| `document_submissions` (0) | `backend/documents/models.py` | No | No | No | Partial (`source_filename`) | No | Yes (`created_at`) | Unused legacy/CLI table; stores unredacted `ocr_text` (privacy risk if ever exposed). |
| `infra_projects` (0) & `project_locality_links` (0) | `src/infrastructure/models.py` | Opt-in only | No | No | `source_authority` | Yes | Yes (`created_at`, `announced_date`) | Parallel legacy Module 3 tables duplicating `infrastructure_projects`; reconcile or retire. |
| `infrastructure_seed_projects` (30) & `infra_intelligence_projects` (8) | **None (orphaned)** | No | No | `source_verified` only / No | No / Yes | Yes / Yes | Partial / Yes | Orphaned legacy tables in `dev.db` with zero code references. |

---

## A9. Test & Build Baseline

| Check | Command | Exact Result |
|---|---|---|
| **Full Pytest Suite** | `RAPIDFUZZ_IMPLEMENTATION=python .\.venv\Scripts\python.exe -m pytest -q` | **641 passed, 0 skipped, 0 failed** (1 Starlette `BlockingPortal` deprecation warning) in `103.01s`. `pymupdf` was **not** blocked. |
| **Frontend Production Build** | `cd frontend; npm run build` | **Succeeded** (`vite v6.4.6`, 97 modules, `4.81s`, 0 errors). Single JS bundle: `437.49 kB` (`127.61 kB` gzip); CSS: `60.34 kB` (`14.46 kB` gzip). |
