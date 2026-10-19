"""Unit and integration tests for Module 4: LightGBM Baseline Modeling.

Covers:
1. Target validation (missing, null, non-finite, negative, below minimum threshold).
2. Feature preparation and leakage prevention (exclusion of target, guideline value, IDs, duplicates).
3. Preprocessor leak-free behavior (fitted strictly on train split, unseen test categories mapped to -1).
4. Train/test split determinism and disjointness.
5. Naive median baseline behavior (strictly uses train median, never test median).
6. Metric calculations (MAE, RMSE, R2, zero-variance target handling, non-finite validation).
7. Model comparison calculations.
8. LightGBM training reproducibility with fixed random seed.
9. Saved artifact integrity (loading model, preprocessor, metadata, and predicting on sample).
"""

from pathlib import Path
import json
import joblib
import numpy as np
import pandas as pd
import pytest

from ml.training.config import (
    CATEGORICAL_FEATURES,
    EXCLUDED_COLUMNS_WITH_REASONS,
    MIN_PRICE_PER_SQFT,
    NUMERIC_FEATURES,
    TARGET_COLUMN,
    TRAINING_PROCESSED_DATA_PATH,
    MODEL_DIR,
)
from ml.preprocessing.pipeline import (
    ParcelPreprocessor,
    prepare_feature_matrix,
    split_dataset,
    validate_target,
)
from ml.training.metrics import (
    compare_models,
    compute_regression_metrics,
)
from ml.training.train import (
    train_lightgbm_regressor,
    train_naive_baseline,
)


# -------------------------------------------------------------------------
# Fixtures
# -------------------------------------------------------------------------

@pytest.fixture
def sample_parcels_df() -> pd.DataFrame:
    """Load a minimal slice of the actual processed dataset for schema-accurate tests."""
    df = pd.read_csv(TRAINING_PROCESSED_DATA_PATH, nrows=200)
    return df


# -------------------------------------------------------------------------
# 1. Target Validation Tests
# -------------------------------------------------------------------------

def test_target_validation_valid() -> None:
    """Verify validate_target accepts valid positive prices above minimum threshold."""
    s = pd.Series([500.0, 1200.50, 4500.0, 18000.0], name="price_per_sqft")
    validated = validate_target(s)
    assert len(validated) == 4
    assert validated.dtype == float


def test_target_validation_null_or_empty() -> None:
    """Verify validate_target rejects series containing nulls or empty series."""
    with pytest.raises(ValueError, match="cannot be empty"):
        validate_target(pd.Series([], dtype=float))

    with pytest.raises(ValueError, match="missing \\(NaN\\) values"):
        validate_target(pd.Series([1000.0, np.nan, 3000.0]))


def test_target_validation_non_finite() -> None:
    """Verify validate_target rejects infinity values."""
    with pytest.raises(ValueError, match="non-finite"):
        validate_target(pd.Series([1000.0, np.inf, 3000.0]))


def test_target_validation_non_positive_or_below_min() -> None:
    """Verify validate_target rejects zero, negative, or prices below MIN_PRICE_PER_SQFT."""
    with pytest.raises(ValueError, match="must be strictly positive"):
        validate_target(pd.Series([1000.0, 0.0, 3000.0]))

    with pytest.raises(ValueError, match="must be strictly positive"):
        validate_target(pd.Series([1000.0, -500.0, 3000.0]))

    with pytest.raises(ValueError, match=f"below the minimum realistic bound of {MIN_PRICE_PER_SQFT}"):
        validate_target(pd.Series([1000.0, MIN_PRICE_PER_SQFT - 10.0, 3000.0]))


# -------------------------------------------------------------------------
# 2. Feature Preparation & Leakage Prevention Tests
# -------------------------------------------------------------------------

def test_feature_matrix_preparation_and_leak_exclusion(sample_parcels_df: pd.DataFrame) -> None:
    """Verify prepare_feature_matrix excludes target and leaking columns."""
    X, y = prepare_feature_matrix(sample_parcels_df, require_target=True)

    # Must extract y
    assert y is not None
    assert len(y) == len(sample_parcels_df)

    # Strictly excluded from X
    assert TARGET_COLUMN not in X.columns
    assert "guideline_value_per_sqft" not in X.columns
    assert "locality_id" not in X.columns
    assert "is_synthetic" not in X.columns
    assert "nearest_project_id" not in X.columns
    assert "nearest_project_distance_m" not in X.columns

    # Verify all documented excluded columns are not in X
    for col in EXCLUDED_COLUMNS_WITH_REASONS:
        assert col not in X.columns, f"Leaking/excluded column '{col}' found in feature matrix!"

    # Approved feature counts
    expected_features = set(CATEGORICAL_FEATURES) | set(NUMERIC_FEATURES)
    assert set(X.columns) == expected_features
    assert len(X.columns) == 29


def test_feature_matrix_missing_required_column_raises(sample_parcels_df: pd.DataFrame) -> None:
    """Verify prepare_feature_matrix raises ValueError when an approved feature is missing."""
    corrupted_df = sample_parcels_df.drop(columns=["road_width_ft"])
    with pytest.raises(ValueError, match="Missing required numeric feature columns.*road_width_ft"):
        prepare_feature_matrix(corrupted_df, require_target=False)


def test_feature_matrix_require_target_flag(sample_parcels_df: pd.DataFrame) -> None:
    """Verify require_target controls whether absence of TARGET_COLUMN raises an error."""
    inference_df = sample_parcels_df.drop(columns=[TARGET_COLUMN])

    # Inference mode: should succeed with y is None
    X_inf, y_inf = prepare_feature_matrix(inference_df, require_target=False)
    assert y_inf is None
    assert len(X_inf) == len(sample_parcels_df)

    # Training mode: must raise ValueError
    with pytest.raises(ValueError, match="Target column 'price_per_sqft' is required"):
        prepare_feature_matrix(inference_df, require_target=True)


# -------------------------------------------------------------------------
# 3. Preprocessor Leak-Free Behavior Tests
# -------------------------------------------------------------------------

def test_preprocessor_training_only_fit_and_unseen_categories() -> None:
    """Verify preprocessor handles unseen categorical levels at test time by encoding as -1."""
    cat_cols = [
        "locality_name",
        "zone_type",
        "land_type",
        "nearest_project_name",
        "nearest_project_category",
        "nearest_project_stage_as_of_date",
        "nearest_project_location_precision",
    ]
    num_cols = ["road_width_ft", "dist_city_centre_km"]
    preprocessor = ParcelPreprocessor(categorical_features=cat_cols, numeric_features=num_cols)

    train_data = pd.DataFrame({
        "locality_name": ["Anna Nagar", "K.K. Nagar", "Anna Nagar"],
        "zone_type": ["developed", "developed", "developed"],
        "land_type": ["residential", "commercial", "residential"],
        "nearest_project_name": ["Project A", "Project B", "Project A"],
        "nearest_project_category": ["metro", "highway", "metro"],
        "nearest_project_stage_as_of_date": ["under_construction", "approved", "under_construction"],
        "nearest_project_location_precision": ["exact", "approximate", "exact"],
        "road_width_ft": [40.0, 60.0, 30.0],
        "dist_city_centre_km": [3.5, 4.2, 3.1],
    })

    # Fit strictly on train data
    preprocessor.fit(train_data)
    train_transformed = preprocessor.transform(train_data)

    assert train_transformed.shape == train_data.shape
    assert (train_transformed["locality_name"] >= 0).all()

    # Test data containing completely unseen category values
    test_data = pd.DataFrame({
        "locality_name": ["Unseen MicroMarket", "Anna Nagar"],
        "zone_type": ["unknown_zone", "developed"],
        "land_type": ["residential", "novel_land_type"],
        "nearest_project_name": ["Brand New Project", "Project A"],
        "nearest_project_category": ["spaceport", "metro"],
        "nearest_project_stage_as_of_date": ["fantasy_stage", "approved"],
        "nearest_project_location_precision": ["exact", "unknown_precision"],
        "road_width_ft": [50.0, 40.0],
        "dist_city_centre_km": [5.0, 3.5],
    })

    # Should transform without crashing and assign -1 to unseen categories
    test_transformed = preprocessor.transform(test_data)
    assert test_transformed.loc[0, "locality_name"] == -1
    assert test_transformed.loc[1, "locality_name"] >= 0
    assert test_transformed.loc[0, "zone_type"] == -1
    assert test_transformed.loc[1, "land_type"] == -1


def test_preprocessor_rejects_transform_before_fit() -> None:
    """Verify ParcelPreprocessor raises RuntimeError if transform is called prior to fit."""
    preprocessor = ParcelPreprocessor()
    df = pd.DataFrame({"locality_name": ["Anna Nagar"]})
    with pytest.raises(RuntimeError, match="must be fitted on training data before transform"):
        preprocessor.transform(df)


# -------------------------------------------------------------------------
# 4. Split Determinism & Disjointness Tests
# -------------------------------------------------------------------------

def test_split_dataset_determinism_and_disjointness(sample_parcels_df: pd.DataFrame) -> None:
    """Verify split_dataset produces deterministic, disjoint partitions matching the ratio."""
    train_a, test_a = split_dataset(sample_parcels_df, test_size=0.20, random_seed=42)
    train_b, test_b = split_dataset(sample_parcels_df, test_size=0.20, random_seed=42)

    # Determinism
    pd.testing.assert_frame_equal(train_a, train_b)
    pd.testing.assert_frame_equal(test_a, test_b)

    # Disjoint indices
    assert len(set(train_a.index).intersection(set(test_a.index))) == 0

    # Ratios
    total_len = len(sample_parcels_df)
    assert len(test_a) == int(round(total_len * 0.20))
    assert len(train_a) == total_len - len(test_a)

    # Different seed produces different split
    _, test_diff = split_dataset(sample_parcels_df, test_size=0.20, random_seed=99)
    assert not test_a.index.equals(test_diff.index)


# -------------------------------------------------------------------------
# 5. Naive Median Baseline Tests
# -------------------------------------------------------------------------

def test_naive_baseline_uses_train_median_only() -> None:
    """Verify naive baseline predicts training median and never test median."""
    y_train = pd.Series([1000.0, 2000.0, 3000.0])  # median = 2000.0
    y_test = pd.Series([10000.0, 20000.0, 30000.0])  # median = 20000.0

    baseline = train_naive_baseline(y_train)
    assert baseline.train_median == 2000.0

    preds = baseline.predict(y_test)
    assert len(preds) == len(y_test)
    assert (preds == 2000.0).all()
    assert not (preds == 20000.0).any()

    metrics = baseline.evaluate(y_test)
    # y_test = [10000, 20000, 30000], pred = 2000 -> errors = [8000, 18000, 28000]
    # MAE = 54000 / 3 = 18000.0
    assert metrics["mae"] == pytest.approx(18000.0, abs=1e-2)


# -------------------------------------------------------------------------
# 6. Metric Calculations & Zero-Variance Handling Tests
# -------------------------------------------------------------------------

def test_compute_regression_metrics_accuracy() -> None:
    """Verify compute_regression_metrics against known hand-computed ground truth."""
    y_true = np.array([100.0, 200.0, 300.0])
    y_pred = np.array([110.0, 190.0, 300.0])

    # Abs errors: [10, 10, 0] -> MAE = 20/3 = 6.666667
    # Sq errors: [100, 100, 0] -> MSE = 200/3 -> RMSE = sqrt(66.66667) = 8.164966
    # SS_res = 200, SS_tot = (100-200)^2 + 0 + (300-200)^2 = 20000 -> R2 = 1 - 200/20000 = 0.99
    metrics = compute_regression_metrics(y_true, y_pred)
    assert metrics["mae"] == pytest.approx(20.0 / 3.0, abs=1e-4)
    assert metrics["rmse"] == pytest.approx(np.sqrt(200.0 / 3.0), abs=1e-4)
    assert metrics["r2"] == pytest.approx(0.99, abs=1e-4)
    assert metrics["sample_count"] == 3


def test_compute_regression_metrics_zero_variance_target() -> None:
    """Verify compute_regression_metrics handles zero-variance target without ZeroDivisionError."""
    y_true = np.array([500.0, 500.0, 500.0])
    y_pred = np.array([500.0, 500.0, 500.0])

    # Constant target: SS_tot = 0 -> R2 is mathematically undefined (nan)
    metrics = compute_regression_metrics(y_true, y_pred)
    assert metrics["mae"] == 0.0
    assert metrics["rmse"] == 0.0
    assert np.isnan(metrics["r2"])


def test_compute_regression_metrics_rejects_non_finite() -> None:
    """Verify compute_regression_metrics raises ValueError on NaN or Inf."""
    with pytest.raises(ValueError, match="contains NaN or infinite values"):
        compute_regression_metrics(np.array([100.0, np.nan]), np.array([100.0, 100.0]))

    with pytest.raises(ValueError, match="contains NaN or infinite values"):
        compute_regression_metrics(np.array([100.0, 100.0]), np.array([100.0, np.inf]))


def test_compare_models_calculation() -> None:
    """Verify compare_models computes expected deltas and percentage reductions."""
    base = {"mae": 1000.0, "rmse": 1500.0, "r2": 0.0}
    candidate = {"mae": 200.0, "rmse": 300.0, "r2": 0.85}

    comp = compare_models(base, candidate)
    assert comp["delta_mae"] == 800.0
    assert comp["pct_mae_improvement"] == 80.0
    assert comp["delta_rmse"] == 1200.0
    assert comp["pct_rmse_improvement"] == 80.0
    assert comp["delta_r2"] == 0.85
    assert comp["is_improvement"] is True


# -------------------------------------------------------------------------
# 7. LightGBM Reproducibility & Pipeline Integration Tests
# -------------------------------------------------------------------------

def test_lightgbm_training_and_inference_reproducibility(sample_parcels_df: pd.DataFrame) -> None:
    """Verify that LightGBM training produces bitwise identical predictions with identical seed."""
    X, y = prepare_feature_matrix(sample_parcels_df, require_target=True)
    assert y is not None

    preprocessor = ParcelPreprocessor().fit(X)
    X_enc = preprocessor.transform(X)

    model1 = train_lightgbm_regressor(X_enc, y, random_state=42)
    model2 = train_lightgbm_regressor(X_enc, y, random_state=42)

    pred1 = model1.predict(X_enc)
    pred2 = model2.predict(X_enc)

    np.testing.assert_allclose(pred1, pred2, rtol=1e-6, atol=1e-6)


# -------------------------------------------------------------------------
# 8. Saved Artifacts Integrity Tests
# -------------------------------------------------------------------------

def test_saved_artifacts_exist_and_loadable() -> None:
    """Verify saved Module 4 artifacts exist, load properly, and can score a test parcel."""
    model_path = MODEL_DIR / "model.joblib"
    preprocessor_path = MODEL_DIR / "preprocessor.joblib"
    metadata_path = MODEL_DIR / "metadata.json"
    metrics_path = MODEL_DIR / "metrics.json"
    feature_importance_path = MODEL_DIR / "feature_importance.csv"

    assert model_path.exists(), f"Missing artifact: {model_path}"
    assert preprocessor_path.exists(), f"Missing artifact: {preprocessor_path}"
    assert metadata_path.exists(), f"Missing artifact: {metadata_path}"
    assert metrics_path.exists(), f"Missing artifact: {metrics_path}"
    assert feature_importance_path.exists(), f"Missing artifact: {feature_importance_path}"

    # Load artifacts
    model = joblib.load(model_path)
    preprocessor = joblib.load(preprocessor_path)

    with open(metadata_path, "r", encoding="utf-8") as f:
        metadata = json.load(f)
    with open(metrics_path, "r", encoding="utf-8") as f:
        metrics = json.load(f)

    # Check metadata integrity
    assert metadata["target"]["name"] == "price_per_sqft"
    assert metadata["features"]["total_approved_features"] == 29
    assert "guideline_value_per_sqft" in metadata["features"]["excluded_columns"]
    assert "synthetic" in metadata["notice"].lower()

    # Check metrics integrity
    assert metrics["comparison"]["is_improvement"] is True
    assert metrics["lightgbm_baseline"]["r2"] > 0.90
    assert metrics["lightgbm_baseline"]["mae"] < metrics["naive_baseline"]["mae"]

    # Check feature importance integrity
    fi_df = pd.read_csv(feature_importance_path)
    assert "feature" in fi_df.columns
    assert "importance_split" in fi_df.columns
    assert len(fi_df) == 29

    # Score a single sample row from processed data
    sample_raw = pd.read_csv(TRAINING_PROCESSED_DATA_PATH, nrows=1)
    X_sample, _ = prepare_feature_matrix(sample_raw, require_target=False)
    X_sample_enc = preprocessor.transform(X_sample)
    pred_price = model.predict(X_sample_enc)[0]

    assert np.isfinite(pred_price)
    assert pred_price >= MIN_PRICE_PER_SQFT
    assert pred_price <= 50000.0  # reasonable upper bound
