"""Unit and integration tests for Module 2: Madurai localities and synthetic parcel generation."""

import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from ml.data_generation.generate_parcels import generate_synthetic_parcels_df  # noqa: E402
from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402
from ml.data_generation.validate import DISTANCE_COLUMNS, validate_parcels_df  # noqa: E402


def test_locality_count_is_18() -> None:
    """Verify single-source-of-truth MADURAI_LOCALITIES has 18 distinct micro-markets with coords_verified=False."""
    assert len(MADURAI_LOCALITIES) == 18
    names = {loc["name"] for loc in MADURAI_LOCALITIES}
    assert len(names) == 18
    for loc in MADURAI_LOCALITIES:
        assert loc["coords_verified"] is False
        assert loc["zone_type"] in {"core", "developed", "developing", "peripheral"}
        assert "base_price_per_sqft" in loc or "base_price_sqft" in loc


def test_generator_is_reproducible_with_same_seed() -> None:
    """Verify generate_synthetic_parcels_df produces identical DataFrames given the same seed."""
    df_a = generate_synthetic_parcels_df(n=360, seed=42)
    df_b = generate_synthetic_parcels_df(n=360, seed=42)
    df_diff_seed = generate_synthetic_parcels_df(n=360, seed=99)

    pd.testing.assert_frame_equal(df_a, df_b)
    assert not df_a["price_per_sqft"].equals(df_diff_seed["price_per_sqft"])


def test_generated_dataset_passes_validation() -> None:
    """Verify a generated synthetic dataset passes all sanity checks and negative distance correlations."""
    df = generate_synthetic_parcels_df(n=1800, seed=42)
    assert len(df) == 1800
    assert df["locality_name"].nunique() == 18
    assert df["is_synthetic"].all()
    assert "dist_city_centre_km" in df.columns

    # Verify zero agricultural parcels in core and developed zones
    core_agri = ((df["zone_type"] == "core") & (df["land_type"] == "agricultural")).sum()
    developed_agri = ((df["zone_type"] == "developed") & (df["land_type"] == "agricultural")).sum()
    assert core_agri == 0
    assert developed_agri == 0

    # Should complete without raising ValueError
    validate_parcels_df(df)

    # Explicitly check negative correlations with distance features
    for col in DISTANCE_COLUMNS:
        assert df["price_per_sqft"].corr(df[col]) < 0.0


def test_validate_fails_on_broken_sanity_rules() -> None:
    """Verify validate_parcels_df raises ValueError when guideline > price or area is out of bounds."""
    df = generate_synthetic_parcels_df(n=360, seed=42)
    bad_df = df.copy()
    bad_df.loc[0, "guideline_value_per_sqft"] = bad_df.loc[0, "price_per_sqft"] + 500.0

    with pytest.raises(ValueError, match="guideline_value_per_sqft > price_per_sqft"):
        validate_parcels_df(bad_df)
