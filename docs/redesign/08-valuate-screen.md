# Valuate Screen Audit & Implementation Plan (`08-valuate-screen.md`)

**Date:** 2026-12-18
**Branch:** `feature/valuate-screen` (branched from `main` @ `fa58e2a`, after merging `feature/valuate-api`)
**Scope:** Replace the interim two-subtab Valuate view (`ValuationPanel` + `ExplanationPanel`) with a single unified Valuate screen built on `frontend/src/ui/` primitives, `frontend/src/styles/tokens.css`, `httpClient.js`, `useApiRequest`, and `RequestStates.jsx`. Zero backend, DB, or model changes.

---

## 1. Read-Only Audit of Existing Valuate Code

### How the 29-Feature Payload Is Built Today (`useParcelLocationForm.js`)
- `useParcelLocationForm(localities)` fetches `GET /api/v1/localities/{id}/context` whenever `localityId` changes.
- It merges 3 sources in `buildPredictPayload()`:
  1. **Context metadata:** `locality_name`, `zone_type` (previously fell back to `DEFAULT_PARCEL_FEATURES`).
  2. **User inputs (3):** `land_type`, `area_sqft` (`parseFloat`), `road_width_ft` (`parseFloat`).
  3. **24 derived features (`DERIVED_24_FIELDS`):** taken from `context.model_features` and overlaid by `overrides` (`{ ...baseDerived, ...overrides }`), with type coercion via `STRING_DERIVED_FIELDS` (4 fields: `nearest_project_name`, `nearest_project_category`, `nearest_project_stage_as_of_date`, `nearest_project_location_precision`), `INT_DERIVED_FIELDS` (2 fields: `project_count_within_3km`, `project_count_within_5km`), and `parseFloat` for the remaining 18 numeric fields.
- `ValuationPanel.jsx` ran two separate submits (`POST /valuation/predict` and `POST /valuation/fair-price` with pre-filled `askingPrice = "8500"`), duplicating `ReliabilityCard` and the 5-row comparables table on the same page.
- `ExplanationPanel.jsx` silently injected `asking_price_per_sqft: 8000` and `tolerance_pct: 10` into `POST /valuation/fair-price` and displayed a dead `"Not returned by /api/v1/valuation/fair-price"` placeholder for `Base Value`.

### How Patta/Chitta Autofill Reaches the Form
- `App.jsx` stores `confirmedDocument` (set only when `doc.review_status === "confirmed"` in `DocumentsPanel`).
- Passing `confirmedDocument` into the Valuate view enables the `"Autofill from confirmed Patta"` action:
  - Converts `extracted_area_value` using `AREA_TO_SQFT_FACTORS` (`sqft: 1`, `acre: 43560`, `cent: 435.6`, `ground: 2400`, `sqm: 10.7639`, rounded to 1 decimal).
  - Switches `localityId` to `confirmedDoc.locality_id` if different, waits for the new locality context to load, validates `land_classification` against `context.allowed_land_types` (falling back to `default_land_type` with a clear message if unsupported), and updates `areaSqft`, `landType`, and an inline status note.
- Valuate also calls `onInputsChange({ localityId, landType, areaSqft })` so `DocumentsPanel` can run consistency screening against the user's current plot inputs.

### What "Create Report" (`ValuationReport.jsx`) Needs
- `ValuationReport` expects `valuation = { inputs, result }` where:
  - `inputs`: `{ localityId, localityName, landType, areaSqft, roadWidthFt, askingPrice? }`
  - `result`: the raw `FairPriceResponse` object (`predicted_price_per_sqft`, `base_value_per_sqft`, `interval_80_low/high`, `interval_90_low/high`, `asking_price_per_sqft`, `price_gap_pct`, `verdict`, `guideline`, `reliability`, `comparables`, `explanation`, `provenance`).
- `ValuationReport.jsx` stays visually unchanged in this phase and receives `{ inputs, result }` via a small adapter from the new Valuate view.

---

## 2. Three Reference Payload Fixtures (Captured Before Refactor)

Captured directly from `GET /api/v1/localities/{1,6,2}/context` and frozen in `frontend/src/valuate/__tests__/fixtures.js`:
1. **Fixture 1 — Simmakkal (locality 1), standard inputs with asking price (`9000`):** 29 features + `asking_price_per_sqft: 9000` (no `tolerance_pct`).
2. **Fixture 2 — Anna Nagar (locality 6), with 3 advanced overrides (`dist_main_road_km: 0.4`, `project_count_within_3km: 2`, `nearest_project_stage_as_of_date: "under_construction"`) and blank asking price:** 29 features with exact overridden values, `asking_price_per_sqft` omitted, `tolerance_pct` omitted.
3. **Fixture 3 — Goripalayam (locality 2), Patta-style autofill (`3.5 cent` → `1524.6 sq ft`, `land_type: "residential"`) and blank asking price:** 29 features matching `convertAreaToSqft(3.5, "cent") === 1524.6`, `asking_price_per_sqft` omitted.

---

## 3. Architecture of the New `Valuate` Screen (`frontend/src/valuate/`)

- **`formatters.js` (pure JS):** Indian digit grouping (`formatInr`, `formatInrWhole`, `formatPerSqft`, `formatSignedPerSqft`, `formatPercent`, `formatAreaSqft`).
- **`valuateLogic.js` (pure JS):**
  - `SAMPLE_PLOT` (single constant for `"Fill with a sample plot"` — Simmakkal residential, `1500 sq ft`, `30 ft` road, blank asking price).
  - `buildFairPricePayload(formState, derivedContext, overrides)` — exact 29-feature construction, omits `asking_price_per_sqft` when blank, omits `tolerance_pct` unless explicitly set, zero `DEFAULT_PARCEL_FEATURES` fallback.
  - `validateValuateForm(formState)` & `mapBackendFieldErrors(fieldErrors)` — client validation + FastAPI 422 field error mapping.
  - `adaptFairPriceResponse(response, inputs)` — builds the clean view model (estimate, `total = estimate × area`, 80%/90% ranges, conditional verdict/gap only when asking price was provided, reliability, guideline 3-way comparison, comparables, SHAP drivers with base value, provenance).
  - `scaleDriverBars(drivers)` — scales `|effect|` against largest absolute driver (`100%`), returning `side: "positive" | "negative" | "neutral"` and `widthPct`.
  - `buildReportAdapter(rawResponse, formState, context)` — adapts the result cleanly for `ValuationReport`.
- **`ValuateDrawers.jsx`:** Two right-hand `Drawer` primitives (`Derived context` read-only landmarks + provenance `EvidenceBadge`, and `Advanced overrides` grouped into Location/Distances and Infrastructure Snapshot with per-field override markers and Reset / Reset all).
- **`ValuateResults.jsx`:** Right workspace with `EmptyState`, `LoadingState`, `ErrorState`, `OfflineState`, headline serif `Stat` + total value + 80%/90% ranges + conditional verdict + reliability summary + provenance badges + `Tabs` (`Summary`, `Why`, `Comparables`).
- **`ValuateView.jsx` & `valuate.css`:** Unified `360 px` left rail + fluid right workspace (`< 900 px` stacks vertically), all requests via `httpClient.js` + `useApiRequest`, full keyboard accessibility and focus management.

---

## 4. Cleanup List (Unimported After This Phase, Deleted in Hardening)
- `frontend/src/components/ValuationPanel.jsx` (stopped importing in `App.jsx`)
- `frontend/src/components/ExplanationPanel.jsx` (stopped importing in `App.jsx`)
- `frontend/src/components/ParcelLocationInputs.jsx` (only used by the two components above)
- `frontend/src/hooks/useParcelLocationForm.js` (only used by the two components above)
- *(Still used by other views until Phases 5–6: `ThreeWayComparison.jsx`, `ReliabilityCard.jsx`, `ValuationReport.jsx`.)*
