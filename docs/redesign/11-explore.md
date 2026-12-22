# Phase 5 — Explore Screen

Branch: `feature/explore` (branched from `main` @ `912d8f2`).
Preceding Step 1 fix: `cc1c6ea` (`fix(sensitivity): use cumulative drawdown rule for curve_shape and add flat note`).

## 1. Read-Only Audit (a–g)

### a) Old Explore View
- Files: `frontend/src/components/MaduraiMap.jsx`, `frontend/src/components/SidePanelLocality.jsx`, `frontend/src/components/PinValuationPanel.jsx`.
- API calls: `fetchLocalitiesWithClient` (`httpClient.js`) and `fetchSeededProjects` (old `frontend/src/api/client.js`, called from `App.jsx`).
- Local state: selected locality, focus request, document-matched locality highlight, and pin valuation state.

### b) Remaining Importers of Old `frontend/src/api/client.js`
- `frontend/src/App.jsx` *(removed in this phase)*
- `frontend/src/components/ComparePlotsPanel.jsx` (`comparePlots`)
- `frontend/src/components/DocumentsPanel.jsx` (`fetchDocument`, `reviewDocument`, `uploadDocument`)
- `frontend/src/components/NoticesPanel.jsx` (notices/scraper endpoints)
- `frontend/src/components/PinValuationPanel.jsx` (`valuatePin`)
- `frontend/src/components/ScreeningChecklist.jsx` (`screenDocument`)
- `frontend/src/components/SimulatorPanel.jsx` (`simulateInfraScenarios`)
- `frontend/src/components/ValuationReport.jsx` (`fetchReportMeta`)

`frontend/src/api/client.js` is intentionally kept until later phases migrate the remaining screens.

### c) Backend Endpoints
- `GET /api/v1/localities` — 18 localities with `locality_id`, `locality_name`, `latitude`, `longitude`, `zone_type`, `urban_rural`, `avg_price_per_sqft`, `provenance` (`origin: "synthetic"`, `source_kind: "seed"`, `as_of: "2026-10-01"`). Added optional `parcel_count` in this phase.
- `GET /api/v1/infrastructure/projects` — 33 projects carrying `locality_id`, `status`, `source_kind`, `source_url`, and `provenance` (including announced date in `provenance.as_of`). Notice #9 (Madurai Metro Othakadai) appears on `locality_id=18` (`Othakadai`) with `status: "on_hold"`, `source_kind: "approved_notice"`, `provenance.origin: "unverified"`, `provenance.source_kind: "news"`, `provenance.source_is_official: false`, `provenance.verified: true`, `provenance.as_of: "2026-07-27"`.
- `GET /api/v1/localities/{id}/context` — returns `nearest_landmarks` used in the locality detail panel.

### d) Locality Records
- All 18 localities have finite centroid coordinates (`missing_coords: []`).
- Average price per sq ft spans `₹1,410.38` to `₹11,857.78 / sq ft` (synthetic training-parcel mean).
- Added `parcel_count: Optional[int] = None` to `LocalityItem` (`backend/app/api/schemas.py`) and populated it in `list_localities()` (`backend/app/api/routers/v1.py`). Across the 18 localities, `parcel_count` sums to `6000`.

### e) Leaflet Map & Shell Visibility
- The app shell keeps visited views mounted with `<section hidden={!isActive}>`.
- `ExploreView` mounts `MapVisibilityResizer`, which calls `map.invalidateSize({ animate: false })` inside `requestAnimationFrame` whenever `isVisible` becomes `true`, preventing grey tiles when switching back to `#explore`.
- Map tiles come from OpenStreetMap (`https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png`). `TileErrorWatcher` displays `"Map tiles unavailable offline; markers still shown"` when tile errors occur.

### f) Valuate Preselection
- `ValuateView` has no hash parameter or shared preselect prop today. Because other screens must not be touched in this phase, no `"Valuate here"` link was added.

### g) Evidence Labels & Data-Mode Pill
- Shared components: `EvidenceBadge` (`frontend/src/components/EvidenceBadge.jsx`), `EvidenceKeyDrawer` (`frontend/src/shell/EvidenceKeyDrawer.jsx`), and `DataModePill` (`frontend/src/shell/AppHeader.jsx`).

## 2. Design & Labelling Rules Implemented

- **4-step price bands:** `computePriceBands()` in `frontend/src/explore/exploreLogic.js` computes 4 equal-interval rounded-₹100 bands strictly from backend locality prices using forest-to-terracotta hex tokens (`#1F6F54`, `#4D8B68`, `#C98A3A`, `#C4622D`).
- **Approximate centre:** All coordinates are explicitly labelled as `(approximate centre)` in the map legend and locality detail card.
- **No map position:** `partitionLocalitiesByCoords()` separates localities without valid numeric coordinates into a `"No map position"` section.
- **Locality average label:** `"Average of model training parcels"` paired with an amber `Synthetic data` badge when `origin === "synthetic"`, plus the parcel count.
- **Project source links:** `formatProjectSourceLabel()` shows `"Official source"` **only** when `provenance.source_is_official === true && provenance.verified === true`; otherwise `"Source: <host> — not yet confirmed"`.
- **Project statuses:** `formatProjectStatusText()` renders plain-text status labels (`On hold`, `Proposed`, `Approved`, etc.) so status never relies on colour alone.
- **Reference landmarks:** Labelled `"Reference landmark, not verified against a real place."` in the detail panel.
- **Origin safety:** `resolveSafeOrigin()` maps missing or unknown provenance to `"unverified"`, never `"real"`.

## 3. Changes Made

- Backend (additive only):
  - `backend/app/api/schemas.py`: added `parcel_count: Optional[int] = None` to `LocalityItem`.
  - `backend/app/api/routers/v1.py`: populated `parcel_count` in `list_localities()`.
  - `tests/test_explore_api.py`: verifies `parcel_count` exists, is a positive int on all 18 localities, and sums to `6000`.
- Frontend:
  - `frontend/src/api/httpClient.js`: added `fetchProjectsWithClient(options)` (`GET /api/v1/infrastructure/projects`).
  - `frontend/src/explore/exploreLogic.js`: pure helpers for price bands, coordinate partitioning, filtering/sorting, source label formatting, status text, and safe origin resolution.
  - `frontend/src/explore/__tests__/exploreLogic.test.js`: 5 unit tests wired into `npm run test:unit`.
  - `frontend/src/explore/ExploreView.jsx` + `frontend/src/explore/explore.css`: new Explore screen using `tokens.css` and `frontend/src/ui/` primitives, stacking map above list at `<= 900 px`.
  - `frontend/src/App.jsx`: replaced `MaduraiMap` and old `fetchSeededProjects` import with `ExploreView` and `useApiRequest` calling `fetchProjectsWithClient`.

## 4. Deliberately Left Out

- `"Valuate here"` preselection link (requires modifying `ValuateView.jsx`, outside Phase 5 scope).
- Locality brief, 3D terrain/building view, and budget finder.
- Migrating remaining screens off `frontend/src/api/client.js`.
- Deleting `frontend/src/api/client.js`.

## 5. Possibly Unused After Phase 5

Kept on disk (not deleted in Phase 5):
- `frontend/src/components/MaduraiMap.jsx` — no longer imported by `App.jsx`. Only imports `SidePanelLocality.jsx` and `PinValuationPanel.jsx`.
- `frontend/src/components/SidePanelLocality.jsx` — only imported by `MaduraiMap.jsx`.
- `frontend/src/components/PinValuationPanel.jsx` — only imported by `MaduraiMap.jsx`.

**Pin-valuation finding:** The old `MaduraiMap` offered map-pin valuation (clicking a map coordinate to call `POST /api/v1/valuation/pin` with land type, area, road width, and optional asking price). The new `Valuate` screen handles locality-based valuation (`POST /api/v1/valuation/fair-price`) and does **not** currently mount `PinValuationPanel`. Re-introducing pin-based valuation can be scheduled separately if still wanted.

## 6. Phase 5 Close-Out Verification (Step 0b)

Captured using temporary uncommitted edits that were immediately reverted (`git checkout -- <file>`):
- `09-projects-error-map-ok.png` — projects endpoint temporarily pointed at a 404 path; map (18 markers) and list (`Localities (18)`) continued working while the projects section showed its own `ErrorState` with `Retry` (both below the legend and inside the Othakadai detail panel).
- `09b-projects-recovered.png` — after reverting `httpClient.js`, Vite HMR re-fetched `/api/v1/infrastructure/projects` and all 3 Othakadai projects recovered cleanly.
- `10-tiles-unavailable.png` — tile URL temporarily pointed at `https://unreachable-tiles.invalid/{z}/{x}/{y}.png`; map rendered the warm sand `#F6F1E7` background, all 18 markers, and `"Map tiles unavailable offline; markers still shown."`.
