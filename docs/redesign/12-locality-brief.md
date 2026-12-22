# Phase 5b — Locality Brief ("why is the price here")

Branch: `feature/locality-brief` (branched from `main` @ `8a217de`).
Preceding close-out commits:
- `6fe981b` — Step 0a: replaced 8 undefined `var(--color-focus)` outlines with `var(--color-focus-ring)` (`shell.css` × 5, `valuate.css` × 3).
- `b32eafc` — Step 0b: captured `09-projects-error-map-ok.png`, `09b-projects-recovered.png`, and `10-tiles-unavailable.png` via temporary uncommitted edits that were reverted cleanly.

## 1. Read-Only Audit (a–f)

- **a) Driver grouping & single-parcel SHAP:** `ml/explainability/explain.py` provides `explain_parcel()` (exact LightGBM `tree_path_dependent` TreeSHAP, additivity tolerance `1e-6`). Grouping reuses `config.yaml` `plot_comparison.feature_groups` via `load_compare_config()`:
  - `location_and_landmarks` — *Location & landmarks* (`latitude`, `longitude`, `locality_name`, `dist_main_road_km`, `dist_bus_stand_km`, `dist_railway_km`, `dist_hospital_km`, `dist_school_km`, `dist_commercial_hub_km`, `dist_city_centre_km`)
  - `area_and_road` — *Area & road width* (`area_sqft`, `road_width_ft`)
  - `land_type_and_zone` — *Land type & zone* (`land_type`, `zone_type`)
  - `infrastructure_projects` — *Infrastructure projects* (`nearest_project_name`, `nearest_project_category`, `nearest_project_stage_as_of_date`, `nearest_project_location_precision`, `nearest_project_distance_km`, `nearest_project_stage_weight`, `nearest_project_weighted_influence`, `project_count_within_3km`, `project_count_within_5km`, `weighted_influence_within_3km`, `weighted_influence_within_5km`, `dist_nearest_metro_km`, `dist_nearest_ring_road_km`, `dist_nearest_it_park_km`, `dist_nearest_hospital_project_km`)
  - `other` — *Other features* (fallback for any remaining columns)
- **b) Per-locality SHAP feasibility:** `explain_parcel()` accepts exactly 1 row (`ValueError` otherwise). Batching `explainer.shap_values(encoded_df)` directly under `_EXPLAINER_LOCK` explains 100 parcels in **45.8 ms** (max additivity error `2.09e-11`), vs 4.6 ms for 1 parcel. Full HTTP `GET /api/v1/localities/1/brief` latency: **cold 373.6 ms** (target `< 1,500 ms`), **warm 74.9 ms** (target `< 150 ms`).
- **c) Date columns for trend:** `data/processed/parcels_with_projects.csv` (6,000 rows) has only `as_of_date` (single value `['2026-10-01']`) and `nearest_project_stage_as_of_date`. No dated listing/sale/valuation time series exists, so `trend.available` is `false`.
- **d) Guideline values:** `guideline_values` table has **0 rows** in `dev.db`. Lookup reuses `backend.guideline.service.query_locality_guideline_summary()`.
- **e) Reused helpers:** Centroids/prices/parcel_count from `parcels_df` & `MADURAI_LOCALITIES`; landmarks from `build_locality_context()`; projects from `list_seeded_infrastructure_projects()`; provenance from `build_locality_provenance()`, `build_computed_provenance()`, and `CURRENT_TRAINING_DATA_ORIGIN`.
- **f) Evaluation artefacts:** `models_store/*/metrics.json` and `docs/evaluation/*.csv` exist for model evaluation, but the brief makes **no numeric claim** about model accuracy or infrastructure price impact.

## 2. Driver Method & Limits

- **Method:** Mean exact TreeSHAP contribution over a deterministic sample of up to 100 parcels per locality (`random_state=42`, index-sorted before sampling; uses all parcels if a locality has ≤ 100).
- **Limits:** The active model has **no locality input**, training data is **synthetic**, and contributions describe how the model responds to typical parcel features — not market causation.
- **Neutral threshold:** Groups with `abs(mean_contribution_per_sqft) < ₹25` are labelled `neutral`.
- **Cache:** In-memory cache keyed by `(model_variant, id(model), locality_id)`.

## 3. No-Trend Rule & Wording Guard

- Because there is no dated price history, `trend.available` is `false` with reason `"No dated price history in the data, so no trend is shown."` and no chart is rendered.
- All user-visible Brief sentences come from deterministic templates in `frontend/src/explore/localityBriefLogic.js`.
- `frontend/src/explore/__tests__/localityBriefLogic.test.js` scans all template outputs across fixture responses and fails if any forbidden term appears outside the fixed trend sentence (`rising`, `falling`, `growth`, `grow`, `appreciat`, `boom`, `surge`, `forecast`, `will`, `expected to`, `going up`, `going down`).

## 4. Infrastructure Driver Caption Rule

Under the **Infrastructure projects** driver row only, the Brief tab displays a fixed one-line caption from `frontend/src/explore/localityBriefLogic.js`:
- When `training_data_origin === "synthetic"`: *"Reflects the model's infrastructure-proximity inputs in synthetic data. It is not evidence that any project changes prices."*
- Otherwise: *"Reflects the model's infrastructure-proximity inputs. It is not evidence that any project changes prices."*

## 5. Known Issues for Hardening (Undefined CSS Variables)

Read-only audit of `frontend/src/**/*.css` found 10 references to custom properties not defined in `tokens.css` or their local stylesheet (left unchanged in Phase 5b-fix):
- `--color-accent-border`: `shell.css:163`, `shell.css:307` (`border-color`)
- `--color-primary-border`: `shell.css:169`, `shell.css:312`, `shell.css:351`, `valuate.css:318` (`border-color`)
- `--leading-tight`: `shell.css:273` (`line-height`)
- `--leading-normal`: `shell.css:358`, `shell.css:395`, `valuate.css:457` (`line-height`)

## 6. Deliberately Left Out

- Trend chart (no dated history).
- `"Valuate here"` button (requires modifying `ValuateView.jsx`).
- Any numeric claim of infrastructure uplift or market appreciation.
