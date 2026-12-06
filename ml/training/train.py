"""Training pipeline for Module 4 LightGBM baseline land price model.

Trains and evaluates:
1. Naive baseline: training target median.
2. LightGBM regressor: gradient boosted trees on approved non-leaking features.

Saves model artifacts, preprocessor, and comprehensive experiment metadata.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
from pathlib import Path
from typing import Any, Dict, Optional

import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.model_selection import GroupKFold, train_test_split

# Silence joblib/loky subprocess core-count warning on Windows
if "LOKY_MAX_CPU_COUNT" not in os.environ:
    os.environ["LOKY_MAX_CPU_COUNT"] = str(os.cpu_count() or 4)

from ml.preprocessing.pipeline import (
    ParcelPreprocessor,
    prepare_feature_matrix,
    validate_target,
)
from ml.training.config import (
    CATEGORICAL_FEATURES,
    CATEGORICAL_FEATURES_NO_LOCALITY,
    DEFAULT_DATA_PATH,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    EXCLUDED_COLUMNS_WITH_REASONS,
    LIGHTGBM_PARAMS,
    MODEL_VARIANT_DIRS,
    NUMERIC_FEATURES,
    TARGET_COLUMN,
    TARGET_UNIT,
    VALID_MODEL_VARIANTS,
)
from ml.training.metrics import compute_regression_metrics, compare_models

logger = logging.getLogger("madurai_land_intelligence.training")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
)


class NaiveMedianBaseline:
    """Naive baseline predicting the training target median for all observations."""

    def __init__(self, train_median: float) -> None:
        self.train_median = float(train_median)

    def predict(self, X: Any) -> np.ndarray:
        """Predict constant training median for all input samples."""
        n_samples = len(X)
        return np.full(n_samples, self.train_median, dtype=np.float64)

    def evaluate(self, y_true: np.ndarray | pd.Series) -> Dict[str, float]:
        """Compute evaluation metrics on given ground truth target."""
        preds = self.predict(y_true)
        return compute_regression_metrics(y_true, preds)


def train_naive_baseline(y_train: np.ndarray | pd.Series) -> NaiveMedianBaseline:
    """Train naive baseline by computing the median of training target values."""
    median_val = float(np.median(y_train))
    return NaiveMedianBaseline(train_median=median_val)


def train_lightgbm_regressor(
    X_train: pd.DataFrame,
    y_train: np.ndarray | pd.Series,
    lgb_params: Optional[Dict[str, Any]] = None,
    random_state: int = DEFAULT_RANDOM_SEED,
    categorical_features: Optional[list[str]] = None,
) -> lgb.LGBMRegressor:
    """Fit LightGBM regressor on preprocessed training data with approved categorical handling."""
    params = dict(lgb_params or LIGHTGBM_PARAMS)
    params["random_state"] = random_state
    cat_cols = list(categorical_features) if categorical_features is not None else list(CATEGORICAL_FEATURES)
    model = lgb.LGBMRegressor(**params)
    model.fit(
        X_train,
        y_train,
        categorical_feature=cat_cols,
    )
    return model


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def run_training_pipeline(
    data_path: Path | str = DEFAULT_DATA_PATH,
    output_dir: Optional[Path | str] = None,
    test_size: float = DEFAULT_TEST_SIZE,
    random_seed: int = DEFAULT_RANDOM_SEED,
    lgb_params: Optional[Dict[str, Any]] = None,
    run_locality_cv: bool = True,
    infra_session: Optional[Any] = None,
    variant: str = "full",
) -> Dict[str, Any]:
    """Execute end-to-end training and evaluation pipeline for Module 4.

    Parameters
    ----------
    data_path : Path | str
        Path to processed CSV parcel dataset.
    output_dir : Path | str
        Directory where model artifacts and experiment metadata will be saved.
    test_size : float
        Proportion of dataset reserved for held-out evaluation (default 0.20).
    random_seed : int
        Deterministic random seed for splitting and model fitting.
    lgb_params : Optional[Dict[str, Any]]
        Custom LightGBM parameters (defaults to LIGHTGBM_PARAMS).
    run_locality_cv : bool
        Whether to run diagnostic 5-fold locality-grouped CV on training data.
    infra_session : Optional[sqlalchemy.orm.Session]
        If given, locality-level infra_ features are built from this database session,
        merged onto the parcels via locality_id, and added as numeric predictors.
        Default None keeps the original feature set.

    Returns
    -------
    Dict[str, Any]
        Dictionary containing metrics, comparisons, and paths to saved artifacts.
    """
    if variant not in VALID_MODEL_VARIANTS:
        raise ValueError(f"Invalid variant={variant!r}. Must be one of {VALID_MODEL_VARIANTS}.")

    data_file = Path(data_path)
    if not data_file.is_file():
        raise FileNotFoundError(f"Dataset not found at {data_file}")

    resolved_out = Path(output_dir) if output_dir is not None else MODEL_VARIANT_DIRS[variant]
    out_dir = resolved_out
    out_dir.mkdir(parents=True, exist_ok=True)
    data_sha256 = _sha256_file(data_file)
    cat_features = (
        list(CATEGORICAL_FEATURES_NO_LOCALITY)
        if variant == "no_locality"
        else list(CATEGORICAL_FEATURES)
    )

    logger.info("Loading dataset from %s", data_file)
    df = pd.read_csv(data_file)
    n_rows_total = len(df)
    logger.info("Loaded %d parcel records with %d columns", n_rows_total, len(df.columns))

    # Optional: merge locality-level infrastructure features (opt-in, DB-derived only)
    infra_cols: list[str] = []
    if infra_session is not None:
        from src.infrastructure.features import (  # lazy: keeps ORM models out of default runs
            INFRA_FEATURE_COLUMNS,
            build_infrastructure_features,
            merge_infrastructure_features,
        )

        df = merge_infrastructure_features(df, build_infrastructure_features(infra_session))
        assert len(df) == n_rows_total, "Infra merge changed the parcel row count"
        infra_cols = list(INFRA_FEATURE_COLUMNS)
        logger.info("Merged %d infra_ features onto parcels", len(infra_cols))
    numeric_features = NUMERIC_FEATURES + infra_cols
    params = {**(lgb_params or LIGHTGBM_PARAMS), "random_state": random_seed}

    # 1. Validate Target Column (price_per_sqft)
    logger.info("Validating target column '%s'", TARGET_COLUMN)
    y = validate_target(df, target_col=TARGET_COLUMN)
    target_stats = {
        "count": int(len(y)),
        "mean": float(np.mean(y)),
        "std": float(np.std(y)),
        "median": float(np.median(y)),
        "min": float(np.min(y)),
        "max": float(np.max(y)),
    }
    logger.info(
        "Target stats: Mean=%.2f, Median=%.2f, Min=%.2f, Max=%.2f %s",
        target_stats["mean"],
        target_stats["median"],
        target_stats["min"],
        target_stats["max"],
        TARGET_UNIT,
    )

    # 2. Extract and Validate Predictors (strict leak exclusion)
    logger.info("Extracting approved predictors and enforcing leak-prevention exclusions")
    X = prepare_feature_matrix(df, approved_features=cat_features + numeric_features)
    approved_cols = list(X.columns)
    logger.info("Approved %d feature columns (%d categorical, %d numeric) for variant=%s",
                len(approved_cols), len(cat_features), len(numeric_features), variant)

    # 3. Deterministic Train / Test Split
    logger.info("Splitting dataset into train (%.0f%%) and held-out test (%.0f%%) with seed=%d",
                (1 - test_size) * 100, test_size * 100, random_seed)
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=test_size, random_state=random_seed
    )
    train_localities = df.loc[X_train.index, "locality_name"] if "locality_name" in df.columns else None
    n_train = len(y_train)
    n_test = len(y_test)
    logger.info("Train set: %d parcels | Test set: %d parcels", n_train, n_test)

    # 4. Preprocessing: Fit strictly on X_train only
    logger.info("Fitting ParcelPreprocessor strictly on training features")
    preprocessor = ParcelPreprocessor(
        categorical_features=cat_features,
        numeric_features=numeric_features,
    )
    X_train_proc = preprocessor.fit_transform(X_train)
    X_test_proc = preprocessor.transform(X_test)

    # 5. Model A: Naive Training-Target Median Baseline
    baseline = train_naive_baseline(y_train)
    baseline_metrics = baseline.evaluate(y_test)
    train_median = baseline.train_median
    logger.info(
        "Naive Baseline (Train Median=%.2f): MAE=%.2f, RMSE=%.2f, R2=%.4f",
        train_median,
        baseline_metrics["mae"],
        baseline_metrics["rmse"],
        baseline_metrics["r2"],
    )

    # 6. Model B: LightGBM Regressor
    logger.info("Fitting LightGBM regressor with seed: %d", random_seed)
    model = train_lightgbm_regressor(
        X_train_proc,
        y_train,
        lgb_params=lgb_params,
        random_state=random_seed,
        categorical_features=cat_features,
    )

    y_pred_lgb = model.predict(X_test_proc)
    lgb_metrics = compute_regression_metrics(y_test, y_pred_lgb)
    logger.info(
        "LightGBM Test Evaluation: MAE=%.2f %s, RMSE=%.2f %s, R2=%.4f",
        lgb_metrics["mae"],
        TARGET_UNIT,
        lgb_metrics["rmse"],
        TARGET_UNIT,
        lgb_metrics["r2"],
    )

    # 7. Model Comparison
    comparison = compare_models(baseline_metrics, lgb_metrics)
    logger.info(
        "Comparison vs Baseline: MAE reduction=%.2f (%.1f%%), RMSE reduction=%.2f (%.1f%%), R2 gain=+%.4f",
        comparison["delta_mae"],
        comparison["pct_mae_improvement"],
        comparison["delta_rmse"],
        comparison["pct_rmse_improvement"],
        comparison["delta_r2"],
    )

    # 8. Feature Importance
    feature_names = list(X_train_proc.columns)
    importance_split = model.feature_importances_
    importance_df = pd.DataFrame({
        "feature": feature_names,
        "importance_split": importance_split,
    }).sort_values("importance_split", ascending=False).reset_index(drop=True)

    # 9. Optional Secondary Locality-Grouped Cross-Validation (on training data only)
    locality_cv_results: Optional[Dict[str, Any]] = None
    if run_locality_cv and train_localities is not None:
        logger.info("Running secondary 5-fold locality-grouped CV on training data (diagnostic)")
        gkf = GroupKFold(n_splits=5)
        cv_scores = []
        for fold, (tr_idx, val_idx) in enumerate(gkf.split(X_train, y_train, groups=train_localities)):
            fold_X_tr, fold_X_val = X_train.iloc[tr_idx], X_train.iloc[val_idx]
            fold_y_tr, fold_y_val = y_train[tr_idx], y_train[val_idx]

            fold_prep = ParcelPreprocessor(
                categorical_features=cat_features,
                numeric_features=numeric_features,
            )
            f_X_tr = fold_prep.fit_transform(fold_X_tr)
            f_X_val = fold_prep.transform(fold_X_val)

            fold_model = lgb.LGBMRegressor(**params)
            fold_model.fit(f_X_tr, fold_y_tr, categorical_feature=cat_features)
            f_preds = fold_model.predict(f_X_val)
            f_metrics = compute_regression_metrics(fold_y_val, f_preds)
            cv_scores.append(f_metrics)

        cv_mae = float(np.mean([s["mae"] for s in cv_scores]))
        cv_rmse = float(np.mean([s["rmse"] for s in cv_scores]))
        cv_r2 = float(np.mean([s["r2"] for s in cv_scores]))
        locality_cv_results = {
            "n_folds": 5,
            "mean_mae": round(cv_mae, 2),
            "mean_rmse": round(cv_rmse, 2),
            "mean_r2": round(cv_r2, 4),
            "fold_details": cv_scores,
            "note": (
                "Locality-grouped CV evaluates out-of-locality extrapolation. When an entire micro-market "
                "is held out, locality-specific baseline price levels cannot be inferred from coordinates alone."
            ),
        }
        logger.info("Locality-Grouped CV: Mean MAE=%.2f, Mean RMSE=%.2f, Mean R2=%.4f", cv_mae, cv_rmse, cv_r2)

    # 10. Save Artifacts and Metadata
    model_path = out_dir / "model.joblib"
    preprocessor_path = out_dir / "preprocessor.joblib"
    metrics_path = out_dir / "metrics.json"
    metadata_path = out_dir / "metadata.json"
    importance_path = out_dir / "feature_importance.csv"

    logger.info("Saving model artifact to %s", model_path)
    joblib.dump(model, model_path)

    logger.info("Saving preprocessor to %s", preprocessor_path)
    preprocessor.save(preprocessor_path)

    importance_df.to_csv(importance_path, index=False)

    metrics_payload = {
        "naive_baseline": {
            "prediction_strategy": "training_target_median",
            "train_median_value": train_median,
            **baseline_metrics,
        },
        "lightgbm_baseline": {
            "model_type": "LGBMRegressor",
            **lgb_metrics,
        },
        "comparison": comparison,
        "locality_cv_diagnostic": locality_cv_results,
    }
    with open(metrics_path, "w", encoding="utf-8") as f:
        json.dump(metrics_payload, f, indent=2)

    metadata_payload = {
        "module": "Module 4: LightGBM Baseline Modeling",
        "variant": variant,
        "notice": (
            "All experiments performed on 100% synthetic parcels. Results do NOT represent "
            "empirically validated real-world land prices in Madurai."
        ),
        "target": {
            "name": TARGET_COLUMN,
            "unit": TARGET_UNIT,
            "statistics": target_stats,
        },
        "dataset": {
            "source_path": str(data_file.as_posix()),
            "sha256": data_sha256,
            "total_parcels": n_rows_total,
            "train_count": n_train,
            "test_count": n_test,
            "split_ratio": f"{int((1 - test_size) * 100)}:{int(test_size * 100)}",
            "random_seed": random_seed,
        },
        "features": {
            "total_approved_features": len(approved_cols),
            "categorical_features": cat_features,
            "numeric_features": numeric_features,
            "excluded_columns": EXCLUDED_COLUMNS_WITH_REASONS,
        },
        "model_spec": {
            "framework": "LightGBM",
            "version": lgb.__version__,
            "hyperparameters": params,
            "training_samples": n_train,
            "evaluation_samples": n_test,
        },
        "infrastructure_provenance_warning": (
            "Infrastructure project proximity features are computed from candidate projects "
            "marked 'assumed' / synthetic. Proximity weights do not prove causal capitalization."
        ),
    }
    with open(metadata_path, "w", encoding="utf-8") as f:
        json.dump(metadata_payload, f, indent=2)

    logger.info("Module 4 training successfully completed. Artifacts stored in %s", out_dir)

    return {
        "metrics": metrics_payload,
        "metadata": metadata_payload,
        "model_path": str(model_path),
        "preprocessor_path": str(preprocessor_path),
        "metrics_path": str(metrics_path),
        "metadata_path": str(metadata_path),
    }


def main() -> None:
    """CLI entrypoint for training the baseline model."""
    parser = argparse.ArgumentParser(
        description="Train LightGBM baseline land valuation model on Madurai synthetic parcel dataset."
    )
    parser.add_argument(
        "--data",
        type=str,
        default=str(DEFAULT_DATA_PATH),
        help=f"Path to processed parcel CSV dataset (default: {DEFAULT_DATA_PATH})",
    )
    parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="Directory to save model artifacts and metadata (defaults to variant directory).",
    )
    parser.add_argument(
        "--variant",
        type=str,
        choices=list(VALID_MODEL_VARIANTS),
        default="full",
        help="Model feature variant: 'full' (29 features) or 'no_locality' (28 features, drops locality_name).",
    )
    parser.add_argument(
        "--test-size",
        type=float,
        default=DEFAULT_TEST_SIZE,
        help="Proportion of dataset reserved for held-out evaluation (default: 0.20)",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=DEFAULT_RANDOM_SEED,
        help="Random seed for reproducible train/test split and modeling (default: 42)",
    )
    parser.add_argument(
        "--no-cv",
        action="store_true",
        help="Disable secondary locality-grouped cross-validation diagnostic.",
    )

    args = parser.parse_args()
    run_training_pipeline(
        data_path=args.data,
        output_dir=args.output,
        test_size=args.test_size,
        random_seed=args.seed,
        run_locality_cv=not args.no_cv,
        variant=args.variant,
    )


if __name__ == "__main__":
    main()
