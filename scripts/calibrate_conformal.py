"""Split conformal calibration for the production no_locality LightGBM model.

1. Backs up existing models_store/lightgbm_no_locality/ to
   models_store/lightgbm_no_locality_fulltrain/ (first run only).
2. Splits the 4,800 training rows (same 80/20 split, seed=42) into
   train_proper (3,840) and calibration (960), stratified by locality_name.
3. Refits variant D (no_locality) on train_proper and saves model/preprocessor
   into models_store/lightgbm_no_locality/.
4. Compares global vs land-type-conditional relative conformal quantiles
   (|y - yhat| / yhat) at 80% and 90% on the untouched 1,200 test rows.
5. Selects conditional if it brings the worst land-type group's coverage closer
   to target AND mean width grows by <= 15%; otherwise selects global.
6. Writes models_store/lightgbm_no_locality/calibration.json.
"""

from __future__ import annotations

import datetime
import hashlib
import json
import os
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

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
from ml.evaluation.metrics import compute_eval_metrics  # noqa: E402
from ml.evaluation.splits import split_train_calibration  # noqa: E402
from ml.preprocessing.pipeline import (  # noqa: E402
    ParcelPreprocessor,
    prepare_feature_matrix,
    validate_target,
)
from ml.training.config import (  # noqa: E402
    ALL_FEATURE_COLUMNS,
    CATEGORICAL_FEATURES_NO_LOCALITY,
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    LIGHTGBM_PARAMS,
    NO_LOCALITY_OUTPUT_DIR,
    NUMERIC_FEATURES,
    TARGET_COLUMN,
)

BACKUP_DIR = PROJECT_ROOT / "models_store" / "lightgbm_no_locality_fulltrain"
CAL_FRACTION = 0.20
COVERAGES = (0.80, 0.90)
MAX_WIDTH_GROWTH_PCT = 15.0


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def _evaluate_method_on_test(
    y_test: np.ndarray,
    y_pred: np.ndarray,
    land_types: np.ndarray,
    localities: np.ndarray,
    q_by_land_type: Dict[str, float],
    target_cov: float,
) -> Dict[str, Any]:
    q_vec = np.array([q_by_land_type[str(lt)] for lt in land_types], dtype=np.float64)
    lo = y_pred * np.maximum(0.0, 1.0 - q_vec)
    hi = y_pred * (1.0 + q_vec)

    overall = evaluate_conformal_coverage(y_test, lo, hi)
    by_lt: Dict[str, Dict[str, Any]] = {}
    for lt in sorted(set(str(x) for x in land_types)):
        mask = land_types == lt
        by_lt[lt] = evaluate_conformal_coverage(y_test[mask], lo[mask], hi[mask])

    loc_covs: Dict[str, float] = {}
    for loc in sorted(set(str(x) for x in localities)):
        mask = localities == loc
        loc_covs[loc] = evaluate_conformal_coverage(y_test[mask], lo[mask], hi[mask])[
            "empirical_coverage"
        ]

    worst_lt_gap = max(abs(m["empirical_coverage"] - target_cov) for m in by_lt.values())
    worst_lt_cov = min(m["empirical_coverage"] for m in by_lt.values())
    return {
        "overall": overall,
        "by_land_type": by_lt,
        "per_locality_min_coverage": round(min(loc_covs.values()), 4),
        "per_locality_max_coverage": round(max(loc_covs.values()), 4),
        "worst_land_type_coverage": round(worst_lt_cov, 4),
        "worst_land_type_gap": round(worst_lt_gap, 4),
    }


def main() -> None:
    seed = DEFAULT_RANDOM_SEED
    data_path = DEFAULT_DATA_PATH
    data_sha256 = _sha256_file(data_path)

    # 1. Back up full-train variant D artifacts before refitting on train_proper
    if NO_LOCALITY_OUTPUT_DIR.is_dir() and not BACKUP_DIR.exists():
        shutil.copytree(NO_LOCALITY_OUTPUT_DIR, BACKUP_DIR)
        print(f"Backed up full-train variant D artifacts to {BACKUP_DIR}")
    elif BACKUP_DIR.exists():
        print(f"Backup already exists at {BACKUP_DIR} (preserved)")

    df = pd.read_csv(data_path)
    y = validate_target(df, target_col=TARGET_COLUMN)
    X_full = prepare_feature_matrix(df, approved_features=list(ALL_FEATURE_COLUMNS))

    X_train, X_test, y_train, y_test = train_test_split(
        X_full, y, test_size=DEFAULT_TEST_SIZE, random_state=seed
    )

    # Evaluate full-train (4,800 rows) reference from backup if available
    fulltrain_test_metrics: Dict[str, Any] = {}
    if (BACKUP_DIR / "model.joblib").is_file() and (BACKUP_DIR / "preprocessor.joblib").is_file():
        m_full = joblib.load(BACKUP_DIR / "model.joblib")
        p_full = ParcelPreprocessor.load(BACKUP_DIR / "preprocessor.joblib")
        fulltrain_test_metrics = compute_eval_metrics(y_test, m_full.predict(p_full.transform(X_test)))

    # 2. Stratified split of 4,800 training rows -> 3,840 train_proper + 960 calibration
    X_prop, X_cal, y_prop, y_cal = split_train_calibration(
        X_train,
        y_train,
        stratify_col="locality_name",
        cal_size=CAL_FRACTION,
        random_state=seed,
    )
    print(
        f"Split sizes | seed={seed} | train_proper={len(y_prop)} | "
        f"calibration={len(y_cal)} | test={len(y_test)}"
    )

    # 3. Refit variant D (no_locality) strictly on train_proper
    cat_cols = list(CATEGORICAL_FEATURES_NO_LOCALITY)
    num_cols = list(NUMERIC_FEATURES)
    prep = ParcelPreprocessor(categorical_features=cat_cols, numeric_features=num_cols)
    X_prop_enc = prep.fit_transform(X_prop)
    X_cal_enc = prep.transform(X_cal)
    X_test_enc = prep.transform(X_test)

    params = {**LIGHTGBM_PARAMS, "random_state": seed}
    model = lgb.LGBMRegressor(**params)
    model.fit(X_prop_enc, y_prop, categorical_feature=cat_cols)

    y_cal_pred = np.asarray(model.predict(X_cal_enc), dtype=np.float64)
    y_test_pred = np.asarray(model.predict(X_test_enc), dtype=np.float64)
    proper_test_metrics = compute_eval_metrics(y_test, y_test_pred)

    # 4. Fit global & land-type-conditional relative conformal quantiles on calibration set
    cal_land_types = X_cal["land_type"].astype(str).to_numpy()
    test_land_types = X_test["land_type"].astype(str).to_numpy()
    test_localities = X_test["locality_name"].astype(str).to_numpy()
    land_type_groups = sorted(set(cal_land_types.tolist()))

    global_fits: Dict[str, Dict[str, Any]] = {}
    cond_fits: Dict[str, Dict[str, Dict[str, Any]]] = {}
    comparison: Dict[str, Dict[str, Any]] = {}

    for cov in COVERAGES:
        key = str(int(round(cov * 100)))
        g_fit = fit_split_conformal_relative(y_cal, y_cal_pred, coverage=cov)
        global_fits[key] = g_fit

        lt_fits: Dict[str, Dict[str, Any]] = {}
        for lt in land_type_groups:
            mask = cal_land_types == lt
            lt_fits[lt] = fit_split_conformal_relative(
                y_cal[mask], y_cal_pred[mask], coverage=cov
            )
        cond_fits[key] = lt_fits

        g_eval = _evaluate_method_on_test(
            y_test,
            y_test_pred,
            test_land_types,
            test_localities,
            {lt: g_fit["q_hat_relative"] for lt in land_type_groups},
            cov,
        )
        c_eval = _evaluate_method_on_test(
            y_test,
            y_test_pred,
            test_land_types,
            test_localities,
            {lt: lt_fits[lt]["q_hat_relative"] for lt in land_type_groups},
            cov,
        )
        width_growth_pct = (
            (c_eval["overall"]["mean_width_inr"] - g_eval["overall"]["mean_width_inr"])
            / g_eval["overall"]["mean_width_inr"]
            * 100.0
        )
        comparison[key] = {
            "global": g_eval,
            "conditional": c_eval,
            "mean_width_growth_pct": round(width_growth_pct, 2),
        }

    # 5. Apply stated selection rule:
    #    Use conditional if it brings worst group's coverage closer to target
    #    AND mean width grows by <= 15% (evaluated across both 80% and 90%).
    improves_worst_80 = (
        comparison["80"]["conditional"]["worst_land_type_gap"]
        < comparison["80"]["global"]["worst_land_type_gap"]
    )
    improves_worst_90 = (
        comparison["90"]["conditional"]["worst_land_type_gap"]
        < comparison["90"]["global"]["worst_land_type_gap"]
    )
    width_ok_80 = comparison["80"]["mean_width_growth_pct"] <= MAX_WIDTH_GROWTH_PCT
    width_ok_90 = comparison["90"]["mean_width_growth_pct"] <= MAX_WIDTH_GROWTH_PCT

    use_conditional = improves_worst_80 and improves_worst_90 and width_ok_80 and width_ok_90
    chosen_method = (
        "land_type_conditional_relative" if use_conditional else "global_relative"
    )
    selection_reason = (
        f"Selected '{chosen_method}': worst land-type gap vs target "
        f"(80%: global={comparison['80']['global']['worst_land_type_gap']:.4f} -> "
        f"cond={comparison['80']['conditional']['worst_land_type_gap']:.4f}; "
        f"90%: global={comparison['90']['global']['worst_land_type_gap']:.4f} -> "
        f"cond={comparison['90']['conditional']['worst_land_type_gap']:.4f}); "
        f"mean width growth (80%: {comparison['80']['mean_width_growth_pct']:+.2f}%, "
        f"90%: {comparison['90']['mean_width_growth_pct']:+.2f}%, cap +{MAX_WIDTH_GROWTH_PCT:.0f}%)."
    )

    # 6. Save refitted model, preprocessor, updated metrics/metadata, and calibration.json
    NO_LOCALITY_OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, NO_LOCALITY_OUTPUT_DIR / "model.joblib")
    prep.save(NO_LOCALITY_OUTPUT_DIR / "preprocessor.joblib")

    group_quantiles: Dict[str, Dict[str, Any]] = {}
    for lt in land_type_groups:
        group_quantiles[lt] = {
            "n_calibration": int(cond_fits["80"][lt]["n_cal"]),
            "q_80": float(cond_fits["80"][lt]["q_hat_relative"]),
            "q_90": float(cond_fits["90"][lt]["q_hat_relative"]),
        }

    calibration_payload: Dict[str, Any] = {
        "method": chosen_method,
        "score_type": "relative_abs_error",
        "score_formula": "|y - yhat| / yhat",
        "group_column": "land_type" if use_conditional else None,
        "groups": land_type_groups if use_conditional else ["global"],
        "n_calibration": int(len(y_cal)),
        "n_train_proper": int(len(y_prop)),
        "n_test": int(len(y_test)),
        "seed": int(seed),
        "data_path": str(data_path.relative_to(PROJECT_ROOT).as_posix()),
        "data_sha256": data_sha256,
        "calibrated_at": datetime.date.today().isoformat(),
        "quantiles": {
            "global": {
                "n_calibration": int(len(y_cal)),
                "q_80": float(global_fits["80"]["q_hat_relative"]),
                "q_90": float(global_fits["90"]["q_hat_relative"]),
            },
            "by_land_type": group_quantiles,
        },
        "selection_reason": selection_reason,
        "test_metrics_comparison": {
            "full_train_4800": fulltrain_test_metrics,
            "train_proper_3840": proper_test_metrics,
        },
        "evaluation_comparison": comparison,
    }
    (NO_LOCALITY_OUTPUT_DIR / "calibration.json").write_text(
        json.dumps(calibration_payload, indent=2), encoding="utf-8"
    )

    # Print clear summary tables
    print("\n=== TEST METRICS: FULL TRAIN (4,800) vs TRAIN_PROPER (3,840) ===")
    if fulltrain_test_metrics:
        print(
            f"  Full train (4,800):  MAE={fulltrain_test_metrics['mae']:.2f}  "
            f"RMSE={fulltrain_test_metrics['rmse']:.2f}  "
            f"MAPE={fulltrain_test_metrics['mape']:.2f}%  R2={fulltrain_test_metrics['r2']:.4f}"
        )
    print(
        f"  Train proper (3,840): MAE={proper_test_metrics['mae']:.2f}  "
        f"RMSE={proper_test_metrics['rmse']:.2f}  "
        f"MAPE={proper_test_metrics['mape']:.2f}%  R2={proper_test_metrics['r2']:.4f}"
    )

    print("\n=== CONFORMAL COMPARISON ON 1,200 TEST ROWS ===")
    for key in ("80", "90"):
        for mode in ("global", "conditional"):
            ev = comparison[key][mode]
            ov = ev["overall"]
            lt_str = " | ".join(
                f"{lt}={m['empirical_coverage']*100:.1f}%"
                for lt, m in ev["by_land_type"].items()
            )
            print(
                f"  {key}% {mode:<11} | overall={ov['empirical_coverage']*100:5.2f}% | "
                f"width=Rs.{ov['mean_width_inr']:7.2f} | "
                f"loc=[{ev['per_locality_min_coverage']*100:5.1f}%, {ev['per_locality_max_coverage']*100:5.1f}%] | "
                f"{lt_str}"
            )
        print(f"  -> {key}% mean width growth (cond vs global): {comparison[key]['mean_width_growth_pct']:+.2f}%")

    print(f"\nDECISION: {selection_reason}")
    print(f"Saved calibration.json to {NO_LOCALITY_OUTPUT_DIR / 'calibration.json'}")


if __name__ == "__main__":
    main()
