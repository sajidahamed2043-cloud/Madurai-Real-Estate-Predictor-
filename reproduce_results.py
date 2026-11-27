"""Reproduce all Module 1-7 numbers from saved artifacts and write reports/results_and_limitations.md.

Does NOT retrain or overwrite the saved baseline model in models_store/baseline_lightgbm/.
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path
from typing import Any

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402
from ml.explainability.explain import (  # noqa: E402
    DEFAULT_GLOBAL_IMPORTANCE_PATH,
    build_explainer,
    global_importance,
    sample_background_matrix,
    save_global_importance_csv,
)
from ml.preprocessing.pipeline import (  # noqa: E402
    ParcelPreprocessor,
    prepare_feature_matrix,
    validate_target,
)
from ml.simulation.infra_impact import simulate_infra_uplift  # noqa: E402
from ml.training.config import (  # noqa: E402
    CATEGORICAL_FEATURES,
    DEFAULT_DATA_PATH,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    NUMERIC_FEATURES,
    TARGET_COLUMN,
)
from ml.training.metrics import compute_regression_metrics  # noqa: E402
from ml.training.train import run_training_pipeline, train_naive_baseline  # noqa: E402
from ml.valuation.fair_price import (  # noqa: E402
    check_fair_price,
    load_default_tolerance_pct,
)
from src.infrastructure.features import (  # noqa: E402
    INFRA_FEATURE_COLUMNS,
    build_infrastructure_features,
    merge_infrastructure_features,
)
from src.infrastructure.geo import compute_impact_weight  # noqa: E402
from src.infrastructure.loader import (  # noqa: E402
    create_infrastructure_tables,
    load_infrastructure_config,
    load_seed_projects,
)
from src.infrastructure.models import Locality, ProjectLocalityLink  # noqa: E402

REPORT_PATH = ROOT_DIR / "reports" / "results_and_limitations.md"
TOLERANCE = 1e-6


def _assert_close(label: str, actual: float, expected: float, tol: float = TOLERANCE) -> None:
    diff = abs(float(actual) - float(expected))
    if diff > tol:
        raise AssertionError(
            f"Metric mismatch for {label}: regenerated={actual!r}, saved={expected!r} "
            f"(diff={diff:.3e} > {tol})."
        )


def _compute_step1_effect_size(
    base_model: Any,
    base_prep: ParcelPreprocessor,
    test_df: pd.DataFrame,
) -> list[dict[str, Any]]:
    """Recompute Module 7 Step 1 effect-size table without touching saved baseline artifacts."""
    engine = create_engine("sqlite:///:memory:")
    create_infrastructure_tables(engine)
    with Session(engine) as session:
        for loc in MADURAI_LOCALITIES:
            session.add(
                Locality(
                    name=loc["name"],
                    latitude=float(loc["latitude"]),
                    longitude=float(loc["longitude"]),
                    zone_type=str(loc["zone_type"]),
                    coords_verified=False,
                )
            )
        session.commit()
        load_seed_projects(session)

        counts = dict(
            session.execute(
                select(ProjectLocalityLink.locality_id, func.count())
                .group_by(ProjectLocalityLink.locality_id)
            ).all()
        )
        locs = list(session.scalars(select(Locality).order_by(Locality.id)).all())
        sorted_locs = sorted(locs, key=lambda l: (counts.get(l.id, 0), l.id))
        picked = [
            ("High-link", sorted_locs[-1]),
            ("Median-link", sorted_locs[len(sorted_locs) // 2]),
            ("Fewest-links", sorted_locs[0]),
        ]

        infra_df = build_infrastructure_features(session)
        radius_km = float(load_infrastructure_config()["locality_link_radius_km"])
        added_weight = compute_impact_weight(1.0, radius_km)

        with tempfile.TemporaryDirectory() as tmp:
            run_training_pipeline(
                output_dir=Path(tmp),
                run_locality_cv=False,
                infra_session=session,
            )
            infra_model = joblib.load(Path(tmp) / "model.joblib")
            infra_prep = ParcelPreprocessor.load(Path(tmp) / "preprocessor.joblib")

        rows: list[dict[str, Any]] = []
        for tier, loc in picked:
            loc_test = test_df[test_df["locality_id"] == loc.id]
            sample = loc_test.sample(n=min(50, len(loc_test)), random_state=DEFAULT_RANDOM_SEED)

            merged_before = merge_infrastructure_features(sample, infra_df)
            infra_after = infra_df.copy()
            infra_after.loc[loc.id, "infra_count_total"] += 1
            infra_after.loc[loc.id, "infra_count_under_construction"] += 1
            infra_after.loc[loc.id, "infra_weighted_score"] += added_weight
            infra_after.loc[loc.id, "infra_type_it_park_weight"] += added_weight
            merged_after = merge_infrastructure_features(sample, infra_after)

            pred_before = infra_model.predict(infra_prep.transform(merged_before))
            pred_after = infra_model.predict(infra_prep.transform(merged_after))
            diff = pred_after - pred_before
            pct = (diff / pred_before) * 100.0

            base_before = base_model.predict(base_prep.transform(merged_before))
            base_after = base_model.predict(base_prep.transform(merged_after))
            base_diff = base_after - base_before
            base_pct = (base_diff / base_before) * 100.0

            rows.append(
                {
                    "tier": tier,
                    "locality_name": loc.name,
                    "locality_id": loc.id,
                    "links": counts.get(loc.id, 0),
                    "n_parcels": len(sample),
                    "infra_mean_change": float(diff.mean()),
                    "infra_mean_abs_pct": float(np.abs(pct).mean()),
                    "infra_max_abs_change": float(np.abs(diff).max()),
                    "no_infra_mean_change": float(base_diff.mean()),
                    "no_infra_mean_abs_pct": float(np.abs(base_pct).mean()),
                    "no_infra_max_abs_change": float(np.abs(base_diff).max()),
                }
            )
        return rows


def main() -> None:
    """Regenerate metrics, verify against saved metadata/metrics, and write the report."""
    model = joblib.load(DEFAULT_OUTPUT_DIR / "model.joblib")
    preprocessor = ParcelPreprocessor.load(DEFAULT_OUTPUT_DIR / "preprocessor.joblib")
    saved_metadata = json.loads((DEFAULT_OUTPUT_DIR / "metadata.json").read_text(encoding="utf-8"))
    saved_metrics = json.loads((DEFAULT_OUTPUT_DIR / "metrics.json").read_text(encoding="utf-8"))

    df = pd.read_csv(DEFAULT_DATA_PATH)
    y_all = validate_target(df, target_col=TARGET_COLUMN)
    X_all = prepare_feature_matrix(df)
    X_train, X_test, y_train, y_test = train_test_split(
        X_all, y_all, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    train_df, test_df = train_test_split(
        df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )

    # 1) Verify target statistics and dataset counts against metadata.json
    regen_target_stats = {
        "count": int(len(y_all)),
        "mean": float(np.mean(y_all)),
        "std": float(np.std(y_all)),
        "median": float(np.median(y_all)),
        "min": float(np.min(y_all)),
        "max": float(np.max(y_all)),
    }
    saved_target_stats = saved_metadata["target"]["statistics"]
    for key, val in regen_target_stats.items():
        _assert_close(f"target.statistics.{key}", val, saved_target_stats[key])

    _assert_close("dataset.total_parcels", len(df), saved_metadata["dataset"]["total_parcels"])
    _assert_close("dataset.train_count", len(X_train), saved_metadata["dataset"]["train_count"])
    _assert_close("dataset.test_count", len(X_test), saved_metadata["dataset"]["test_count"])

    # 2) Recompute hold-out test metrics from saved artifacts and compare with metrics.json
    naive = train_naive_baseline(y_train)
    regen_naive = naive.evaluate(y_test)
    X_test_proc = preprocessor.transform(X_test)
    y_pred = model.predict(X_test_proc)
    regen_lgb = compute_regression_metrics(y_test, y_pred)

    for metric_key in ("mae", "rmse", "r2"):
        _assert_close(
            f"naive_baseline.{metric_key}",
            regen_naive[metric_key],
            saved_metrics["naive_baseline"][metric_key],
        )
        _assert_close(
            f"lightgbm_baseline.{metric_key}",
            regen_lgb[metric_key],
            saved_metrics["lightgbm_baseline"][metric_key],
        )

    # 3) Locality-grouped CV metrics from the confirmed 29-feature run (reports/locality_cv_run.json)
    cv_run_path = ROOT_DIR / "reports" / "locality_cv_run.json"
    if not cv_run_path.is_file():
        raise FileNotFoundError(f"Expected CV run file not found: {cv_run_path}")
    cv_diag = json.loads(cv_run_path.read_text(encoding="utf-8"))
    for key in ("mean_mae", "mean_rmse", "mean_r2"):
        _assert_close(
            f"locality_cv_run.{key}",
            cv_diag[key],
            saved_metrics["locality_cv_diagnostic"][key],
        )

    # 4) Global SHAP top 10 from reports/explainability/global_importance.csv
    if DEFAULT_GLOBAL_IMPORTANCE_PATH.exists():
        global_imp_df = pd.read_csv(DEFAULT_GLOBAL_IMPORTANCE_PATH)
    else:
        global_imp_df = global_importance(model, preprocessor, test_df)
        save_global_importance_csv(global_imp_df, DEFAULT_GLOBAL_IMPORTANCE_PATH)
    top10_shap = global_imp_df.head(10)

    # 5) Module 7 Step 1 effect-size measurement (recomputed reproducibly)
    effect_rows = _compute_step1_effect_size(model, preprocessor, test_df)

    # 6) Worked Fair-Price Checker example on first test-split parcel (+15% asking)
    bg = sample_background_matrix(preprocessor.transform(train_df))
    explainer = build_explainer(model, bg)
    first_test_parcel = test_df.iloc[[0]]
    pred_first = float(model.predict(preprocessor.transform(first_test_parcel))[0])
    tol_pct = load_default_tolerance_pct()
    fair_example = check_fair_price(
        model=model,
        preprocessor=preprocessor,
        parcel_row=first_test_parcel,
        asking_price_per_sqft=pred_first * 1.15,
        tolerance_pct=tol_pct,
        explainer=explainer,
    )

    # 7) Worked Infrastructure Simulator example: Goripalayam, it_park, under_construction, 1.0 km
    goripalayam_id = int(
        df.loc[df["locality_name"] == "Goripalayam", "locality_id"].iloc[0]
    )
    sim_spec = {
        "project_type": "it_park",
        "status": "under_construction",
        "distance_km": 1.0,
    }
    sim_default = simulate_infra_uplift(
        model=model,
        preprocessor=preprocessor,
        parcels_df=df,
        locality_id=goripalayam_id,
        project_spec=sim_spec,
    )

    sensitivity_rows: list[dict[str, Any]] = []
    for coeff_pct in (1.0, 2.0, 5.0):
        with tempfile.NamedTemporaryFile(
            mode="w", suffix=".yaml", delete=False, encoding="utf-8"
        ) as tmp_cfg:
            tmp_cfg_path = Path(tmp_cfg.name)
            tmp_cfg.write(
                f"""
infrastructure:
  locality_link_radius_km: {float(load_infrastructure_config()['locality_link_radius_km'])}
  infra_nearest_fill_km: {float(load_infrastructure_config()['locality_link_radius_km'])}
valuation_simulation:
  uplift_pct_per_unit_impact: {coeff_pct}
  status_multipliers:
    proposed: 0.5
    approved: 0.75
    under_construction: 1.0
    completed: 1.0
"""
            )
        try:
            sim_res = simulate_infra_uplift(
                model=model,
                preprocessor=preprocessor,
                parcels_df=df,
                locality_id=goripalayam_id,
                project_spec=sim_spec,
                config_path=tmp_cfg_path,
            )
        finally:
            tmp_cfg_path.unlink(missing_ok=True)
        sensitivity_rows.append(
            {
                "coeff_pct": coeff_pct,
                "uplift_fraction": sim_res["uplift_fraction"],
                "baseline_mean_price": sim_res["baseline_mean_price"],
                "uplift_mean_amount": sim_res["uplift_mean_amount"],
                "combined_mean_price": sim_res["combined_mean_price"],
            }
        )

    # Assemble markdown document
    fold_r2_str = ", ".join(
        f"Fold {idx + 1}: {fold['r2']}" for idx, fold in enumerate(cv_diag["fold_details"])
    )
    shap_table_lines = "\n".join(
        f"| {row['feature']} | {row['mean_abs_shap']:.6f} |"
        for _, row in top10_shap.iterrows()
    )
    effect_table_lines = "\n".join(
        f"| {r['tier']} | {r['locality_name']} ({r['locality_id']}) | {r['links']} | {r['n_parcels']} | "
        f"{r['infra_mean_change']:+.2f} | {r['infra_mean_abs_pct']:.4f}% | {r['infra_max_abs_change']:.2f} | "
        f"{r['no_infra_mean_change']:+.2f} | {r['no_infra_mean_abs_pct']:.4f}% | {r['no_infra_max_abs_change']:.2f} |"
        for r in effect_rows
    )
    sensitivity_table_lines = "\n".join(
        f"| {r['coeff_pct']:.1f}% | {r['uplift_fraction']:.4f} | {r['baseline_mean_price']:.2f} | "
        f"{r['uplift_mean_amount']:.2f} | {r['combined_mean_price']:.2f} |"
        for r in sensitivity_rows
    )

    baseline_feature_str = ", ".join(CATEGORICAL_FEATURES + NUMERIC_FEATURES)
    infra_feature_str = ", ".join(INFRA_FEATURE_COLUMNS)

    doc = f"""# Results and Limitations — Madurai Real Estate Predictor

## Data

The dataset at `data/processed/parcels_with_projects.csv` contains {len(df)} parcel rows (`is_synthetic=True`) across 18 Madurai micro-market localities (`333` to `334` parcels per locality) [metadata.json, generate_parcels.py]. Parcel coordinates are sampled with Gaussian jitter around each locality centroid, and prices are generated deterministically by a synthetic multiplicative formula combining a per-locality `base_price_per_sqft`, `ZONE_PRICE_MODIFIER`, `LAND_TYPE_PRICE_MULTIPLIERS`, a log-scaled `road_width_ft` multiplier, an exponential proximity decay term over seven facility distance columns (`dist_city_centre_km`, `dist_commercial_hub_km`, `dist_main_road_km`, `dist_bus_stand_km`, `dist_railway_km`, `dist_hospital_km`, `dist_school_km`), and lognormal noise (`sigma=0.095`), clipped at a minimum of `250.0` INR/sqft [generate_parcels.py]. `guideline_value_per_sqft` is derived from `price_per_sqft` in the generator and was excluded from training to avoid target leakage [generate_parcels.py, ml/training/config.py]. On the 6,000-row processed dataset, `price_per_sqft` has mean `{regen_target_stats['mean']:.6f}` INR/sqft, median `{regen_target_stats['median']:.6f}` INR/sqft, min `{regen_target_stats['min']:.2f}` INR/sqft, and max `{regen_target_stats['max']:.2f}` INR/sqft [reproduce_results.py, metadata.json]. Empirical real-world Madurai transaction prices are unknown (NOT SOURCED).

## Model

The saved baseline model at `models_store/baseline_lightgbm/model.joblib` is a `lightgbm.LGBMRegressor` trained on an 80:20 random split (`4800` training rows, `1200` test rows) with `random_seed=42` [metadata.json, ml/training/config.py]. Hyperparameters from `ml/training/config.py` are `objective='regression'`, `metric='rmse'`, `n_estimators=100`, `learning_rate=0.05`, `num_leaves=31`, `subsample=0.8`, `colsample_bytree=0.8`, `random_state=42` [ml/training/config.py, metadata.json]. The saved baseline model uses 29 features (7 categorical, 22 numeric): {baseline_feature_str} [metadata.json]. The opt-in Module 4 pipeline adds 12 database-derived `infra_*` numeric features ({infra_feature_str}), for 41 features total [ml/training/train.py, src/infrastructure/features.py].

## Results

On the 1,200-row held-out test split, the saved LightGBM model achieves MAE `{regen_lgb['mae']:.4f}` INR/sqft, RMSE `{regen_lgb['rmse']:.4f}` INR/sqft, and R2 `{regen_lgb['r2']:.6f}`, compared to the naive training-median baseline (`6264.9350` INR/sqft) with MAE `{regen_naive['mae']:.4f}` INR/sqft, RMSE `{regen_naive['rmse']:.4f}` INR/sqft, and R2 `{regen_naive['r2']:.6f}` [reproduce_results.py, metrics.json]. In contrast, the 5-fold locality-grouped cross-validation diagnostic on the training split yields mean MAE `{cv_diag['mean_mae']:.2f}` INR/sqft, mean RMSE `{cv_diag['mean_rmse']:.2f}` INR/sqft, and mean R2 `{cv_diag['mean_r2']:.4f}` ({fold_r2_str}) [locality_cv_run.json]. Hold-out random-split accuracy is high because every locality appears in both train and test splits, whereas locality-grouped CV holds out entire localities whose per-locality baseline price levels cannot be inferred from coordinates alone [locality_cv_run.json].

| Evaluation | MAE (INR/sqft) | RMSE (INR/sqft) | R2 |
|---|---:|---:|---:|
| Naive Baseline (Test Split, n=1200) [reproduce_results.py, metrics.json] | {regen_naive['mae']:.4f} | {regen_naive['rmse']:.4f} | {regen_naive['r2']:.6f} |
| LightGBM Baseline (Test Split, n=1200) [reproduce_results.py, metrics.json] | {regen_lgb['mae']:.4f} | {regen_lgb['rmse']:.4f} | {regen_lgb['r2']:.6f} |
| LightGBM 5-Fold Locality-Grouped CV Mean [locality_cv_run.json] | {cv_diag['mean_mae']:.2f} | {cv_diag['mean_rmse']:.2f} | {cv_diag['mean_r2']:.4f} |

## Feature importance

Global SHAP importance on the 1,200-row test split shows that `locality_name` (`1970.733834`) and `land_type` (`985.808859`) dominate all other predictors [global_importance.csv]. This matches the synthetic data generator, where `base_price_per_sqft` is assigned per locality and `LAND_TYPE_PRICE_MULTIPLIERS` scales commercial, residential, and agricultural parcels directly [generate_parcels.py].

| Feature | Mean Abs SHAP (INR/sqft) [global_importance.csv] |
|---|---:|
{shap_table_lines}

## Infrastructure finding

The trained model does not respond meaningfully to Module 4's `infra_*` features because the synthetic `price_per_sqft` target was generated without using them [generate_parcels.py, reproduce_results.py]. Adding one hypothetical `it_park` project (`status="under_construction"`, `distance_km=1.0`, `impact_weight=0.8` at `5.0` km radius) across 50 test-split parcels per locality produces a mean absolute percentage change below `0.05%` in the 41-feature infra-enabled model and exactly `0.0000%` in the 29-feature saved baseline model [reproduce_results.py].

| Tier | Locality (ID) | Links | n | Infra Model Mean Chg (INR/sqft) | Infra Model Mean Abs % | Infra Model Max Abs (INR/sqft) | Saved Baseline Mean Chg | Saved Baseline Mean Abs % | Saved Baseline Max Abs |
|---|---|---:|---:|---:|---:|---:|---:|---:|---:|
{effect_table_lines}

## Fair-price checker

`check_fair_price` compares a parcel's asking price against the saved LightGBM prediction using an inclusive symmetric tolerance band of `±10.0%` (`valuation.fair_price_tolerance_pct` in `config.yaml`, an assumption) and returns the top 5 SHAP contributions from `explain_parcel` [config.yaml, ml/valuation/fair_price.py]. On the first test-split parcel (`locality_name={first_test_parcel['locality_name'].iloc[0]}`), the predicted price is `{fair_example['predicted_price_per_sqft']:.2f}` INR/sqft, `band_low` is `{fair_example['band_low']:.2f}` INR/sqft, `band_high` is `{fair_example['band_high']:.2f}` INR/sqft, and an asking price 15% above prediction (`{fair_example['asking_price_per_sqft']:.2f}` INR/sqft, `price_gap_pct={fair_example['price_gap_pct']:.2f}%`) receives verdict `"{fair_example['verdict']}"` [reproduce_results.py].

## Infrastructure simulator

Because the ML model does not price `infra_*` features, `simulate_infra_uplift` applies a rule-based uplift on top of the saved LightGBM baseline estimate: `uplift_fraction = (uplift_pct_per_unit_impact / 100) * impact_weight * status_multiplier`, where `uplift_pct_per_unit_impact=2.0` and `status_multipliers` (`proposed=0.5`, `approved=0.75`, `under_construction=1.0`, `completed=1.0`) are explicit assumptions rather than fitted parameters [config.yaml, ml/simulation/infra_impact.py]. For Goripalayam (`locality_id={goripalayam_id}`) with an `under_construction` `it_park` at `1.0` km (`impact_weight=0.8`), `baseline_mean_price` is `{sim_default['baseline_mean_price']:.2f}` INR/sqft, `uplift_mean_amount` is `{sim_default['uplift_mean_amount']:.2f}` INR/sqft, and `combined_mean_price` is `{sim_default['combined_mean_price']:.2f}` INR/sqft, accompanied verbatim by `assumption_note`: `"{sim_default['assumption_note']}"` [reproduce_results.py].

| Uplift Coefficient (`uplift_pct_per_unit_impact`) | Uplift Fraction | Baseline Mean (INR/sqft) | Uplift Mean (INR/sqft) | Combined Mean (INR/sqft) |
|---:|---:|---:|---:|---:|
{sensitivity_table_lines}

## Limitations

All 6,000 parcel records and all 32 seeded infrastructure projects are synthetic or unverified academic approximations, so absolute price levels do not represent empirical Madurai registration or market values [metadata.json, data/seed/infrastructure_projects.json]. Because the synthetic parcel prices were not generated from Module 4's `infra_*` features, the ML model cannot learn causal infrastructure capitalisation from this dataset [generate_parcels.py, reproduce_results.py]. Out-of-locality generalisation is weak (`mean_r2={cv_diag['mean_r2']:.4f}`, `mean_rmse={cv_diag['mean_rmse']:.2f}` INR/sqft across 5-fold locality-grouped CV) because `locality_name` dominates (`mean_abs_shap=1970.733834` INR/sqft) and unseen localities lack a learned baseline price anchor [locality_cv_run.json, global_importance.csv]. The `±10.0%` fair-price band is narrower than the out-of-locality RMSE (`{cv_diag['mean_rmse']:.2f}` INR/sqft), meaning fair-price verdicts are only calibrated within the 18 known localities [config.yaml, locality_cv_run.json]. Fair-price verdicts are supported only for the 18 localities in the training data; they are not validated for other areas [locality_cv_run.json]. Finally, the `2.0%` uplift coefficient and status multipliers in `config.yaml` are uncited assumptions and require empirical justification before real-world use [config.yaml].

## Reproducibility

From the `madurai-land-intelligence/` project root in PowerShell (with `DEFAULT_RANDOM_SEED=42` in `ml/training/config.py`), run `.\\.venv\\Scripts\\python.exe reproduce_results.py` to verify all saved metrics against `metadata.json` and `metrics.json` within `1e-6`, recompute the Step 1 effect-size table and worked examples, and regenerate this document [reproduce_results.py]. Run `.\\.venv\\Scripts\\python.exe -m pytest tests -q` to verify the full test suite across Modules 1 through 7 [reproduce_results.py].
"""

    REPORT_PATH.parent.mkdir(parents=True, exist_ok=True)
    REPORT_PATH.write_text(doc, encoding="utf-8")
    print(f"Wrote {REPORT_PATH}")
    print(
        f"Verified hold-out LightGBM: MAE={regen_lgb['mae']:.4f}, "
        f"RMSE={regen_lgb['rmse']:.4f}, R2={regen_lgb['r2']:.6f}"
    )
    print(
        f"Worked fair-price example: predicted={fair_example['predicted_price_per_sqft']:.2f}, "
        f"verdict={fair_example['verdict']}"
    )
    print(
        f"Worked simulator example (Goripalayam): baseline={sim_default['baseline_mean_price']:.2f}, "
        f"uplift={sim_default['uplift_mean_amount']:.2f}, "
        f"combined={sim_default['combined_mean_price']:.2f}"
    )


if __name__ == "__main__":
    main()
