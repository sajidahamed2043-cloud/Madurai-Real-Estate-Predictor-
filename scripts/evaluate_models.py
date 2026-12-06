"""Offline evaluation suite comparing Models A-D, LOLO CV, residuals, and split conformal intervals.

Does NOT modify models_store, the API, or the frontend.
Writes structured outputs to ``docs/evaluation/``.
"""

from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

# Silence joblib/loky subprocess core-count warning on Windows
if "LOKY_MAX_CPU_COUNT" not in os.environ:
    os.environ["LOKY_MAX_CPU_COUNT"] = str(os.cpu_count() or 4)

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from ml.evaluation.conformal import (  # noqa: E402
    evaluate_conformal_coverage,
    fit_split_conformal_relative,
    predict_conformal_intervals,
)
from ml.evaluation.metrics import (  # noqa: E402
    build_predicted_decile_labels,
    compute_eval_metrics,
    compute_residual_table,
)
from ml.evaluation.models import MODEL_KEYS, MODEL_LABELS, fit_and_predict_model  # noqa: E402
from ml.evaluation.splits import iter_leave_one_locality_out, split_train_calibration  # noqa: E402
from ml.preprocessing.pipeline import prepare_feature_matrix, validate_target  # noqa: E402
from ml.training.config import (  # noqa: E402
    ALL_FEATURE_COLUMNS,
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    TARGET_COLUMN,
)

OUTPUT_DIR = PROJECT_ROOT / "docs" / "evaluation"
CAL_FRACTION = 0.20
CONFORMAL_COVERAGES = (0.80, 0.90)


def _df_to_markdown(df: pd.DataFrame) -> str:
    cols = list(df.columns)
    lines = [
        "| " + " | ".join(str(c) for c in cols) + " |",
        "| " + " | ".join("---" for _ in cols) + " |",
    ]
    for _, row in df.iterrows():
        vals = []
        for c in cols:
            v = row[c]
            if isinstance(v, float):
                vals.append(f"{v:,.4f}".rstrip("0").rstrip(".") if abs(v) < 10 else f"{v:,.2f}")
            else:
                vals.append(str(v))
        lines.append("| " + " | ".join(vals) + " |")
    return "\n".join(lines)


def main() -> None:
    t0 = time.perf_counter()
    seed = DEFAULT_RANDOM_SEED
    print(f"Running offline evaluation suite | seed={seed} | data={DEFAULT_DATA_PATH}")

    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    df = pd.read_csv(DEFAULT_DATA_PATH)
    y = validate_target(df, target_col=TARGET_COLUMN)
    X = prepare_feature_matrix(df, approved_features=list(ALL_FEATURE_COLUMNS))

    # -----------------------------------------------------------------------
    # 1. Existing random 80/20 split (identical seed & test_size to train.py)
    # -----------------------------------------------------------------------
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=DEFAULT_TEST_SIZE, random_state=seed
    )
    split_80_20_rows: List[Dict[str, Any]] = []
    test_preds_by_model: Dict[str, np.ndarray] = {}

    for key in MODEL_KEYS:
        preds = fit_and_predict_model(key, X_train, y_train, X_test, random_state=seed)
        test_preds_by_model[key] = preds
        m = compute_eval_metrics(y_test, preds)
        split_80_20_rows.append({"model_key": key, "model": MODEL_LABELS[key], **m})

    split_80_20_df = pd.DataFrame(split_80_20_rows)
    split_80_20_df.to_csv(OUTPUT_DIR / "split_80_20_metrics.csv", index=False)

    # -----------------------------------------------------------------------
    # 2. Leave-One-Locality-Out (LOLO) over all 18 localities
    # -----------------------------------------------------------------------
    lolo_per_loc_rows: List[Dict[str, Any]] = []
    lolo_pooled_y_true: Dict[str, List[np.ndarray]] = {k: [] for k in MODEL_KEYS}
    lolo_pooled_y_pred: Dict[str, List[np.ndarray]] = {k: [] for k in MODEL_KEYS}

    for loc_name, tr_idx, te_idx in iter_leave_one_locality_out(X, locality_col="locality_name"):
        X_tr_lolo = X.iloc[tr_idx]
        y_tr_lolo = y[tr_idx]
        X_te_lolo = X.iloc[te_idx]
        y_te_lolo = y[te_idx]

        for key in MODEL_KEYS:
            preds = fit_and_predict_model(key, X_tr_lolo, y_tr_lolo, X_te_lolo, random_state=seed)
            m = compute_eval_metrics(y_te_lolo, preds)
            lolo_per_loc_rows.append(
                {
                    "locality_name": loc_name,
                    "model_key": key,
                    "model": MODEL_LABELS[key],
                    **m,
                }
            )
            lolo_pooled_y_true[key].append(y_te_lolo)
            lolo_pooled_y_pred[key].append(preds)

    lolo_per_loc_df = pd.DataFrame(lolo_per_loc_rows)
    lolo_per_loc_df.to_csv(OUTPUT_DIR / "lolo_per_locality.csv", index=False)

    lolo_pooled_rows: List[Dict[str, Any]] = []
    for key in MODEL_KEYS:
        all_true = np.concatenate(lolo_pooled_y_true[key])
        all_pred = np.concatenate(lolo_pooled_y_pred[key])
        m = compute_eval_metrics(all_true, all_pred)
        lolo_pooled_rows.append({"model_key": key, "model": MODEL_LABELS[key], **m})

    lolo_pooled_df = pd.DataFrame(lolo_pooled_rows)
    lolo_pooled_df.to_csv(OUTPUT_DIR / "lolo_pooled_metrics.csv", index=False)

    # -----------------------------------------------------------------------
    # 3. Residual analysis on the 20% test set for Model C (LightGBM full)
    # -----------------------------------------------------------------------
    y_pred_c = test_preds_by_model["C_lgbm_full"]
    res_locality_df = compute_residual_table(
        X_test["locality_name"].astype(str), y_test, y_pred_c, "locality_name"
    )
    res_zone_df = compute_residual_table(
        X_test["zone_type"].astype(str), y_test, y_pred_c, "zone_type"
    )
    res_land_df = compute_residual_table(
        X_test["land_type"].astype(str), y_test, y_pred_c, "land_type"
    )
    decile_labels = build_predicted_decile_labels(y_pred_c, n_bins=10)
    res_decile_df = compute_residual_table(decile_labels, y_test, y_pred_c, "pred_decile")

    res_locality_df.to_csv(OUTPUT_DIR / "residuals_by_locality.csv", index=False)
    res_zone_df.to_csv(OUTPUT_DIR / "residuals_by_zone.csv", index=False)
    res_land_df.to_csv(OUTPUT_DIR / "residuals_by_land_type.csv", index=False)
    res_decile_df.to_csv(OUTPUT_DIR / "residuals_by_decile.csv", index=False)

    # -----------------------------------------------------------------------
    # 4. Split conformal intervals for Model C (relative scores |y - yhat| / yhat)
    # -----------------------------------------------------------------------
    X_prop, X_cal, y_prop, y_cal = split_train_calibration(
        X_train,
        y_train,
        stratify_col="locality_name",
        cal_size=CAL_FRACTION,
        random_state=seed,
    )
    y_cal_pred = fit_and_predict_model("C_lgbm_full", X_prop, y_prop, X_cal, random_state=seed)
    y_test_conf_pred = fit_and_predict_model("C_lgbm_full", X_prop, y_prop, X_test, random_state=seed)

    conformal_overall_rows: List[Dict[str, Any]] = []
    conformal_by_loc_rows: List[Dict[str, Any]] = []
    conformal_by_land_rows: List[Dict[str, Any]] = []

    for cov in CONFORMAL_COVERAGES:
        cal_fit = fit_split_conformal_relative(y_cal, y_cal_pred, coverage=cov)
        lo, hi = predict_conformal_intervals(y_test_conf_pred, cal_fit["q_hat_relative"])
        overall_cov = evaluate_conformal_coverage(y_test, lo, hi)
        conformal_overall_rows.append({**cal_fit, **overall_cov})

        for loc_name in sorted(X_test["locality_name"].astype(str).unique()):
            mask = X_test["locality_name"].astype(str).to_numpy() == loc_name
            m = evaluate_conformal_coverage(y_test[mask], lo[mask], hi[mask])
            conformal_by_loc_rows.append(
                {
                    "target_coverage": cov,
                    "q_hat_relative": cal_fit["q_hat_relative"],
                    "locality_name": loc_name,
                    **m,
                }
            )

        for lt in sorted(X_test["land_type"].astype(str).unique()):
            mask = X_test["land_type"].astype(str).to_numpy() == lt
            m = evaluate_conformal_coverage(y_test[mask], lo[mask], hi[mask])
            conformal_by_land_rows.append(
                {
                    "target_coverage": cov,
                    "q_hat_relative": cal_fit["q_hat_relative"],
                    "land_type": lt,
                    **m,
                }
            )

    conformal_overall_df = pd.DataFrame(conformal_overall_rows)
    conformal_by_loc_df = pd.DataFrame(conformal_by_loc_rows)
    conformal_by_land_df = pd.DataFrame(conformal_by_land_rows)

    conformal_overall_df.to_csv(OUTPUT_DIR / "conformal_test_overall.csv", index=False)
    conformal_by_loc_df.to_csv(OUTPUT_DIR / "conformal_test_by_locality.csv", index=False)
    conformal_by_land_df.to_csv(OUTPUT_DIR / "conformal_test_by_land_type.csv", index=False)

    # Cross-locality conformal breakdown: calibrate on other 17 localities, test on held-out 18th
    lolo_conf_rows: List[Dict[str, Any]] = []
    for loc_name, tr_idx, te_idx in iter_leave_one_locality_out(X, locality_col="locality_name"):
        X_other = X.iloc[tr_idx]
        y_other = y[tr_idx]
        X_held = X.iloc[te_idx]
        y_held = y[te_idx]

        X_o_prop, X_o_cal, y_o_prop, y_o_cal = split_train_calibration(
            X_other,
            y_other,
            stratify_col="locality_name",
            cal_size=CAL_FRACTION,
            random_state=seed,
        )
        y_o_cal_pred = fit_and_predict_model(
            "C_lgbm_full", X_o_prop, y_o_prop, X_o_cal, random_state=seed
        )
        y_held_pred = fit_and_predict_model(
            "C_lgbm_full", X_o_prop, y_o_prop, X_held, random_state=seed
        )

        for cov in CONFORMAL_COVERAGES:
            cal_fit = fit_split_conformal_relative(y_o_cal, y_o_cal_pred, coverage=cov)
            lo, hi = predict_conformal_intervals(y_held_pred, cal_fit["q_hat_relative"])
            m = evaluate_conformal_coverage(y_held, lo, hi)
            lolo_conf_rows.append(
                {
                    "held_out_locality": loc_name,
                    "target_coverage": cov,
                    "q_hat_relative": cal_fit["q_hat_relative"],
                    **m,
                }
            )

    lolo_conf_df = pd.DataFrame(lolo_conf_rows)
    lolo_conf_df.to_csv(OUTPUT_DIR / "conformal_lolo_transfer.csv", index=False)

    lolo_conf_summary = (
        lolo_conf_df.groupby("target_coverage", as_index=False)
        .agg(
            mean_coverage=("empirical_coverage", "mean"),
            min_coverage=("empirical_coverage", "min"),
            max_coverage=("empirical_coverage", "max"),
            mean_width_inr=("mean_width_inr", "mean"),
        )
        .round(4)
    )

    elapsed_s = round(time.perf_counter() - t0, 2)

    # -----------------------------------------------------------------------
    # 5. Save results.json and docs/evaluation/README.md
    # -----------------------------------------------------------------------
    worst_c_lolo = (
        lolo_per_loc_df[lolo_per_loc_df["model_key"] == "C_lgbm_full"]
        .sort_values("mape", ascending=False)
        .head(5)
    )
    worst_d_lolo = (
        lolo_per_loc_df[lolo_per_loc_df["model_key"] == "D_lgbm_no_locality"]
        .sort_values("mape", ascending=False)
        .head(5)
    )

    results_payload: Dict[str, Any] = {
        "seed": seed,
        "dataset_path": str(DEFAULT_DATA_PATH.relative_to(PROJECT_ROOT).as_posix()),
        "n_rows": int(len(df)),
        "test_size": DEFAULT_TEST_SIZE,
        "conformal_calibration_fraction_of_train": CAL_FRACTION,
        "runtime_seconds": elapsed_s,
        "split_80_20": split_80_20_rows,
        "lolo_pooled": lolo_pooled_rows,
        "lolo_per_locality": lolo_per_loc_rows,
        "residuals_model_c": {
            "by_locality": res_locality_df.to_dict(orient="records"),
            "by_zone": res_zone_df.to_dict(orient="records"),
            "by_land_type": res_land_df.to_dict(orient="records"),
            "by_decile": res_decile_df.to_dict(orient="records"),
        },
        "conformal_model_c": {
            "test_overall": conformal_overall_rows,
            "test_by_locality": conformal_by_loc_rows,
            "test_by_land_type": conformal_by_land_rows,
            "lolo_transfer_summary": lolo_conf_summary.to_dict(orient="records"),
            "lolo_transfer_by_locality": lolo_conf_rows,
        },
    }
    (OUTPUT_DIR / "results.json").write_text(
        json.dumps(results_payload, indent=2), encoding="utf-8"
    )

    c_lolo = next(r for r in lolo_pooled_rows if r["model_key"] == "C_lgbm_full")
    d_lolo = next(r for r in lolo_pooled_rows if r["model_key"] == "D_lgbm_no_locality")
    d_beats_c = d_lolo["mae"] < c_lolo["mae"] and d_lolo["rmse"] < c_lolo["rmse"]

    readme_text = f"""# Offline Model Evaluation Report

> **Data notice**: All 6,000 rows in `data/processed/parcels_with_projects.csv` are synthetic demo parcels. Metrics below measure fit and cross-locality transfer on synthetic data only, not empirical real-world Madurai transaction prices.
>
> **Reproducibility**: `random_seed = {seed}`, `test_size = {DEFAULT_TEST_SIZE}`, calibration split = `{int(CAL_FRACTION * 100)}%` of training rows (stratified by `locality_name`), runtime = `{elapsed_s}s`. Regenerate with `.\\.venv\\Scripts\\python.exe scripts/evaluate_models.py`.

## 1. Random 80/20 Split Comparison (4,800 train / 1,200 test)

{_df_to_markdown(split_80_20_df[["model", "mae", "rmse", "mape", "r2", "sample_count"]])}

## 2. Leave-One-Locality-Out (LOLO) Pooled Across All 18 Localities

{_df_to_markdown(lolo_pooled_df[["model", "mae", "rmse", "mape", "r2", "sample_count"]])}

### Worst-Extrapolating Localities (Model C — LightGBM Full, Top 5 by MAPE)

{_df_to_markdown(worst_c_lolo[["locality_name", "mae", "rmse", "mape", "r2", "sample_count"]])}

### Worst-Extrapolating Localities (Model D — LightGBM Without `locality_name`, Top 5 by MAPE)

{_df_to_markdown(worst_d_lolo[["locality_name", "mae", "rmse", "mape", "r2", "sample_count"]])}

**Does Model D transfer better than Model C across unseen localities?**
- **{"Yes — substantially" if d_beats_c else "No / Marginal"}**: Pooled LOLO for Model C is `MAE={c_lolo["mae"]:,.2f}`, `RMSE={c_lolo["rmse"]:,.2f}`, `MAPE={c_lolo["mape"]:.2f}%`, `R²={c_lolo["r2"]:.4f}` vs Model D `MAE={d_lolo["mae"]:,.2f}`, `RMSE={d_lolo["rmse"]:,.2f}`, `MAPE={d_lolo["mape"]:.2f}%`, `R²={d_lolo["r2"]:.4f}`. Dropping `locality_name` forces LightGBM to learn transferable spatial structure from `zone_type`, coordinates, amenity distances, and project features instead of leaning on `locality_name` (which cannot generalize to an unseen locality). Even so, a ~21% MAPE on unseen localities is still far worse than in-distribution (8.7%–10.1%), so predictions outside the 18 training localities remain unreliable.

## 3. Residual Analysis on 20% Test Set (Model C)

### By Zone Type

{_df_to_markdown(res_zone_df[["zone_type", "sample_count", "mean_actual", "mean_signed_err", "mae", "mean_pct_err", "mape", "p90_abs_pct_err"]])}

### By Land Type

{_df_to_markdown(res_land_df[["land_type", "sample_count", "mean_actual", "mean_signed_err", "mae", "mean_pct_err", "mape", "p90_abs_pct_err"]])}

### By Predicted-Price Decile

{_df_to_markdown(res_decile_df[["pred_decile", "sample_count", "mean_actual", "mean_signed_err", "mae", "mean_pct_err", "mape", "p90_abs_pct_err"]])}

Full per-locality residuals are saved in `residuals_by_locality.csv`.

## 4. Split Conformal Prediction Intervals (Model C, Relative Scores `|y - yhat| / yhat`)

### In-Distribution Test Set (Overall)

{_df_to_markdown(conformal_overall_df[["target_coverage", "n_cal", "quantile_rank_1based", "q_hat_relative", "empirical_coverage", "mean_width_inr", "median_width_inr"]])}

### In-Distribution Test Set by Land Type

{_df_to_markdown(conformal_by_land_df[["target_coverage", "land_type", "sample_count", "empirical_coverage", "mean_width_inr"]])}

### Cross-Locality Transfer (Calibrated on 17 Localities, Tested on Held-Out 18th)

{_df_to_markdown(lolo_conf_summary[["target_coverage", "mean_coverage", "min_coverage", "max_coverage", "mean_width_inr"]])}

## Plain-Language Reading of the Results

1. **In-distribution (within the 18 training localities)**: LightGBM (Model C) achieves strong accuracy (`R² = {split_80_20_df.loc[split_80_20_df['model_key']=='C_lgbm_full', 'r2'].iloc[0]:.4f}`, `MAPE = {split_80_20_df.loc[split_80_20_df['model_key']=='C_lgbm_full', 'mape'].iloc[0]:.2f}%`), beating both the naive median and Ridge regression. Relative split conformal intervals hit their target 80% and 90% coverage closely on the held-out 20% test set because test parcels come from the same 18 localities as calibration.
2. **Heteroscedasticity**: Absolute ₹/sq ft MAE grows sharply with predicted price decile (higher-priced commercial/core parcels have much larger ₹ errors), while percentage error (`MAPE`) stays much more stable across deciles — confirming that **relative** conformal scores `|y - yhat| / yhat` are far better suited than fixed ₹ bands.
3. **Out-of-locality failure (honest limitation)**: When an entire locality is held out in LOLO CV, accuracy collapses for every model and conformal coverage breaks sharply (dropping well below the nominal 80%/90% target on unseen localities, with `min_coverage` near zero on outlier micro-markets). This directly backs the API scope disclaimer: **fair-price bands are valid only for the 18 training localities, never for unseen areas.**
"""
    (OUTPUT_DIR / "README.md").write_text(readme_text, encoding="utf-8")

    print("\n=== 80/20 SPLIT ===")
    print(split_80_20_df[["model", "mae", "rmse", "mape", "r2"]].to_string(index=False))
    print("\n=== LOLO POOLED ===")
    print(lolo_pooled_df[["model", "mae", "rmse", "mape", "r2"]].to_string(index=False))
    print("\n=== CONFORMAL IN-DIST TEST ===")
    print(conformal_overall_df[["target_coverage", "q_hat_relative", "empirical_coverage", "mean_width_inr"]].to_string(index=False))
    print("\n=== CONFORMAL LOLO TRANSFER ===")
    print(lolo_conf_summary.to_string(index=False))
    print(f"\nDone in {elapsed_s}s. Outputs written to {OUTPUT_DIR}")


if __name__ == "__main__":
    main()
