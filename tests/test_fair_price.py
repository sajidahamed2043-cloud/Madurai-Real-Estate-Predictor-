"""Unit and integration tests for Module 6: fair-price checker."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import joblib
import pandas as pd
import pytest
from sklearn.model_selection import train_test_split

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from ml.explainability.explain import (  # noqa: E402
    build_explainer,
    sample_background_matrix,
)
from ml.preprocessing.pipeline import ParcelPreprocessor  # noqa: E402
from ml.training.config import (  # noqa: E402
    DEFAULT_DATA_PATH,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
)
from ml.valuation.fair_price import (  # noqa: E402
    check_fair_price,
    describe_contribution,
    load_default_tolerance_pct,
)


@pytest.fixture(scope="module")
def valuation_context():
    """Load saved model, preprocessor, explainer, and a sample test parcel."""
    model = joblib.load(DEFAULT_OUTPUT_DIR / "model.joblib")
    preprocessor = ParcelPreprocessor.load(DEFAULT_OUTPUT_DIR / "preprocessor.joblib")
    df = pd.read_csv(DEFAULT_DATA_PATH)
    train_df, test_df = train_test_split(
        df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    bg = sample_background_matrix(preprocessor.transform(train_df))
    explainer = build_explainer(model, bg)
    sample_parcel = test_df.iloc[[0]]
    predicted = float(model.predict(preprocessor.transform(sample_parcel))[0])
    return model, preprocessor, explainer, sample_parcel, test_df, predicted


def test_asking_equal_to_predicted_is_fair_with_zero_gap(valuation_context) -> None:
    """Asking price equal to predicted price returns verdict 'fair' and gap 0.0."""
    model, preprocessor, explainer, parcel, _, predicted = valuation_context
    result = check_fair_price(
        model,
        preprocessor,
        parcel,
        asking_price_per_sqft=predicted,
        tolerance_pct=load_default_tolerance_pct(),
        explainer=explainer,
    )

    assert result["verdict"] == "fair"
    assert result["price_gap_pct"] == 0.0
    assert result["asking_price_per_sqft"] == pytest.approx(predicted)
    assert result["predicted_price_per_sqft"] == pytest.approx(predicted)


def test_asking_above_and_below_band_returns_overpriced_and_underpriced(
    valuation_context,
) -> None:
    """+25% above prediction is 'overpriced'; -25% below is 'underpriced'."""
    model, preprocessor, explainer, parcel, _, predicted = valuation_context
    tol = load_default_tolerance_pct()
    assert tol == pytest.approx(10.0)

    high_result = check_fair_price(
        model, preprocessor, parcel, predicted * 1.25, tolerance_pct=tol, explainer=explainer
    )
    low_result = check_fair_price(
        model, preprocessor, parcel, predicted * 0.75, tolerance_pct=tol, explainer=explainer
    )

    assert high_result["verdict"] == "overpriced"
    assert high_result["price_gap_pct"] == pytest.approx(25.0)
    assert low_result["verdict"] == "underpriced"
    assert low_result["price_gap_pct"] == pytest.approx(-25.0)


def test_asking_at_exact_band_edges_is_fair(valuation_context) -> None:
    """Band boundaries are inclusive: exact band_low and band_high yield 'fair'."""
    model, preprocessor, explainer, parcel, _, predicted = valuation_context
    tol = 10.0
    band_low = predicted * (1.0 - tol / 100.0)
    band_high = predicted * (1.0 + tol / 100.0)

    low_edge = check_fair_price(
        model, preprocessor, parcel, band_low, tolerance_pct=tol, explainer=explainer
    )
    high_edge = check_fair_price(
        model, preprocessor, parcel, band_high, tolerance_pct=tol, explainer=explainer
    )

    assert low_edge["verdict"] == "fair"
    assert high_edge["verdict"] == "fair"
    assert low_edge["band_low"] == pytest.approx(band_low)
    assert high_edge["band_high"] == pytest.approx(band_high)


@pytest.mark.parametrize(
    "bad_price",
    [0, 0.0, -500.0, float("nan"), float("inf"), float("-inf"), "5000", True, None],
)
def test_invalid_asking_price_raises_value_error(valuation_context, bad_price) -> None:
    """Zero, negative, NaN, infinite, boolean, None, or string asking prices raise ValueError."""
    model, preprocessor, explainer, parcel, _, _ = valuation_context
    with pytest.raises(ValueError, match="asking_price_per_sqft"):
        check_fair_price(
            model, preprocessor, parcel, bad_price, tolerance_pct=10.0, explainer=explainer
        )


@pytest.mark.parametrize(
    "bad_tol",
    [-0.1, -10.0, 50.01, 100.0, float("nan"), float("inf"), "10", False],
)
def test_invalid_tolerance_pct_raises_value_error(valuation_context, bad_tol) -> None:
    """tolerance_pct outside [0, 50] or non-numeric raises ValueError."""
    model, preprocessor, explainer, parcel, _, predicted = valuation_context
    with pytest.raises(ValueError, match="tolerance_pct"):
        check_fair_price(
            model, preprocessor, parcel, predicted, tolerance_pct=bad_tol, explainer=explainer
        )


def test_multi_row_parcel_raises_value_error(valuation_context) -> None:
    """Passing more than one parcel row raises ValueError."""
    model, preprocessor, explainer, _, test_df, predicted = valuation_context
    with pytest.raises(ValueError, match="single row"):
        check_fair_price(
            model, preprocessor, test_df.iloc[:2], predicted, tolerance_pct=10.0, explainer=explainer
        )


def test_explanation_has_five_sorted_items_with_sentences(valuation_context) -> None:
    """Explanation holds 5 items sorted by abs(effect) descending with non-empty sentences."""
    model, preprocessor, explainer, parcel, _, predicted = valuation_context
    result = check_fair_price(
        model, preprocessor, parcel, predicted, tolerance_pct=10.0, explainer=explainer
    )

    explanation = result["explanation"]
    assert len(explanation) == 5

    abs_effects = [abs(item["effect"]) for item in explanation]
    assert abs_effects == sorted(abs_effects, reverse=True)

    for item in explanation:
        assert set(item.keys()) == {"feature", "value", "effect", "sentence"}
        assert isinstance(item["feature"], str) and item["feature"]
        assert math.isfinite(item["effect"])
        assert isinstance(item["sentence"], str) and len(item["sentence"].strip()) > 0
        assert "INR per sq ft" in item["sentence"]


def test_describe_contribution_known_and_fallback_labels() -> None:
    """describe_contribution maps known features and falls back to spaces for unknown ones."""
    known_low = describe_contribution("dist_main_road_km", -120.4)
    assert known_low == "distance to main road lowers the estimate by 120 INR per sq ft"

    known_high = describe_contribution("locality_name", 850.2)
    assert known_high == "locality raises the estimate by 850 INR per sq ft"

    fallback = describe_contribution("custom_soil_quality_index", 45.0)
    assert fallback == "custom soil quality index raises the estimate by 45 INR per sq ft"

    zero_effect = describe_contribution("road_width_ft", 0.0)
    assert "road width" in zero_effect and "0 INR per sq ft" in zero_effect
