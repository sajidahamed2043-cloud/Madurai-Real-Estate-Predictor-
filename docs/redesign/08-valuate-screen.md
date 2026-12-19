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

---

## 5. Cleanup Phase (`feature/valuate-cleanup`)

### Deleted Dead Files (Verified Zero References + Clean Build)
- `frontend/src/components/ValuationPanel.jsx`
- `frontend/src/components/ExplanationPanel.jsx`
- `frontend/src/components/ParcelLocationInputs.jsx`
- `frontend/src/hooks/useParcelLocationForm.js`
- `frontend/src/components/HealthBadge.jsx`
- `frontend/src/components/EvidenceKey.jsx`

### Client Wrapper Unit Tests (`frontend/src/api/__tests__/httpClientWrappers.test.js`)
Added 6 mocked-`fetch` tests covering `postFairPriceWithClient`, `fetchLocalityContextWithClient`, `fetchLocalitiesWithClient`, and `fetchSystemStatus`. Confirmed the POST test catches the old `body:` serialization bug (`AssertionError: POST body must be a JSON string, not an object`).

### Unused CSS Selectors in `frontend/src/styles.css` (For Hardening Phase — Not Deleted Yet)

Static scan found 88 class selectors in `styles.css` with no literal match in active `.js`/`.jsx`/`.html` files. Entries in the dynamic group may still be constructed via template literals (e.g. `` `verdict-${v}` ``) and must be manually checked before removal in Hardening.

| Group | Selectors (first line in `frontend/src/styles.css`) | Notes |
|---|---|---|
| **Old App Header & Tabs** | `.app-header` (83), `.app-title` (88), `.app-subtitle` (92), `.demo-banner` (149), `.tab-bar` (385), `.tab-button` (394) | Replaced by `shell/AppHeader.jsx` + `shell.css`. |
| **Old HealthBadge** | `.health-badge` (98), `.health-dot-ok` (104), `.health-dot-loading` (108), `.health-dot-error` (112), `.health-label` (116), `.health-ok` (120), `.health-loading` (124), `.health-error` (128), `.health-sep` (132), `.health-refresh` (136) | Replaced by `ApiStatusPill` in `shell/AppHeader.jsx`. |
| **Old EvidenceKey Bar** | `.evidence-key-bar` (161), `.evidence-key-header` (169), `.evidence-key-prompt` (179), `.evidence-key-toggle` (183), `.evidence-key-list` (199), `.evidence-key-item` (210), `.evidence-key-meaning` (217) | Replaced by `shell/EvidenceKeyDrawer.jsx`. |
| **Old EvidenceBadge Classes** | `.evidence-badge` (223), `.evidence-tone-synthetic` (242), `.evidence-tone-estimate` (248), `.evidence-tone-rule` (254), `.evidence-tone-user` (260), `.evidence-tone-approved` (266), `.evidence-tone-log` (272), `.evidence-tone-observed` (278) | Replaced by design-system token classes in `EvidenceBadge.jsx`. |
| **Old RequestStates Classes** | `.offline-strip` (2709), `.offline-strip-btn` (2721), `.req-state` (2737), `.req-state-compact` (2747), `.req-state-loading` (2754), `.req-state-empty` (2759), `.req-state-offline` (2764), `.req-state-error` (2770), `.req-skeleton-bar` (2776), `.req-state-row` (2784), `.req-state-title` (2792), `.req-state-sub` (2797), `.req-state-text` (2798), `.req-state-actions` (2812), `.req-retry-btn` (2816), `.req-error-details` (2821), `.req-error-meta` (2831) | Replaced by `.ui-req-*` classes in `ui/ui.css`. |
| **Old Valuate / SHAP / Overrides** | `.advanced-grid` (468), `.panel-divider` (611), `.explanation-list` (675), `.table-wrap` (687), `.effect-pos` (721), `.effect-neg` (726), `.bar-pos` (745), `.bar-neg` (749), `.whatif-callout` (753), `.auto-derived-card` (1275), `.auto-derived-header` (1284), `.auto-derived-title` (1292), `.landmark-list` (1301), `.landmark-row` (1310), `.landmark-label` (1320), `.landmark-detail` (1328), `.advanced-drawer-controls` (1333), `.override-tag` (1342), `.override-label-row` (1353), `.override-inline-actions` (1360), `.btn-reset-sm` (1366), `.btn-reset-xs` (1377), `.patta-autofill-bar` (1388) | Replaced by `valuate/valuate.css` and `ui/` primitives. |
| **Possibly Dynamic (Verify Before Deleting)** | `.verdict-underpriced` (639), `.verdict-slightly_underpriced` (645), `.verdict-slightly_overpriced` (646), `.verdict-fair` (652), `.verdict-overpriced` (658), `.classification-urban` (921), `.classification-rural` (927), `.provenance-badge` (1021), `.provenance-approved` (1028), `.provenance-seed` (1034), `.prefill-warning` (1066), `.review-pending` (1131), `.status-pending` (1132), `.review-confirmed` (1138), `.status-approved` (1139), `.review-rejected` (1145), `.status-rejected` (1146) | May be referenced via template literals in `DocumentsPanel`, `NoticesPanel`, `PinValuationPanel`, `ComparePlotsPanel`, or `ValuationReport`. |
