# App Shell Audit & Architecture (`06-app-shell.md`)

**Date:** 2026-12-17
**Branch:** `feature/app-shell` (branched from `main` @ `dd2e3e6`, after merging `feature/design-system`)
**Scope:** Global chrome only (sticky 56 px header, hash navigation, view state preservation, `DataModePill`, `ApiStatusPill`, `EvidenceKeyDrawer`). No panel rewrites or restyling inside views; no backend, database, or model changes.

---

## 1. Current Chrome Audit (`App.jsx` before this phase)

Before this phase, `frontend/src/App.jsx` stacked four separate horizontal chrome bars above `<main>`:

| # | Element / Component | File | Measured Height at `1366×768` (Online) | Notes |
|---|---|---|---|---|
| 1 | `.demo-banner` | `App.jsx:172` | `38.8 px` (`top: 0`) | Hardcoded global disclaimer (`"Demo data: synthetic parcels and projects…"`). |
| 2 | `.evidence-key-bar` (`<EvidenceKey />`) | `EvidenceKey.jsx:9` | `39.6 px` (`top: 38.8 px`) | Collapsed toggle bar (`"Evidence key ▼"` with Unicode arrows); expands inline and pushes the entire page down. |
| 3 | `.app-header` (title + subtitle + `<HealthBadge />`) | `App.jsx:180`, `HealthBadge.jsx:53` | `76.8 px` (`top: 78.4 px`) | Two-line title/subtitle on left + wide `API \| DB \| ↻` pill on right. |
| 4 | `.tab-bar` (7 buttons) | `App.jsx:204` | `61.8 px` (`top: 155.2 px`) | 7 tabs; fits 1 row at `1366 px` (`37 px` buttons) and wraps onto 2+ rows at narrower widths (`< 1024 px`). |
| — | **Total chrome above `<main>`** | — | **`217.0 px`** | `<main>` starts at `217 px`; first content child (`main > *`) starts at **`241.0 px`** (after `24 px` top padding). |
| — | *(With `<OfflineStrip />` visible)* | `RequestStates.jsx` | `+52.8 px` → **`269.8 px`** | First content child pushed to **`293.8 px`**. |

---

## 2. How Tab Switching Works Today (State-Loss Audit)

In `App.jsx:231–287`, switching tabs uses conditional rendering (`activeTab === "..." && <Panel />`):
- **Every inactive view is unmounted immediately** when the user clicks another tab.
- **State lost on tab switch:**
  - `ValuationPanel`: form inputs, fair-price verdict, ML prediction, 3-way comparison, reliability card, and comparables vanish on switch (only `latestValuation` snapshot is kept for the printable report, not rendered back into the panel).
  - `ExplanationPanel`: SHAP form inputs and explanation bars reset.
  - `ComparePlotsPanel`: Plot A / Plot B inputs and comparison results reset.
  - `SimulatorPanel`: scenario inputs and uplift results reset.
  - `DocumentsPanel`: uploaded document state and screening checklist reset (only `confirmedDocument` is lifted).
  - `MaduraiMap`: Leaflet map instance is destroyed and recreated, resetting pan/zoom, `valuateMode` toggle, and `tempPin` (only `selectedLocality` / `matchedLocalityId` are lifted).
- **No URL synchronization:** `activeTab` lives only in React `useState("map")`. Browser back/forward and page reload always reset to the map tab.

### State-Preservation Strategy for the New Shell
- **Lazy-mount + keep-mounted hidden views:** Track a `visitedViews` set initialized with the initial hash view (e.g. `explore`). Once a view is visited, it stays mounted inside `<section hidden={!isActive}>` so all local form inputs, results, scroll positions, and the Leaflet map instance persist across view switches.
- **Leaflet resize handling:** Pass an `isVisible={activeView === "explore"}` prop to `MaduraiMap`, where a lightweight `MapVisibilityResizer` (`useMap()`) calls `map.invalidateSize({ animate: false })` inside `requestAnimationFrame` whenever `isVisible` flips to `true`. This prevents grey/clipped tiles when returning to `Explore` or resizing the window while on another view.

---

## 3. Mapping Table: Old Tabs → New Shell Views

Every existing panel and feature remains reachable; nothing is deleted.

| New Hash | Nav Label | Location in Header | Old Tab(s) / Panel(s) Mapped | Notes |
|---|---|---|---|---|
| `#explore` *(default)* | **Explore** | Primary `Tabs` bar | `Madurai Map` (`MaduraiMap`, `SidePanelLocality`, `PinValuationPanel`) | Default view; unknown/empty hashes fall back here. |
| `#valuate` | **Valuate** | Primary `Tabs` bar | `Valuation & Fair Price` (`ValuationPanel`) + `SHAP Explanation` (`ExplanationPanel`) | Interim sub-tabs (`Valuation & Fair Price` \| `SHAP Explanation`) keep both panels accessible and state-preserved until Phase 4 merges them. |
| `#compare` | **Compare** | Primary `Tabs` bar | `Compare Plots` (`ComparePlotsPanel`) | Unchanged panel inside standard page container. |
| `#what-if` | **What-If** | Primary `Tabs` bar | `What-If Simulator` (`SimulatorPanel`) | Receives `simPrefill` from `Explore` and `Data` and switches hash to `#what-if`. |
| `#verify` | **Verify** | Primary `Tabs` bar | `Patta / Chitta` (`DocumentsPanel`) | `"Show on map"` continues to focus the locality and navigate to `#explore`. |
| `#data` | **Data** | Quiet text link on right of header | `Projects & Notices` (`NoticesPanel`) | Keeps admin/ops out of the primary buyer tab bar while staying one click away. |
| `#styleguide` *(dev-only)* | *(Dev only)* | Not in nav | `StyleGuidePage` (`main.jsx`) | Unchanged; dynamic import behind `import.meta.env.DEV`, excluded from production bundle. |

---

## 4. Per-Screen `.demo-chip` Inventory (Untouched in This Phase)

Per instructions, the global `.demo-banner` is removed and replaced by `DataModePill`, while per-screen `.demo-chip` elements remain untouched until the screen rewrite phases (Phases 4–7):

| File | Line | Current Copy | Removal Phase |
|---|---|---|---|
| `frontend/src/components/ValuationPanel.jsx` | 130 | `Synthetic demo data only` | Phase 4 (Valuate) |
| `frontend/src/components/ExplanationPanel.jsx` | 54 | `Synthetic demo data only` | Phase 4 (Valuate) |
| `frontend/src/components/ValuationReport.jsx` | 159 | `Synthetic demo data only` | Phase 4 (Valuate) |
| `frontend/src/components/ComparePlotsPanel.jsx` | 235 | `Synthetic estimates — comparison only, not advice` | Phase 6 (Compare & What-If) |
| `frontend/src/components/SimulatorPanel.jsx` | 153 | `Rule-based assumptions, not a forecast` | Phase 6 (Compare & What-If) |
| `frontend/src/components/DocumentsPanel.jsx` | 196 | `English-only OCR · Input consistency only` | Phase 7 (Data & Verify) |
| `frontend/src/components/NoticesPanel.jsx` | 944 | `Sample fixture` | Phase 7 (Data & Verify) |

---

## 5. Shell Architecture & Pure Modules

- **Hash navigation (`frontend/src/shell/hashNav.js`):** Pure JS (no JSX) exporting `PRIMARY_VIEWS`, `ALL_VIEWS`, `DEFAULT_VIEW = "explore"`, `parseViewHash(hash)`, `formatViewHash(viewId)`, and `getViewMeta(viewId)`. Unknown or empty hashes resolve to `"explore"`.
- **Data-mode label (`frontend/src/shell/dataMode.js`):** Pure JS exporting `resolveDataMode({ phase, trainingDataOrigin })`.
  - When `phase === "offline"` or `phase === "loading"` with no status, or when `trainingDataOrigin` is missing/unrecognized → `"Data source unknown"` (`tone: "neutral"`). **Never defaults to `"Real data"`.**
  - `"synthetic"` → `"Synthetic data"` (`tone: "amber"`, amber marker).
  - `"mixed"` → `"Mixed data"` (`tone: "accent"`).
  - `"real"` → `"Real data"` (`tone: "primary"`).
  - Also returns a plain-language explanation paragraph used in the top section of `EvidenceKeyDrawer`.
- **Evidence Key Drawer (`frontend/src/shell/EvidenceKeyDrawer.jsx`):** Uses the `Drawer` primitive from `frontend/src/ui/`. Top section explains the active data mode (explicitly noting that synthetic data is illustrative and not real market data). Bottom section renders every entry in `EVIDENCE_KIND_ORDER` from `frontend/src/data/evidenceKinds.js` via `EvidenceBadge` + `meaning` so it can never drift.
- **Sticky Header (`frontend/src/shell/AppHeader.jsx`):** Single `56 px` bar (`role="banner"`), skip-to-content link, serif wordmark (`Madurai Land`), `Tabs` primitive for the 5 primary views (`aria-current="page"` on active view), and right-side utility cluster (`DataModePill`, `ApiStatusPill`, `Key` `IconButton`, quiet `"Data"` link with `aria-current="page"` when `#data` is active).

---

## 6. Measured Chrome Height: Before vs After (`1366×768`, Online)

| Measurement | Before (`App.jsx`) | After (`feature/app-shell`) | Reduction |
|---|---:|---:|---:|
| Chrome above `<main>` | `217.0 px` (4 stacked bars) | **`56.0 px`** (1 sticky header) | `-161.0 px` (`-74.2%`) |
| First content element `top` | `241.0 px` (`main > *`) | **`68.0 px`** (`h1.app-shell-view-title`) | `-173.0 px` (`-71.8%`) |
| Target (`<= 72 px`) | Missed (`241 px`) | **Met (`68 px`)** | — |
