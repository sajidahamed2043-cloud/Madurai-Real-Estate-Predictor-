# Phase 6 — Compare & What-If

Branch: `feature/compare-whatif` (branched from `main` @ `2d7c95b`).
Preceding close-out commits:
- `4e76b07` — Step 0a: defined `--color-primary-border`, `--color-accent-border`, `--leading-tight`, `--leading-normal` in `tokens.css` with before/after screenshots.
- `16c7e6b` — Step 0b: changed Locality Brief driver verb wording to `"adds"` / `"subtracts"`.

## 1. Read-Only Audit (a–h)

- **a) Old `#compare` & `#what-if` components:**
  - `#compare`: `frontend/src/components/ComparePlotsPanel.jsx` — called `comparePlots` (`POST /api/v1/valuation/compare`) from old `frontend/src/api/client.js`; imported `MADURAI_LOCALITIES`, `ErrorNotice`, `EvidenceBadge`, `ReliabilityCard`, `ThreeWayComparison`.
  - `#what-if`: `frontend/src/components/SimulatorPanel.jsx` — called `simulateInfraScenarios` (`POST /api/v1/simulation/scenarios`) from old `frontend/src/api/client.js`; imported `EvidenceBadge`.
- **b) Backend endpoints:**
  - `POST /api/v1/valuation/compare` (`ComparePlotsRequest` → `ComparePlotsResponse`) — returns `plot_a`, `plot_b`, `comparison` (grouped SHAP drivers), `scope`, and `provenance` (`build_computed_provenance` with `training_data_origin`). No backend changes required.
  - `POST /api/v1/simulation/scenarios` (`InfraScenariosRequest` → `InfraScenariosResponse`) — returns `available`, `baseline_price_per_sqft`, `scenarios` (`low`/`base`/`high`), `projects`, and `provenance`. No backend changes required.
- **c) Files still importing old `frontend/src/api/client.js`:**
  - Removed in Phase 6: `ComparePlotsPanel.jsx` (no longer mounted), `SimulatorPanel.jsx` (no longer mounted).
  - Still active importers (untouched): `DocumentsPanel.jsx`, `NoticesPanel.jsx`, `ScreeningChecklist.jsx`, `ValuationReport.jsx`.
  - Also still on disk (unmounted): `PinValuationPanel.jsx` (only imported by unmounted `MaduraiMap.jsx`), plus `ComparePlotsPanel.jsx` and `SimulatorPanel.jsx` (kept on disk for now until hardening deletes dead files).
- **d) What What-If `low` / `base` / `high` represent:**
  - Defined in `config.yaml` under `simulator_v2.project_types.<type>.uplift_pct {low, base, high}` (e.g., `metro_or_rail`: `2.0% / 5.0% / 9.0%`; `ring_road`: `1.5% / 4.0% / 7.5%`; `road`: `1.0% / 2.5% / 5.0%`; `it_park`: `2.0% / 4.5% / 8.0%`).
  - Distance decay (`exponential` or `linear`), stage confidence multiplier (`announced 0.35`, `tendered 0.60`, `under_construction 0.85`, `completed 1.00`, `on_hold/cancelled 0.00`), and `total_uplift_cap_pct: 25.0`.
  - Explicitly documented in `config.yaml` as *rule-based scenario assumptions; not empirically calibrated*.
- **e) Hidden defaults & old wording issues:**
  - `ComparePlotsPanel.jsx` silently pre-filled `areaSqft = "1500"` and `landType = "residential"`.
  - `SimulatorPanel.jsx` silently pre-filled `localityId = "1"`, `hypoName = "Hypothetical project"`, `distanceKm = "1.5"`, and displayed raw API route text `POST /api/v1/simulation/scenarios`.
- **f) Reuse of Valuate form logic:**
  - `ValuateView.jsx` couples a single 29-feature plot form to two drawers (`DerivedContextDrawer`, `AdvancedOverridesDrawer`) and Patta autofill. Rather than refactoring `ValuateView` (out of scope), `CompareView` uses a small local `PlotInputCard` built with `ui/` primitives and **reuses `roundHalfUpRupee` and `formatInr` from `valuate/formatters.js`**.
- **g) Valuate locality/pin preselection (report only, not built):**
  - Neither hash parameters (`#valuate?locality=1`) nor shared state preselection exists today.
  - **Smallest change:** parse optional query param in `parseViewHash` (or pass a `preselectLocalityId` prop from `App.jsx` to `ValuateView.jsx`), then call `setForm((f) => ({ ...f, localityId }))` inside a `useEffect` in `ValuateView`. Blast radius: `appShell.js` (or `App.jsx`), `ValuateView.jsx`, and `ExploreView.jsx`.
- **h) Printable valuation report (report only, not touched):**
  - Opened from `ValuateView`'s `"Create report"` button via `App.jsx` (`setReportOpen(true)` → `ValuationReport.jsx`).
  - Still imports `fetchReportMeta` from old `frontend/src/api/client.js`.

## 2. Changes Made

- **API client:** added `postComparePlotsWithClient` and `postInfraScenariosWithClient` to `frontend/src/api/httpClient.js`.
- **Compare (`frontend/src/compare/`):**
  - `compareLogic.js`: empty-by-default forms, explicit `SAMPLE_PLOT_A`/`SAMPLE_PLOT_B`, `validateCompareForm`, `buildComparePayload`, `reconcilePlotTotals` (reusing `roundHalfUpRupee`), deterministic `buildWhatDiffersList`, `adaptCompareResponse`, `FORBIDDEN_PREDICTIVE_WORDS`.
  - `CompareView.jsx` + `compare.css`: `ui/` primitives + `tokens.css`, `useApiRequest` + `RequestStates`, responsive at `1366` / `800` / `400 px`, zero horizontal scroll.
  - `__tests__/compareLogic.test.js`: 4 unit tests including non-integer reconciliation (`9449.936 × 1500 → 9450 × 1500 = 14,175,000`), missing-provenance safety, and wording guard.
- **What-If (`frontend/src/whatif/`):**
  - `whatIfLogic.js`: empty-by-default locality, explicit `SAMPLE_WHATIF`, `validateWhatIfForm`, `buildWhatIfPayload`, `adaptWhatIfResponse` with `WHATIF_CAPTION` (*"A what-if describes the model, not the market."*) and `WHATIF_SCENARIO_EXPLANATION`.
  - `WhatIfView.jsx` + `whatif.css`: `ui/` primitives + `tokens.css`, `useApiRequest` + `RequestStates`, supports `prefill` from Explore/Data, responsive at `1366` / `800` / `400 px`.
  - `__tests__/whatIfLogic.test.js`: 3 unit tests including total reconciliation, missing-provenance safety, and wording guard.
- **App wiring:** `frontend/src/App.jsx` now mounts `CompareView` and `WhatIfView` instead of `ComparePlotsPanel` and `SimulatorPanel`.

## 3. What-If Honesty Rules & Three Simmakkal Numbers

- **Caption rule:** *"Scenario assumptions, not a prediction. The percentages come from configured rules (project type, stage and distance), not from the trained model or from market data."*
- **Why:** `config.yaml` `simulator_v2.project_types` contains rule-based percentage ranges (`uplift_pct {low, base, high}`) with no `verified` or `as_of` flag. Each scenario card carries an amber **`Assumption`** badge, the rules-unverified note, the dynamic explanation built from `assumptions_used` / `cap_pct` / `zero_effect_count`, and the note that these percentages are separate from the trained model's own response to infrastructure inputs.
- **Contract fixture approach:** Real responses captured on `2026-12-22` live under `frontend/src/compare/__tests__/fixtures/compare_simmakkal_anna_nagar.json` and `frontend/src/whatif/__tests__/fixtures/scenarios_simmakkal.json`. `tests/test_phase6_contract.py` asserts every key the frontend adapters read stays present on the live API.
- **Three different "Simmakkal" numbers explained:**
  | Number | Screen / Endpoint | What it actually is |
  |---|---|---|
  | `₹11,858 / sq ft` | Explore & Brief (`GET /api/v1/localities`) | Raw mean of `price_per_sqft` across all 334 synthetic training parcels in Simmakkal |
  | `₹11,044 / sq ft` | What-If baseline (`POST /api/v1/simulation/scenarios`) | Mean LightGBM prediction across all 334 synthetic training parcels in Simmakkal |
  | `₹9,450 / sq ft` | Valuate & Compare (`POST /api/v1/valuation/fair-price`, `/compare`) | LightGBM prediction for ONE sample plot (`residential`, `1,500 sq ft`, `30 ft` road) |

## 4. Deliberately Left Out

- Budget-to-locality finder (Phase 6b).
- Valuate locality/pin preselection (`g`).
- Migrating `ValuationReport`, `DocumentsPanel`, `NoticesPanel`, or `ScreeningChecklist` off `client.js`.
- Deleting `frontend/src/api/client.js`, `ComparePlotsPanel.jsx`, or `SimulatorPanel.jsx`.
