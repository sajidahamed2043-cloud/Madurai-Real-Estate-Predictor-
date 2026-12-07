# Offline Model Evaluation Report

> **Data notice**: All 6,000 rows in `data/processed/parcels_with_projects.csv` are synthetic demo parcels. Metrics below measure fit and cross-locality transfer on synthetic data only, not empirical real-world Madurai transaction prices.
>
> **Reproducibility**: `random_seed = 42`, `test_size = 0.2`, calibration split = `20%` of training rows (stratified by `locality_name`), runtime = `18.46s`. Regenerate with `.\.venv\Scripts\python.exe scripts/evaluate_models.py`.

## 1. Random 80/20 Split Comparison (4,800 train / 1,200 test)

| model | mae | rmse | mape | r2 | sample_count |
| --- | --- | --- | --- | --- | --- |
| A: Naive Median | 3,303.04 | 3,894.16 | 100.75 | -0.0109 | 1200 |
| B: Ridge (OneHot + StandardScaler) | 671.65 | 891.17 | 14.30 | 0.9471 | 1200 |
| C: LightGBM (Full 29 features) | 532.73 | 763.08 | 8.712 | 0.9612 | 1200 |
| D: LightGBM (No locality_name, 28 features) | 649.09 | 957.35 | 10.10 | 0.9389 | 1200 |

## 2. Leave-One-Locality-Out (LOLO) Pooled Across All 18 Localities

| model | mae | rmse | mape | r2 | sample_count |
| --- | --- | --- | --- | --- | --- |
| A: Naive Median | 3,739.64 | 4,302.69 | 114.13 | -0.2239 | 6000 |
| B: Ridge (OneHot + StandardScaler) | 1,247.96 | 1,589.71 | 26.59 | 0.8329 | 6000 |
| C: LightGBM (Full 29 features) | 2,085.79 | 2,831.88 | 32.62 | 0.4698 | 6000 |
| D: LightGBM (No locality_name, 28 features) | 1,035.54 | 1,448.55 | 20.93 | 0.8613 | 6000 |

### Worst-Extrapolating Localities (Model C — LightGBM Full, Top 5 by MAPE)

| locality_name | mae | rmse | mape | r2 | sample_count |
| --- | --- | --- | --- | --- | --- |
| Othakadai | 1,716.85 | 1,836.54 | 129.44 | -7.3453 | 333 |
| Thiruparankundram | 807.77 | 857.18 | 51.87 | -0.2454 | 333 |
| Simmakkal | 5,382.17 | 5,623.29 | 44.86 | -3.437 | 334 |
| K.K. Nagar | 4,325.12 | 4,547.48 | 40.27 | -2.8827 | 334 |
| S.S. Colony | 3,761.79 | 3,940.63 | 39.13 | -2.8405 | 333 |

### Worst-Extrapolating Localities (Model D — LightGBM Without `locality_name`, Top 5 by MAPE)

| locality_name | mae | rmse | mape | r2 | sample_count |
| --- | --- | --- | --- | --- | --- |
| Othakadai | 1,645.65 | 1,782.03 | 120.73 | -6.8572 | 333 |
| Mattuthavani | 2,693.04 | 2,898.47 | 35.04 | -1.6673 | 333 |
| Sellur | 2,448.57 | 2,627.33 | 31.96 | -1.1943 | 334 |
| Thiruparankundram | 294.94 | 340.56 | 20.94 | 0.8034 | 333 |
| Vilangudi | 586.06 | 700.28 | 17.47 | 0.7343 | 333 |

**Does Model D transfer better than Model C across unseen localities?**
- **Yes — substantially**: Pooled LOLO for Model C is `MAE=2,085.79`, `RMSE=2,831.88`, `MAPE=32.62%`, `R²=0.4698` vs Model D `MAE=1,035.54`, `RMSE=1,448.55`, `MAPE=20.93%`, `R²=0.8613`. Dropping `locality_name` forces LightGBM to learn transferable spatial structure from `zone_type`, coordinates, amenity distances, and project features instead of leaning on `locality_name` (which cannot generalize to an unseen locality). Even so, a ~21% MAPE on unseen localities is still far worse than in-distribution (8.7%–10.1%), so predictions outside the 18 training localities remain unreliable.

## 3. Residual Analysis on 20% Test Set (Model C)

### By Zone Type

| zone_type | sample_count | mean_actual | mean_signed_err | mae | mean_pct_err | mape | p90_abs_pct_err |
| --- | --- | --- | --- | --- | --- | --- | --- |
| core | 294 | 9,992.99 | -48.34 | 771.54 | -1.87 | 7.86 | 17.60 |
| developed | 320 | 9,698.88 | 0.72 | 765.89 | -0.81 | 7.97 | 16.22 |
| developing | 393 | 4,126.56 | -22.53 | 340.96 | -1.88 | 8.6 | 17.77 |
| peripheral | 193 | 1,758.71 | -47.12 | 172.86 | -5.88 | 11.46 | 24.26 |

### By Land Type

| land_type | sample_count | mean_actual | mean_signed_err | mae | mean_pct_err | mape | p90_abs_pct_err |
| --- | --- | --- | --- | --- | --- | --- | --- |
| agricultural | 127 | 1,206.93 | -80.91 | 138.37 | -9.25 | 13.08 | 26.02 |
| commercial | 289 | 10,632.47 | 59.26 | 788.22 | -0.48 | 7.58 | 16.63 |
| residential | 784 | 6,092.71 | -49.46 | 502.43 | -1.74 | 8.42 | 17.46 |

### By Predicted-Price Decile

| pred_decile | sample_count | mean_actual | mean_signed_err | mae | mean_pct_err | mape | p90_abs_pct_err |
| --- | --- | --- | --- | --- | --- | --- | --- |
| D01 (796-1,794) | 120 | 1,153.60 | -62.76 | 126.61 | -8.52 | 12.77 | 25.34 |
| D02 (1,794-3,029) | 120 | 2,321.13 | -36.08 | 202.99 | -2.8 | 9.17 | 17.94 |
| D03 (3,029-3,962) | 120 | 3,436.19 | -3.8 | 294.83 | -1.44 | 8.83 | 17.95 |
| D04 (3,962-4,842) | 120 | 4,398.03 | 0.83 | 374.89 | -1.27 | 8.7 | 17.09 |
| D05 (4,842-6,641) | 120 | 5,666.29 | 29.27 | 444.11 | -0.65 | 8 | 17.79 |
| D06 (6,641-8,238) | 120 | 7,413.20 | -150.52 | 604.80 | -2.96 | 8.23 | 16.32 |
| D07 (8,238-9,041) | 120 | 8,638.03 | -74.99 | 729.58 | -1.92 | 8.5 | 17.05 |
| D08 (9,041-9,815) | 120 | 9,458.30 | 67.14 | 720.78 | -0.29 | 7.6 | 18.52 |
| D09 (9,815-12,117) | 120 | 10,733.44 | -138.03 | 777.25 | -2.2 | 7.43 | 15.59 |
| D10 (12,117-17,156) | 120 | 13,471.38 | 102.85 | 1,051.45 | -0.3 | 7.91 | 17.41 |

Full per-locality residuals are saved in `residuals_by_locality.csv`.

## 4. Split Conformal Prediction Intervals (Model C, Relative Scores `|y - yhat| / yhat`)

### In-Distribution Test Set (Overall)

| target_coverage | n_cal | quantile_rank_1based | q_hat_relative | empirical_coverage | mean_width_inr | median_width_inr |
| --- | --- | --- | --- | --- | --- | --- |
| 0.8 | 960.00 | 769.00 | 0.1356 | 0.7925 | 1,814.75 | 1,819.62 |
| 0.9 | 960.00 | 865.00 | 0.1763 | 0.9092 | 2,358.09 | 2,364.42 |

### In-Distribution Test Set by Land Type

| target_coverage | land_type | sample_count | empirical_coverage | mean_width_inr |
| --- | --- | --- | --- | --- |
| 0.8 | agricultural | 127 | 0.6693 | 349.82 |
| 0.8 | commercial | 289 | 0.8304 | 2,869.68 |
| 0.8 | residential | 784 | 0.7985 | 1,663.18 |
| 0.9 | agricultural | 127 | 0.8031 | 454.56 |
| 0.9 | commercial | 289 | 0.9308 | 3,728.86 |
| 0.9 | residential | 784 | 0.9184 | 2,161.14 |

### Cross-Locality Transfer (Calibrated on 17 Localities, Tested on Held-Out 18th)

| target_coverage | mean_coverage | min_coverage | max_coverage | mean_width_inr |
| --- | --- | --- | --- | --- |
| 0.8 | 0.2222 | 0 | 0.8078 | 1,323.45 |
| 0.9 | 0.2709 | 0 | 0.8859 | 1,659.11 |

## Plain-Language Reading of the Results

1. **In-distribution (within the 18 training localities)**: LightGBM (Model C) achieves strong accuracy (`R² = 0.9612`, `MAPE = 8.71%`), beating both the naive median and Ridge regression. Relative split conformal intervals hit their target 80% and 90% coverage closely on the held-out 20% test set because test parcels come from the same 18 localities as calibration.
2. **Heteroscedasticity**: Absolute ₹/sq ft MAE grows sharply with predicted price decile (higher-priced commercial/core parcels have much larger ₹ errors), while percentage error (`MAPE`) stays much more stable across deciles — confirming that **relative** conformal scores `|y - yhat| / yhat` are far better suited than fixed ₹ bands.
3. **Out-of-locality failure (honest limitation)**: When an entire locality is held out in LOLO CV, accuracy collapses for every model and conformal coverage breaks sharply (dropping well below the nominal 80%/90% target on unseen localities, with `min_coverage` near zero on outlier micro-markets). This directly backs the API scope disclaimer: **fair-price bands are valid only for the 18 training localities, never for unseen areas.**

## Model Selection (Production Default: `no_locality`)

Based on the leave-one-locality-out (LOLO) results above (`lolo_pooled_metrics.csv` and `lolo_per_locality.csv`), **Variant D (`lightgbm_no_locality`, 28 features without `locality_name`)** is promoted to the default production model via `config.yaml` (`model.variant: "no_locality"`):

- **Cross-locality transfer**: Dropping `locality_name` cuts pooled LOLO MAE in half (`₹2,085.79 → ₹1,035.54`, `-50.4%`), cuts LOLO RMSE nearly in half (`₹2,831.88 → ₹1,448.55`), and raises pooled LOLO $R^2$ from `0.4698` to `0.8613` — outperforming both Model C and the Ridge linear baseline.
- **In-distribution trade-off**: On the 80/20 split, Model D stays close to Model C (`MAE ₹649.09 vs ₹532.73`, `MAPE 10.10% vs 8.71%`, `R² 0.9389 vs 0.9612`), passes all 18 locality centroid sanity guards (`0.77x–1.32x` of locality average), and produces more interpretable SHAP explanations driven by zone, land use, distances, and project proximity rather than a single locality-name lookup.
- **Rollback / comparison**: The original 29-feature artifacts remain untouched in `models_store/baseline_lightgbm/` and can be selected anytime by setting `model.variant: "full"` in `config.yaml`. The 29-feature API request schema is unchanged (`locality_name` is still accepted and used for context/audit, and ignored as a predictor under `no_locality`).

## Fair-Price Intervals (Split Conformal Calibration)

`POST /api/v1/valuation/fair-price` replaces the fixed ±10% band with **relative split conformal intervals** (`|y - yhat| / yhat`) calibrated via `scripts/calibrate_conformal.py`:

- **Split**: The 4,800 training rows (`seed=42`) are split into `train_proper` (`3,840`) and `calibration` (`960`, stratified by `locality_name`). Refitting `no_locality` on `3,840` rows changes test error minimally (`MAE ₹649.09 → ₹652.08`, `RMSE ₹957.35 → ₹958.36`, `R² 0.9389 → 0.9388`).
- **Global vs land-type-conditional**: Evaluated on the untouched 1,200 test rows under the selection rule (use conditional if worst land-type coverage gets closer to target and mean width grows ≤ 15%). Because the small `agricultural` calibration slice (`n=100`) overshot target coverage (`86.6%` at 80%, `95.3%` at 90%), **`global_relative`** was selected (`q_80 = ±15.95%` → `81.67%` empirical coverage; `q_90 = ±20.94%` → `91.42%` empirical coverage).
- **Graded verdict**: `underpriced` (`< 90% low`), `slightly_underpriced` (`[90% low, 80% low)`), `fair` (`[80% low, 80% high]`), `slightly_overpriced` (`(80% high, 90% high]`), `overpriced` (`> 90% high`). `band_low`/`band_high` equal the 80% interval, and `tolerance_pct` is accepted for backward compatibility but ignored (with a note returned).
