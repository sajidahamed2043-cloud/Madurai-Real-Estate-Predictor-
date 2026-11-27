# Results and Limitations — Madurai Real Estate Predictor

## Data

The dataset at `data/processed/parcels_with_projects.csv` contains 6000 parcel rows (`is_synthetic=True`) across 18 Madurai micro-market localities (`333` to `334` parcels per locality) [metadata.json, generate_parcels.py]. Parcel coordinates are sampled with Gaussian jitter around each locality centroid, and prices are generated deterministically by a synthetic multiplicative formula combining a per-locality `base_price_per_sqft`, `ZONE_PRICE_MODIFIER`, `LAND_TYPE_PRICE_MULTIPLIERS`, a log-scaled `road_width_ft` multiplier, an exponential proximity decay term over seven facility distance columns (`dist_city_centre_km`, `dist_commercial_hub_km`, `dist_main_road_km`, `dist_bus_stand_km`, `dist_railway_km`, `dist_hospital_km`, `dist_school_km`), and lognormal noise (`sigma=0.095`), clipped at a minimum of `250.0` INR/sqft [generate_parcels.py]. `guideline_value_per_sqft` is derived from `price_per_sqft` in the generator and was excluded from training to avoid target leakage [generate_parcels.py, ml/training/config.py]. On the 6,000-row processed dataset, `price_per_sqft` has mean `6624.020295` INR/sqft, median `6317.425000` INR/sqft, min `504.12` INR/sqft, and max `18942.01` INR/sqft [reproduce_results.py, metadata.json]. Empirical real-world Madurai transaction prices are unknown (NOT SOURCED).

## Model

The saved baseline model at `models_store/baseline_lightgbm/model.joblib` is a `lightgbm.LGBMRegressor` trained on an 80:20 random split (`4800` training rows, `1200` test rows) with `random_seed=42` [metadata.json, ml/training/config.py]. Hyperparameters from `ml/training/config.py` are `objective='regression'`, `metric='rmse'`, `n_estimators=100`, `learning_rate=0.05`, `num_leaves=31`, `subsample=0.8`, `colsample_bytree=0.8`, `random_state=42` [ml/training/config.py, metadata.json]. The saved baseline model uses 29 features (7 categorical, 22 numeric): locality_name, zone_type, land_type, nearest_project_name, nearest_project_category, nearest_project_stage_as_of_date, nearest_project_location_precision, latitude, longitude, area_sqft, road_width_ft, dist_main_road_km, dist_bus_stand_km, dist_railway_km, dist_hospital_km, dist_school_km, dist_commercial_hub_km, dist_city_centre_km, nearest_project_distance_km, nearest_project_stage_weight, nearest_project_weighted_influence, project_count_within_3km, project_count_within_5km, weighted_influence_within_3km, weighted_influence_within_5km, dist_nearest_metro_km, dist_nearest_ring_road_km, dist_nearest_it_park_km, dist_nearest_hospital_project_km [metadata.json]. The opt-in Module 4 pipeline adds 12 database-derived `infra_*` numeric features (infra_count_total, infra_count_completed, infra_count_under_construction, infra_count_approved_or_proposed, infra_count_cancelled, infra_weighted_score, infra_nearest_completed_km, infra_type_road_ring_weight, infra_type_it_park_weight, infra_type_transit_weight, infra_type_social_weight, infra_type_policy_weight), for 41 features total [ml/training/train.py, src/infrastructure/features.py].

## Results

On the 1,200-row held-out test split, the saved LightGBM model achieves MAE `532.7282` INR/sqft, RMSE `763.0802` INR/sqft, and R2 `0.961184`, compared to the naive training-median baseline (`6264.9350` INR/sqft) with MAE `3303.0392` INR/sqft, RMSE `3894.1628` INR/sqft, and R2 `-0.010881` [reproduce_results.py, metrics.json]. In contrast, the 5-fold locality-grouped cross-validation diagnostic on the training split yields mean MAE `2711.20` INR/sqft, mean RMSE `3299.57` INR/sqft, and mean R2 `-0.8285` (Fold 1: -5.04616, Fold 2: 0.503976, Fold 3: -0.239018, Fold 4: 0.393539, Fold 5: 0.245148) [locality_cv_run.json]. Hold-out random-split accuracy is high because every locality appears in both train and test splits, whereas locality-grouped CV holds out entire localities whose per-locality baseline price levels cannot be inferred from coordinates alone [locality_cv_run.json].

| Evaluation | MAE (INR/sqft) | RMSE (INR/sqft) | R2 |
|---|---:|---:|---:|
| Naive Baseline (Test Split, n=1200) [reproduce_results.py, metrics.json] | 3303.0392 | 3894.1628 | -0.010881 |
| LightGBM Baseline (Test Split, n=1200) [reproduce_results.py, metrics.json] | 532.7282 | 763.0802 | 0.961184 |
| LightGBM 5-Fold Locality-Grouped CV Mean [locality_cv_run.json] | 2711.20 | 3299.57 | -0.8285 |

## Feature importance

Global SHAP importance on the 1,200-row test split shows that `locality_name` (`1970.733834`) and `land_type` (`985.808859`) dominate all other predictors [global_importance.csv]. This matches the synthetic data generator, where `base_price_per_sqft` is assigned per locality and `LAND_TYPE_PRICE_MULTIPLIERS` scales commercial, residential, and agricultural parcels directly [generate_parcels.py].

| Feature | Mean Abs SHAP (INR/sqft) [global_importance.csv] |
|---|---:|
| locality_name | 1970.733834 |
| land_type | 985.808859 |
| zone_type | 597.915942 |
| road_width_ft | 354.055602 |
| weighted_influence_within_5km | 202.759770 |
| dist_railway_km | 85.710545 |
| dist_main_road_km | 78.398428 |
| dist_nearest_hospital_project_km | 56.938588 |
| longitude | 56.207527 |
| dist_hospital_km | 47.388731 |

## Infrastructure finding

The trained model does not respond meaningfully to Module 4's `infra_*` features because the synthetic `price_per_sqft` target was generated without using them [generate_parcels.py, reproduce_results.py]. Adding one hypothetical `it_park` project (`status="under_construction"`, `distance_km=1.0`, `impact_weight=0.8` at `5.0` km radius) across 50 test-split parcels per locality produces a mean absolute percentage change below `0.05%` in the 41-feature infra-enabled model and exactly `0.0000%` in the 29-feature saved baseline model [reproduce_results.py].

| Tier | Locality (ID) | Links | n | Infra Model Mean Chg (INR/sqft) | Infra Model Mean Abs % | Infra Model Max Abs (INR/sqft) | Saved Baseline Mean Chg | Saved Baseline Mean Abs % | Saved Baseline Max Abs |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
| High-link | Tallakulam (7) | 24 | 50 | +1.71 | 0.0490% | 25.65 | +0.00 | 0.0000% | 0.00 |
| Median-link | Iyer Bungalow (10) | 18 | 50 | -0.64 | 0.0118% | 15.96 | +0.00 | 0.0000% | 0.00 |
| Fewest-links | Thirunagar (15) | 5 | 50 | +0.00 | 0.0000% | 0.00 | +0.00 | 0.0000% | 0.00 |

## Fair-price checker

`check_fair_price` compares a parcel's asking price against the saved LightGBM prediction using an inclusive symmetric tolerance band of `±10.0%` (`valuation.fair_price_tolerance_pct` in `config.yaml`, an assumption) and returns the top 5 SHAP contributions from `explain_parcel` [config.yaml, ml/valuation/fair_price.py]. On the first test-split parcel (`locality_name=Anna Nagar`), the predicted price is `8225.59` INR/sqft, `band_low` is `7403.03` INR/sqft, `band_high` is `9048.15` INR/sqft, and an asking price 15% above prediction (`9459.43` INR/sqft, `price_gap_pct=15.00%`) receives verdict `"overpriced"` [reproduce_results.py].

## Infrastructure simulator

Because the ML model does not price `infra_*` features, `simulate_infra_uplift` applies a rule-based uplift on top of the saved LightGBM baseline estimate: `uplift_fraction = (uplift_pct_per_unit_impact / 100) * impact_weight * status_multiplier`, where `uplift_pct_per_unit_impact=2.0` and `status_multipliers` (`proposed=0.5`, `approved=0.75`, `under_construction=1.0`, `completed=1.0`) are explicit assumptions rather than fitted parameters [config.yaml, ml/simulation/infra_impact.py]. For Goripalayam (`locality_id=2`) with an `under_construction` `it_park` at `1.0` km (`impact_weight=0.8`), `baseline_mean_price` is `11095.39` INR/sqft, `uplift_mean_amount` is `177.53` INR/sqft, and `combined_mean_price` is `11272.92` INR/sqft, accompanied verbatim by `assumption_note`: `"Infrastructure uplift is a rule-based assumption, not a model output."` [reproduce_results.py].

| Uplift Coefficient (`uplift_pct_per_unit_impact`) | Uplift Fraction | Baseline Mean (INR/sqft) | Uplift Mean (INR/sqft) | Combined Mean (INR/sqft) |
|---:|---:|---:|---:|---:|
| 1.0% | 0.0080 | 11095.39 | 88.76 | 11184.16 |
| 2.0% | 0.0160 | 11095.39 | 177.53 | 11272.92 |
| 5.0% | 0.0400 | 11095.39 | 443.82 | 11539.21 |

## Limitations

All 6,000 parcel records and all 32 seeded infrastructure projects are synthetic or unverified academic approximations, so absolute price levels do not represent empirical Madurai registration or market values [metadata.json, data/seed/infrastructure_projects.json]. Because the synthetic parcel prices were not generated from Module 4's `infra_*` features, the ML model cannot learn causal infrastructure capitalisation from this dataset [generate_parcels.py, reproduce_results.py]. Out-of-locality generalisation is weak (`mean_r2=-0.8285`, `mean_rmse=3299.57` INR/sqft across 5-fold locality-grouped CV) because `locality_name` dominates (`mean_abs_shap=1970.733834` INR/sqft) and unseen localities lack a learned baseline price anchor [locality_cv_run.json, global_importance.csv]. The `±10.0%` fair-price band is narrower than the out-of-locality RMSE (`3299.57` INR/sqft), meaning fair-price verdicts are only calibrated within the 18 known localities [config.yaml, locality_cv_run.json]. Fair-price verdicts are supported only for the 18 localities in the training data; they are not validated for other areas [locality_cv_run.json]. Finally, the `2.0%` uplift coefficient and status multipliers in `config.yaml` are uncited assumptions and require empirical justification before real-world use [config.yaml].

## Reproducibility

From the `madurai-land-intelligence/` project root in PowerShell (with `DEFAULT_RANDOM_SEED=42` in `ml/training/config.py`), run `.\.venv\Scripts\python.exe reproduce_results.py` to verify all saved metrics against `metadata.json` and `metrics.json` within `1e-6`, recompute the Step 1 effect-size table and worked examples, and regenerate this document [reproduce_results.py]. Run `.\.venv\Scripts\python.exe -m pytest tests -q` to verify the full test suite across Modules 1 through 7 [reproduce_results.py].
