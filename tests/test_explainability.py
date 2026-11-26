"""Unit and integration tests for Module 5: SHAP explainability."""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import RandomForestRegressor
from sklearn.model_selection import train_test_split

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.explainability.explain import (  # noqa: E402
    DEFAULT_BACKGROUND_SAMPLES,
    build_explainer,
    explain_parcel,
    global_importance,
    sample_background_matrix,
    save_global_importance_csv,
)
from ml.preprocessing.pipeline import ParcelPreprocessor  # noqa: E402
from ml.training.config import (  # noqa: E402
    DEFAULT_DATA_PATH,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
)


@pytest.fixture(scope="module")
def baseline_artifacts():
    """Load the saved baseline LightGBM model, preprocessor, and train/test splits."""
    model = joblib.load(DEFAULT_OUTPUT_DIR / "model.joblib")
    preprocessor = ParcelPreprocessor.load(DEFAULT_OUTPUT_DIR / "preprocessor.joblib")
    df = pd.read_csv(DEFAULT_DATA_PATH)
    train_df, test_df = train_test_split(
        df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    return model, preprocessor, train_df, test_df


def test_additivity_holds_for_five_random_parcels(baseline_artifacts) -> None:
    """Base + sum(top contributions) + other_features equals predicted price within 1e-6."""
    model, preprocessor, train_df, test_df = baseline_artifacts
    bg_matrix = sample_background_matrix(
        preprocessor.transform(train_df),
        n_samples=DEFAULT_BACKGROUND_SAMPLES,
        random_seed=DEFAULT_RANDOM_SEED,
    )
    explainer = build_explainer(model, bg_matrix)

    sample_parcels = test_df.sample(n=5, random_state=DEFAULT_RANDOM_SEED)
    for idx in range(len(sample_parcels)):
        parcel_row = sample_parcels.iloc[[idx]]
        result = explain_parcel(model, preprocessor, parcel_row, explainer=explainer)

        reconstructed = (
            result["base_value_per_sqft"]
            + sum(item[2] for item in result["contributions"])
            + result["other_features"]
        )
        assert reconstructed == pytest.approx(result["predicted_price_per_sqft"], abs=1e-6)


def test_explain_parcel_returns_at_most_ten_sorted_contributions(baseline_artifacts) -> None:
    """explain_parcel returns at most 10 items sorted by absolute shap_value descending."""
    model, preprocessor, _, test_df = baseline_artifacts
    result = explain_parcel(model, preprocessor, test_df.iloc[[0]])

    contributions = result["contributions"]
    assert 1 <= len(contributions) <= 10
    abs_values = [abs(item[2]) for item in contributions]
    assert abs_values == sorted(abs_values, reverse=True)
    for feature_name, _, shap_val in contributions:
        assert isinstance(feature_name, str)
        assert isinstance(shap_val, float)


def test_global_importance_has_unique_original_features(baseline_artifacts) -> None:
    """Global importance has one row per original feature and no duplicate names."""
    model, preprocessor, _, test_df = baseline_artifacts
    sample_df = test_df.sample(n=100, random_state=DEFAULT_RANDOM_SEED)

    importance_df = global_importance(model, preprocessor, sample_df)
    expected_features = set(preprocessor.numeric_features + preprocessor.categorical_features)

    assert list(importance_df.columns) == ["feature", "mean_abs_shap"]
    assert len(importance_df) == len(expected_features)
    assert importance_df["feature"].is_unique
    assert set(importance_df["feature"]) == expected_features
    assert (importance_df["mean_abs_shap"] >= 0.0).all()
    assert importance_df["mean_abs_shap"].tolist() == sorted(
        importance_df["mean_abs_shap"].tolist(), reverse=True
    )


def test_non_lightgbm_model_raises_clear_error(baseline_artifacts) -> None:
    """Passing a non-LightGBM model must raise a clear TypeError."""
    _, preprocessor, train_df, test_df = baseline_artifacts
    X_small = preprocessor.transform(train_df.iloc[:20])
    y_small = train_df["price_per_sqft"].iloc[:20].to_numpy()

    rf_model = RandomForestRegressor(n_estimators=5, random_state=0).fit(X_small, y_small)

    with pytest.raises(TypeError, match="LGBMRegressor"):
        build_explainer(rf_model, X_small)

    with pytest.raises(TypeError, match="LGBMRegressor"):
        explain_parcel(rf_model, preprocessor, test_df.iloc[[0]])

    with pytest.raises(TypeError, match="LGBMRegressor"):
        global_importance(rf_model, preprocessor, test_df.iloc[:10])


def test_background_sample_is_reproducible_with_same_seed(baseline_artifacts) -> None:
    """sample_background_matrix returns identical rows for the same seed."""
    _, preprocessor, train_df, _ = baseline_artifacts
    X_train = preprocessor.transform(train_df)

    bg_a = sample_background_matrix(X_train)
    bg_b = sample_background_matrix(X_train)
    bg_other = sample_background_matrix(X_train, random_seed=999)

    assert len(bg_a) == DEFAULT_BACKGROUND_SAMPLES
    pd.testing.assert_frame_equal(bg_a, bg_b)
    assert not bg_a.index.equals(bg_other.index)


def test_save_global_importance_csv_writes_to_tmp_path(
    baseline_artifacts, tmp_path: Path
) -> None:
    """save_global_importance_csv creates parent dirs and writes valid CSV in tmp_path."""
    model, preprocessor, _, test_df = baseline_artifacts
    importance_df = global_importance(model, preprocessor, test_df.iloc[:50])

    target_csv = tmp_path / "explainability" / "global_importance.csv"
    written_path = save_global_importance_csv(importance_df, target_csv)

    assert written_path == target_csv
    assert target_csv.is_file()
    loaded = pd.read_csv(target_csv)
    assert list(loaded.columns) == ["feature", "mean_abs_shap"]
    assert len(loaded) == len(importance_df)
