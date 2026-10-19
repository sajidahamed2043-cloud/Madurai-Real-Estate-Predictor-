# Module 4: LightGBM Baseline Land Price Modeling

> [!CAUTION]
> **SYNTHETIC EXPERIMENTATION ONLY — NOT REAL-WORLD VALUATIONS**
> All models, metrics, and feature importances documented here were trained and evaluated on **100% synthetic parcel data** (`data/processed/parcels_with_projects.csv`) generated across 18 Madurai micro-markets, combined with **assumed candidate infrastructure projects**.
> - Results **DO NOT** represent empirical real-estate prices or official property valuations in Madurai.
> - Feature importances reflect the mathematical structure of the synthetic generation engine and assumed proximity weights, not verified market capitalization.
> - Future modules will integrate real DTCP/registration listings and verified government development orders.

---

## 1. Executive Summary & Objective

Module 4 establishes a leak-free, reproducible machine-learning baseline to predict parcel-level land prices per square foot (`price_per_sqft`, ₹/sqft).

### Core Goals Achieved
1. **Target Validation**: Strict sanity checks enforcing finite, positive values ($\ge 250$ ₹/sqft).
2. **Leakage Prevention**: Identified and eliminated direct mathematical target leakage (`guideline_value_per_sqft`), arbitrary numeric identifiers (`locality_id`), constant metadata, and redundant scale duplicates.
3. **Strict Preprocessing Isolation**: `ParcelPreprocessor` fitted strictly on training parcels (`X_train`), safely mapping unseen test categories to `-1` without test-set leakage.
4. **Benchmark Comparison**: Evaluated against a naive training-target median baseline on a 20% held-out test split (1,200 parcels, seed 42).
5. **Artifact Persistence**: Serialized production artifacts (`model.joblib`, `preprocessor.joblib`, `metrics.json`, `metadata.json`, `feature_importance.csv`) in `models_store/baseline_lightgbm/`.
6. **Diagnostic Extrapolation Analysis**: Conducted a secondary 5-fold locality-grouped cross-validation to assess the limits of out-of-locality spatial generalization.

---

## 2. Leakage Analysis & Feature Audit

### Critical Target Leakage: `guideline_value_per_sqft`
In the synthetic generation pipeline (`ml/data_generation/generate_parcels.py`), government guideline values were synthesized using:
$$\text{guideline\_value\_per\_sqft} = \text{price\_per\_sqft} \times \text{guideline\_ratio}$$
where $\text{guideline\_ratio} \sim \mathcal{N}(0.55, 0.06)$ clipped to $[0.40, 0.70]$.

If `guideline_value_per_sqft` were included as a predictor, any tree-based model would trivially invert this algebraic relation ($\approx \text{guideline\_value} / 0.55$), achieving an artificial $R^2 > 0.99$ while learning **zero** spatial, infrastructural, or parcel-characteristic drivers. It has been strictly excluded from the predictor matrix.

### Full Column Exclusion Registry

| Column Name | Exclusion Reason | Leak / Redundancy Risk |
| :--- | :--- | :--- |
| `price_per_sqft` | Target variable | Target leakage |
| `guideline_value_per_sqft` | Directly derived from target via `price * ratio` | Direct mathematical target leakage |
| `locality_id` | Arbitrary surrogate integer (1–18) | Misinterpreted as ordinal numeric; `locality_name` used instead |
| `is_synthetic` | Constant boolean (`True`) across all records | Zero variance |
| `as_of_date` | Constant feature generation timestamp metadata | Zero variance |
| `provenance_policy` | Constant feature engineering configuration | Zero variance |
| `eligible_project_count` | Constant diagnostic pipeline metadata | Zero variance |
| `skipped_project_count` | Constant diagnostic pipeline metadata | Zero variance |
| `skipped_project_reasons` | Constant diagnostic pipeline metadata | Zero variance |
| `nearest_project_provenance_status` | Constant string (`"assumed"`) across all records | Zero variance |
| `nearest_project_id` | Exact duplicate of `nearest_project_name` | Redundant string identifier |
| `nearest_project_distance_m` | Linear 1000x multiplier of `nearest_project_distance_km` | Collinear scale duplicate |
| `dist_nearest_project_km` | Legacy alias for `nearest_project_distance_km` | Duplicate metric |
| `n_projects_within_3km` | Legacy alias for `project_count_within_3km` | Duplicate metric |
| `n_projects_within_5km` | Legacy alias for `project_count_within_5km` | Duplicate metric |
| `project_influence_score` | Legacy alias for `weighted_influence_within_5km` | Duplicate metric |

### Approved Predictors (29 Total)
- **7 Categorical Predictors**: `locality_name`, `zone_type`, `land_type`, `nearest_project_name`, `nearest_project_category`, `nearest_project_stage_as_of_date`, `nearest_project_location_precision`.
- **22 Numeric Predictors**:
  - *Parcel characteristics*: `latitude`, `longitude`, `area_sqft`, `road_width_ft`.
  - *Urban amenities*: `dist_main_road_km`, `dist_bus_stand_km`, `dist_railway_km`, `dist_hospital_km`, `dist_school_km`, `dist_commercial_hub_km`, `dist_city_centre_km`.
  - *Infrastructure proximity*: `nearest_project_distance_km`, `nearest_project_stage_weight`, `nearest_project_weighted_influence`, `project_count_within_3km`, `project_count_within_5km`, `weighted_influence_within_3km`, `weighted_influence_within_5km`.
  - *Specific project corridor distances*: `dist_nearest_metro_km`, `dist_nearest_ring_road_km`, `dist_nearest_it_park_km`, `dist_nearest_hospital_project_km`.

---

## 3. Preprocessing & Split Methodology

### Split Design
- **Ratio**: 80% Training (4,800 parcels), 20% Held-Out Testing (1,200 parcels).
- **Split Random Seed**: `42` (deterministic and reproducible).
- **Disjointness**: Verified that train and test parcel index sets are strictly disjoint.

### Preprocessing Pipeline (`ParcelPreprocessor`)
- Uses `scikit-learn`'s `OrdinalEncoder` with `handle_unknown="use_encoded_value"` and `unknown_value=-1`.
- Fitted **exclusively on `X_train`**. Unseen categories in held-out parcels or future inference requests receive `-1` without raising exceptions or leaking information.
- Numeric columns are verified for finite values (no NaNs, no infinities) and passed through without leaking test distribution moments.

---

## 4. Quantitative Performance & Benchmark Results

### Evaluation on Held-Out Test Set (1,200 Parcels)

| Metric | Naive Median Baseline | LightGBM Baseline | Absolute Delta | Relative Improvement |
| :--- | :---: | :---: | :---: | :---: |
| **MAE (₹/sqft)** | ₹3,303.04 | **₹532.73** | -₹2,770.31 | **83.9% reduction** |
| **RMSE (₹/sqft)** | ₹3,894.16 | **₹763.08** | -₹3,131.08 | **80.4% reduction** |
| **$R^2$ Score** | -0.0109 | **0.9612** | +0.9721 | **Substantial gain** |

> [!NOTE]
> The remaining MAE (~₹532.73/sqft) on the held-out test set directly mirrors the irreducible lognormal synthetic noise ($\sigma \approx 0.095$) injected during parcel generation in Module 2. LightGBM has accurately recovered the synthetic multi-factor valuation surface without overfitting.

### Diagnostic Analysis: 5-Fold Locality-Grouped Cross-Validation
To test how well the model generalizes to an entirely unseen locality (out-of-micro-market extrapolation), a secondary 5-fold `GroupKFold` cross-validation was run across the 18 micro-markets on training data:

| Fold | Held-Out Localities | Fold MAE (₹/sqft) | Fold RMSE (₹/sqft) | Fold $R^2$ |
| :---: | :--- | :---: | :---: | :---: |
| **1** | Arapalayam, Iyer Bungalow, K.K. Nagar | ₹3,003.96 | ₹3,477.81 | -5.0462 |
| **2** | Avaniyapuram, Simmakkal, Tallakulam, Vandiyur | ₹1,543.25 | ₹2,125.81 | +0.5040 |
| **3** | Anna Nagar, Goripalayam, Vilangudi | ₹2,556.92 | ₹3,188.25 | -0.2390 |
| **4** | Mattuthavani, S.S. Colony, Thiruparankundram, Uthangudi | ₹2,897.27 | ₹3,794.70 | +0.3935 |
| **5** | Othakadai, Pasumalai, Thirunagar, Villapuram | ₹3,554.57 | ₹3,911.29 | +0.2451 |
| **Mean** | **5 Folds (All 18 Localities)** | **₹2,711.20** | **₹3,299.57** | **-0.8285** |

### Crucial Engineering Insight
When an entire micro-market is withheld during training, the model cannot reliably infer its idiosyncratic baseline price level solely from coordinates and distances. This demonstrates that **locality identity is an essential micro-market anchor**, and random train/test splits measure **spatial interpolation**, not blind extrapolation to unmapped territory.

---

## 5. Feature Importance Analysis (Split Count)

Top features driving the LightGBM baseline predictions:

| Rank | Feature | Importance (Split Count) | Factor Category |
| :---: | :--- | :---: | :--- |
| **1** | `road_width_ft` | 502 | Parcel Characteristic |
| **2** | `land_type` | 267 | Zoning & Use |
| **3** | `locality_name` | 260 | Micro-market Anchor |
| **4** | `area_sqft` | 214 | Parcel Characteristic |
| **5** | `dist_commercial_hub_km` | 145 | Urban Accessibility |
| **6** | `dist_main_road_km` | 136 | Urban Accessibility |
| **7** | `dist_school_km` | 129 | Civic Amenities |
| **8** | `dist_city_centre_km` | 127 | Regional Macro Accessibility |
| **9** | `latitude` | 116 | Spatial Coordinate |
| **10** | `dist_nearest_hospital_project_km` | 111 | Infrastructure Corridor |
| **11** | `dist_railway_km` | 108 | Transit Accessibility |
| **12** | `dist_hospital_km` | 105 | Civic Amenities |
| **13** | `nearest_project_weighted_influence` | 96 | Infrastructure Proximity |
| **14** | `dist_bus_stand_km` | 93 | Transit Accessibility |
| **15** | `longitude` | 91 | Spatial Coordinate |

---

## 6. Persisted Artifacts & Storage Registry

All artifacts from the baseline run are stored in `models_store/baseline_lightgbm/`:

- [`model.joblib`](file:///c:/Users/DELL/Desktop/madurai%20real%20estate%20investment%20and%20predictor/madurai-land-intelligence/models_store/baseline_lightgbm/model.joblib): Serialized LightGBM regressor.
- [`preprocessor.joblib`](file:///c:/Users/DELL/Desktop/madurai%20real%20estate%20investment%20and%20predictor/madurai-land-intelligence/models_store/baseline_lightgbm/preprocessor.joblib): Fitted `ParcelPreprocessor` with learned categorical mappings.
- [`metrics.json`](file:///c:/Users/DELL/Desktop/madurai%20real%20estate%20investment%20and%20predictor/madurai-land-intelligence/models_store/baseline_lightgbm/metrics.json): JSON record of naive baseline, LightGBM, comparison deltas, and CV diagnostics.
- [`metadata.json`](file:///c:/Users/DELL/Desktop/madurai%20real%20estate%20investment%20and%20predictor/madurai-land-intelligence/models_store/baseline_lightgbm/metadata.json): Complete reproducibility payload with hyperparameter settings, column exclusions, and synthetic data disclaimers.
- [`feature_importance.csv`](file:///c:/Users/DELL/Desktop/madurai%20real%20estate%20investment%20and%20predictor/madurai-land-intelligence/models_store/baseline_lightgbm/feature_importance.csv): Complete ranked table of feature split importances.

---

## 7. CLI Usage

The training pipeline can be executed or re-run from the command line:

```powershell
# Standard run with default parameters
.\.venv\Scripts\python.exe -m ml.training.train

# Custom run with specific seed, test split, and output path
.\.venv\Scripts\python.exe -m ml.training.train `
    --data data/processed/parcels_with_projects.csv `
    --output models_store/baseline_lightgbm `
    --test-size 0.20 `
    --seed 42

# Fast run skipping secondary cross-validation diagnostic
.\.venv\Scripts\python.exe -m ml.training.train --no-cv
```

---

## 8. Verification & Test Suite

The test suite in [`tests/test_modeling.py`](file:///c:/Users/DELL/Desktop/madurai%20real%20estate%20investment%20and%20predictor/madurai-land-intelligence/tests/test_modeling.py) covers:
1. Target validation (accepting valid prices, rejecting nulls, non-finite values, negatives, and prices below 250 ₹/sqft).
2. Feature matrix extraction and strict exclusion of leaking and ID columns.
3. Preprocessor leak-free behavior and handling of unseen categorical levels at inference time.
4. Deterministic and disjoint train/test splitting.
5. Naive median baseline mathematical correctness (strictly predicting training median).
6. Regression metric computation accuracy, zero-variance target handling, and non-finite error handling.
7. End-to-end LightGBM model training reproducibility with fixed random seed.
8. Artifact loading and scoring of sample parcel rows.

Run full verification:
```powershell
.\.venv\Scripts\pytest.exe -v
# Result: 47 passed, 1 warning (starlette deprecation) in 4.92s
```
