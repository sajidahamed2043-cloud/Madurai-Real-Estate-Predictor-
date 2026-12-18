# Valuate API Contract Audit & Layout Spec (`07-valuate-contract.md`)

**Date:** 2026-12-18
**Branch:** `feature/valuate-api` (branched from `main` @ `36894da`, after merging `feature/app-shell`)
**Scope:** Read-only audit of the four valuation endpoints + frontend hardcoded/defaulted inputs, layout specification for the upcoming Phase 4 `Valuate` screen, and two minimal additive backend changes (`base_value_per_sqft` + optional `asking_price_per_sqft` on `/fair-price`). No UI changes, no migrations, no model changes.

---

## 1. Valuation Endpoints Audit

All four endpoints live in `backend/app/api/routers/v1.py` with Pydantic v2 schemas in `backend/app/api/schemas.py`.

| Aspect | `POST /api/v1/valuation/predict` | `POST /api/v1/valuation/fair-price` | `POST /api/v1/valuation/pin` | `POST /api/v1/valuation/compare` |
|---|---|---|---|---|
| **Request schema** | `ParcelFeaturesRequest` (`extra="forbid"`) | `FairPriceRequest(ParcelFeaturesRequest)` | `PinValuationRequest` (`extra="forbid"`) | `ComparePlotsRequest` (`plot_a`, `plot_b`: `ComparePlotInput`) |
| **Required request fields** | 29 features (7 categorical + 22 numeric) | Same 29 features *(previously also `asking_price_per_sqft`; now optional)* | `lat`, `lng`, `land_type`, `area_sqft (> 0)` | Per plot: (`locality_id` OR `lat`+`lng`), `land_type`, `area_sqft (> 0)` |
| **Optional request fields & validation** | None | `asking_price_per_sqft` (`> 0`, finite, validated when not `None`), `tolerance_pct` (`0..50`, ignored when calibration loaded) | `road_width_ft (> 0)`, `asking_price (> 0)`; pin bounds & coverage check (`422` `out_of_area` / `out_of_coverage`) | Per plot: `road_width_ft (> 0)`, `asking_price (> 0)`; pin/locality validation (`422` with `plot` key) |
| **Uses SHAP explainer?** | **No** | **Yes** (`explain_parcel` via `check_fair_price`) | **Conditional** (only when `asking_price` is provided; `[]` when omitted) | **Yes** (always calls `explain_parcel(..., top_k=100)` for both plots) |
| **Estimate** | `predicted_price_per_sqft` | `predicted_price_per_sqft` | `predicted_price_per_sqft` | `plot_a/b.predicted_price_per_sqft`, `estimated_total_price` |
| **Range / interval** | None | `band_low/high`, `interval_80_low/high`, `interval_90_low/high`, `calibration` | `band_low/high`, `interval_80_low/high`, `interval_90_low/high`, `calibration` | Per plot: `interval_80_low/high`, `interval_90_low/high`, `calibration`; `comparison.overlap_80/90` |
| **Asking-price verdict** | None | `asking_price_per_sqft`, `price_gap_pct`, `verdict` *(all `null` when asking price omitted)* | `asking_price_per_sqft`, `price_gap_pct`, `verdict` *(all `null` when omitted)* | Per plot: `asking_price_per_sqft`, `price_gap_pct`, `verdict` *(all `null` when omitted)* |
| **Reliability** | `reliability` (`ReliabilityBlock`) | `reliability` (`ReliabilityBlock`) | `reliability` (`ReliabilityBlock`) | Per plot `reliability` + `comparison.reliability_a/b` |
| **Comparables** | `comparables` (`ComparablesBlock`, k=5) | `comparables` (`ComparablesBlock`, k=5) | `comparables` (`ComparablesBlock`, k=5) | Per plot `comparables` (`ComparablesBlock`, k=5) |
| **Guideline comparison** | None | `guideline` (`GuidelineComparisonBlock`) | `guideline` (`GuidelineComparisonBlock`) | Per plot `guideline` (`GuidelineComparisonBlock`) |
| **Explanation drivers** | None | `explanation` (top 5 `{feature, value, effect, sentence}`) | `explanation` (top 5 when asking price given; `[]` otherwise) | `comparison.top_drivers` (grouped SHAP deltas A − B) |
| **SHAP base value** | None | **Missing before this phase** → adding `base_value_per_sqft` | **Missing before this phase** → adding `base_value_per_sqft` (populated when explanation runs) | **Missing before this phase** → adding `base_value_per_sqft` on `ComparePlotResult` |
| **Provenance** | Top-level `ComputedProvenanceBlock` + `reliability` + `comparables.items[]` | Top-level `ComputedProvenanceBlock` + `guideline` + `reliability` + `comparables.items[]` | Top-level `ComputedProvenanceBlock` + `guideline` + `reliability` + `comparables.items[]` + `derived_context.provenance` | Top-level `ComputedProvenanceBlock` + per-plot `guideline`, `reliability`, `comparables.items[]` |

---

## 2. Frontend Hardcoded or Defaulted Values Sent Without User Entry

| File | Line(s) | Value Sent / Defaulted | User Entered? | Impact & Remediation |
|---|---|---|---|---|
| `frontend/src/components/ExplanationPanel.jsx` | 29–30 | `asking_price_per_sqft: 8000`, `tolerance_pct: 10` | **No (silently fabricated)** | Workaround because `/fair-price` required `asking_price_per_sqft`. Resolved by Step 3(b) (optional asking price) and Phase 4 unified Valuate view. |
| `frontend/src/components/ValuationPanel.jsx` | 46 | `useState("8500")` (initial Asking Price field) | Pre-filled default | Phase 4 will leave Asking Price blank by default so users opt in to fair-price comparison. |
| `frontend/src/api/client.js` & `frontend/src/hooks/useParcelLocationForm.js` | `client.js:11–41`, `useParcelLocationForm.js:81–83` | `DEFAULT_PARCEL_FEATURES` (Simmakkal commercial, `area_sqft: 904.8`, `road_width_ft: 40.0`, + 24 derived fields) | Fallback before context loads | Replaced by `/localities/{id}/context` once loaded; Phase 4 will wait for context or show loading state rather than submitting stale fallback numbers. |
| `frontend/src/hooks/useParcelLocationForm.js` | 73 | `initialLocalityId = "1"` | Default selection | Acceptable default first locality once localities load. |
| `frontend/src/components/PinValuationPanel.jsx` | 31–32 | `landType = "residential"`, `areaSqft = "1500"` (`roadWidthFt` and `askingPrice` blank/omitted) | Pre-filled editable inputs | Explicit visible inputs; optional fields are cleanly omitted when blank. |
| `frontend/src/components/ComparePlotsPanel.jsx` | 24–32 | `landType = "residential"`, `areaSqft = "1500"`, localities `"1"` and `"2"` (`roadWidthFt` and `askingPrice` blank/omitted) | Pre-filled editable inputs | Explicit visible inputs; optional fields are cleanly omitted when blank. |
| `frontend/src/components/SimulatorPanel.jsx` | 66, 70–73 | `localityId = "1"`, `hypoName = "Hypothetical project"`, `projectType = "metro_or_rail"`, `status = "tendered"`, `distanceKm = "1.5"` | Pre-filled; hypothetical fields only sent if toggled on | Cleanly gated behind `includeHypothetical` checkbox. |

---

## 3. Valuate Screen Result Requirements vs Current API

| Result Item Needed by New `Valuate` View | Supplying Endpoint & Field(s) | Status / Gap |
|---|---|---|
| **Estimate (`/sq ft` + total value)** | `POST /api/v1/valuation/fair-price` → `predicted_price_per_sqft` (client computes `predicted * area_sqft`); `POST /api/v1/valuation/pin` → `predicted_price_per_sqft` | **Ready** |
| **80% & 90% Conformal Range** | `interval_80_low`, `interval_80_high`, `interval_90_low`, `interval_90_high`, `calibration` | **Ready** on `/fair-price` and `/pin` |
| **Verdict vs Asking Price (only when user gave one)** | `asking_price_per_sqft`, `price_gap_pct`, `verdict` | **Gap → Fixed in Step 3(b):** `/fair-price` now accepts `asking_price_per_sqft: null` (omitted) and returns `null` for `asking_price_per_sqft`, `price_gap_pct`, and `verdict`, eliminating the need to call `/predict` or invent `8000`. |
| **SHAP Drivers + Base Value** | `explanation` (top 5 drivers) + `base_value_per_sqft` | **Gap → Fixed in Step 3(a):** `base_value_per_sqft` is now returned on `/fair-price` (and `/pin`, `/compare`), removing the `"Not returned by /api/v1/valuation/fair-price"` placeholder. |
| **Reliability** | `reliability` (`level`, `outside_training_range`, `reasons`, `signals`, `provenance`) | **Ready** |
| **Comparables** | `comparables` (`items`, `median`, `min`, `max`, `dispersion`, `relaxed_land_type`) | **Ready** |
| **Three-Way Comparison** | `guideline` (`available`, `median`, `min`, `max`, `count`, `as_of_date`, `ratios`, `note`, `provenance`) | **Ready** (`ratios.asking_vs_guideline` and `asking_vs_estimate` are `null` when asking price is omitted; `estimate_vs_guideline` still populates). |
| **Provenance / Evidence Labels** | Top-level `provenance`, `guideline.provenance`, `reliability.provenance`, `comparables.items[].provenance` | **Ready** (per `03-provenance-contract.md`). |
| **Printable Report Data** | `GET /api/v1/report/meta` + in-memory valuation/scenario/screening state | **Ready** |

### Exact Null-Field Contract When `asking_price_per_sqft` Is Omitted on `/fair-price`
When `asking_price_per_sqft` is omitted or `null`:
- **Returned as `null`:** `asking_price_per_sqft`, `price_gap_pct`, `verdict` (and inside `guideline.ratios`: `asking_vs_guideline`, `asking_vs_estimate`).
- **Returned identically to a call with an asking price:** `predicted_price_per_sqft`, `base_value_per_sqft`, `band_low`, `band_high`, `interval_80_low`, `interval_80_high`, `interval_90_low`, `interval_90_high`, `calibration`, `tolerance_pct_note`, `guideline` (except asking ratios), `reliability`, `comparables`, `explanation`, `scope`, `provenance`.
- **Validation:** When `asking_price_per_sqft` is provided (not `None`), non-positive (`<= 0`), boolean, or non-finite values still return HTTP `422`.

---

## 4. Plain-Text Layout Sketch: New `Valuate` Screen at `1366×768` (For Review — Not Built Yet)

```text
+---------------------------------------------------------------------------------------------------+
| [Sticky App Shell Header — 56px: Madurai Land | Explore [Valuate] Compare What-If Verify | Pills] |
+---------------------------------------------------------------------------------------------------+
| Valuate a Plot                                                                    [Create Report] |
+-------------------------------------------+-------------------------------------------------------+
| PLOT INPUTS (Left Rail — 360px)           | VALUATION WORKSPACE (Right — ~950px)                  |
| ----------------------------------------- | ----------------------------------------------------- |
| Location Mode: (o) Locality  ( ) Map Pin  | [Verdict pill if asking given]  [ML Estimate badge]   |
|                                           |                                                       |
| Locality        [ Simmakkal           v ] |  Rs 9,428 / sq ft         Rs 1,62,51,484 total        |
| Land Type       [ Residential         v ] |  (Serif headline figure)  (Tabular lining numerals)   |
| Plot Area       [ 1724        ] sq ft     |  80% Range: Rs 8.3k–10.5k | 90% Range: Rs 7.9k–11.0k  |
| Road Width      [ 30          ] ft        |  Reliability: HIGH (5 synthetic comparables)          |
| Asking Price    [             ] /sq ft    | ----------------------------------------------------- |
|   (optional — leave blank for estimate)   | Tabs: [Summary & 3-Way] [Why (SHAP)] [Comparables]    |
|                                           |                                                       |
| [      Estimate & Check Price         ]   |  Active tab renders ONE focused panel at a time:      |
|  (Single primary button)                  |  - Summary & 3-Way: Guideline vs ML (vs Asking if     |
|                                           |    given) + Top 3 plain-English drivers + Reliability |
| Secondary actions (collapsed links):      |  - Why (SHAP): Base value (Rs 6,620) -> Top 5 drivers |
| > Autofill from confirmed Patta (if any)  |    waterfall/table -> Predicted (Rs 9,428)            |
| > Derived context (7 landmarks) [Drawer]  |  - Comparables: DataTable (5 synthetic parcels,       |
| > Advanced overrides (24)       [Drawer]  |    median/min/max/dispersion)                         |
+-------------------------------------------+-------------------------------------------------------+
```

- **Primary action (1):** `Estimate & Check Price` (calls `POST /api/v1/valuation/fair-price` in Locality mode or `POST /api/v1/valuation/pin` in Map Pin mode; never fabricates an asking price).
- **Collapsed by default:** `Derived context` (right-hand `Drawer`), `Advanced overrides (24 fields)` (right-hand `Drawer`), inactive result tabs (`Why (SHAP)`, `Comparables`), and `ValuationReport` overlay.
- **Required states (using shared `RequestStates` primitives):**
  - *Empty (initial):* Right workspace displays `EmptyState` (*"Enter plot details on the left and select Estimate & Check Price to see the valuation, range, and drivers."*).
  - *Loading:* Primary button shows loading state; right workspace shows `LoadingState` (keeping prior result visible while recalculating).
  - *Error:* Inline field validation errors (e.g. non-positive area/asking price, out-of-coverage pin) plus retryable `ErrorState` with collapsible status/request-id details.
  - *Offline:* Primary button disabled with inline `OfflineState` notice; automatically re-enables when the global connection monitor recovers.
