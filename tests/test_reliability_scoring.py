"""Unit tests for backend.reliability.scoring (v2 structure: core signals vs non-core caps)."""

from __future__ import annotations

import pandas as pd
import pytest

from backend.reliability.config import ScoringConfig, load_reliability_config
from backend.reliability.scoring import (
    RELIABILITY_NOTE,
    TrainingRangeBounds,
    compute_training_range_bounds,
    extract_calibration_slice_n,
    score_reliability,
)

DEFAULT_BOUNDS = TrainingRangeBounds(
    area_low=600.0,
    area_high=12000.0,
    road_low=15.0,
    road_high=100.0,
    lower_pct=1.0,
    upper_pct=99.0,
)


def _good_inputs(**overrides) -> dict:
    base = {
        "area_sqft": 1800.0,
        "road_width_ft": 40.0,
        "land_type": "commercial",
        "ml_estimate": 10000.0,
        "training_bounds": DEFAULT_BOUNDS,
        "comparables": {
            "items": [
                {"parcel_id": i, "similarity": 0.90, "price_per_sqft": 10000.0}
                for i in range(1, 6)
            ],
            "median": 10000.0,
            "min": 9500.0,
            "max": 10500.0,
            "dispersion": 0.10,
            "relaxed_land_type": False,
        },
        "conformal_half_width": 0.1595,
        "calibration_slice_n": 234,
    }
    base.update(overrides)
    return base


def test_all_signals_pass_returns_high_and_flag_false() -> None:
    res = score_reliability(_good_inputs())
    assert res["level"] == "High"
    assert res["outside_training_range"] is False
    assert 1 <= len(res["reasons"]) <= 4
    assert all(sig["passed"] is True for sig in res["signals"].values())
    for reason in res["reasons"]:
        low_r = reason.lower()
        assert "guarantee" not in low_r
        assert "accura" not in low_r


@pytest.mark.parametrize(
    ("overrides", "expected_signal", "expected_level", "expected_oor", "reason_substr"),
    [
        # Non-core: out-of-range alone caps at Medium + sets outside_training_range=True (never Low)
        ({"area_sqft": 15000.0}, "in_training_range", "Medium", True, "larger than 99%"),
        ({"area_sqft": 300.0}, "in_training_range", "Medium", True, "smaller than 99%"),
        ({"road_width_ft": 150.0}, "in_training_range", "Medium", True, "wider than 99%"),
        ({"road_width_ft": 8.0}, "in_training_range", "Medium", True, "narrower than 99%"),
        # Core 1: comparable support fail alone -> Medium
        (
            {
                "comparables": {
                    "items": [{"parcel_id": i, "similarity": 0.40} for i in range(1, 6)],
                    "median": 10000.0,
                    "dispersion": 0.10,
                    "relaxed_land_type": False,
                }
            },
            "comparable_support",
            "Medium",
            False,
            "closely match",
        ),
        (
            {
                "comparables": {
                    "items": [{"parcel_id": i, "similarity": 0.85} for i in range(1, 6)],
                    "median": 10000.0,
                    "dispersion": 0.10,
                    "relaxed_land_type": True,
                }
            },
            "comparable_support",
            "Medium",
            False,
            "relaxed",
        ),
        # Core 2: estimate-vs-comparable agreement fail alone -> Medium
        (
            {
                "ml_estimate": 15000.0,
                "comparables": {
                    "items": [{"parcel_id": i, "similarity": 0.90} for i in range(1, 6)],
                    "median": 10000.0,
                    "dispersion": 0.10,
                    "relaxed_land_type": False,
                },
            },
            "comparable_agreement",
            "Medium",
            False,
            "differs noticeably",
        ),
        # Core 3: comparable dispersion fail alone -> Medium
        (
            {
                "comparables": {
                    "items": [{"parcel_id": i, "similarity": 0.90} for i in range(1, 6)],
                    "median": 10000.0,
                    "dispersion": 0.50,
                    "relaxed_land_type": False,
                }
            },
            "comparable_dispersion",
            "Medium",
            False,
            "wide spread",
        ),
        # Non-core: wide conformal interval fail alone -> Medium
        ({"conformal_half_width": 0.30}, "interval_width", "Medium", False, "80% typical price range"),
        ({"conformal_half_width": None}, "interval_width", "Medium", False, "80% typical price range"),
        # Non-core: small calibration slice (agricultural n=100) caps at Medium
        (
            {"land_type": "agricultural", "calibration_slice_n": 100},
            "calibration_support",
            "Medium",
            False,
            "agricultural plots is small (n=100)",
        ),
    ],
)
def test_individual_signal_fail_paths(
    overrides: dict,
    expected_signal: str,
    expected_level: str,
    expected_oor: bool,
    reason_substr: str,
) -> None:
    res = score_reliability(_good_inputs(**overrides))
    assert res["signals"][expected_signal]["passed"] is False
    assert res["level"] == expected_level
    assert res["outside_training_range"] is expected_oor
    assert any(reason_substr.lower() in r.lower() for r in res["reasons"])


def test_two_core_failures_force_low_even_in_training_range() -> None:
    # Agreement + dispersion both fail (2 core failures) -> Low, outside_training_range=False
    res = score_reliability(
        _good_inputs(
            ml_estimate=16000.0,
            comparables={
                "items": [{"parcel_id": i, "similarity": 0.90} for i in range(1, 6)],
                "median": 10000.0,
                "dispersion": 0.50,
                "relaxed_land_type": False,
            },
        )
    )
    assert res["signals"]["comparable_agreement"]["passed"] is False
    assert res["signals"]["comparable_dispersion"]["passed"] is False
    assert res["level"] == "Low"
    assert res["outside_training_range"] is False


def test_out_of_range_plus_two_core_failures_returns_low_with_flag() -> None:
    res = score_reliability(
        _good_inputs(
            area_sqft=50000.0,
            ml_estimate=16000.0,
            comparables={
                "items": [{"parcel_id": i, "similarity": 0.40} for i in range(1, 6)],
                "median": 10000.0,
                "dispersion": 0.10,
                "relaxed_land_type": False,
            },
        )
    )
    assert res["level"] == "Low"
    assert res["outside_training_range"] is True
    assert res["signals"]["comparable_support"]["passed"] is False
    assert res["signals"]["comparable_agreement"]["passed"] is False


def test_all_non_core_failures_without_core_failures_stay_medium() -> None:
    # Out-of-range + wide conformal width + agricultural small slice, but all 3 core signals pass
    res = score_reliability(
        _good_inputs(
            area_sqft=50000.0,
            road_width_ft=200.0,
            conformal_half_width=0.35,
            land_type="agricultural",
            calibration_slice_n=100,
        )
    )
    assert res["level"] == "Medium"
    assert res["outside_training_range"] is True
    assert res["signals"]["comparable_support"]["passed"] is True
    assert res["signals"]["comparable_agreement"]["passed"] is True
    assert res["signals"]["comparable_dispersion"]["passed"] is True


def test_zero_comparables_forces_low() -> None:
    # Zero comparables fails all 3 core signals -> Low
    res = score_reliability(
        _good_inputs(
            comparables={
                "items": [],
                "median": None,
                "min": None,
                "max": None,
                "dispersion": None,
                "relaxed_land_type": False,
            }
        )
    )
    assert res["level"] == "Low"
    assert res["signals"]["comparable_support"]["passed"] is False
    assert res["signals"]["comparable_agreement"]["passed"] is False
    assert res["signals"]["comparable_dispersion"]["passed"] is False


def test_reasons_capped_at_4_and_ordered_core_first() -> None:
    # Trigger all core + non-core failure reasons simultaneously
    res = score_reliability(
        _good_inputs(
            area_sqft=50000.0,
            road_width_ft=200.0,
            land_type="agricultural",
            calibration_slice_n=100,
            ml_estimate=25000.0,
            conformal_half_width=0.35,
            comparables={
                "items": [{"parcel_id": i, "similarity": 0.30} for i in range(1, 6)],
                "median": 10000.0,
                "dispersion": 0.60,
                "relaxed_land_type": True,
            },
        )
    )
    assert res["level"] == "Low"
    assert res["outside_training_range"] is True
    assert len(res["reasons"]) == 4
    # Core comparable reasons appear first
    assert "relaxed" in res["reasons"][0].lower()
    assert "closely match" in res["reasons"][1].lower()


def test_thresholds_read_from_config_change_outcome() -> None:
    default_cfg = load_reliability_config().scoring
    assert score_reliability(_good_inputs(conformal_half_width=0.16), config=default_cfg)["level"] == "High"

    strict_cfg = ScoringConfig(
        training_range_lower_pct=default_cfg.training_range_lower_pct,
        training_range_upper_pct=default_cfg.training_range_upper_pct,
        min_similar_comparables=default_cfg.min_similar_comparables,
        comparable_similarity_threshold=default_cfg.comparable_similarity_threshold,
        max_estimate_vs_median_ratio_diff=default_cfg.max_estimate_vs_median_ratio_diff,
        max_comparable_dispersion=default_cfg.max_comparable_dispersion,
        max_conformal_half_width=0.10,
        min_calibration_slice_n=default_cfg.min_calibration_slice_n,
        low_fail_count_threshold=default_cfg.low_fail_count_threshold,
        max_reasons=default_cfg.max_reasons,
    )
    res = score_reliability(_good_inputs(conformal_half_width=0.16), config=strict_cfg)
    assert res["level"] == "Medium"
    assert res["signals"]["interval_width"]["passed"] is False


def test_training_bounds_and_calibration_slice_helpers() -> None:
    df = pd.DataFrame(
        {
            "area_sqft": [float(x) for x in range(100, 1100, 10)],
            "road_width_ft": [20.0 + (x % 5) * 10.0 for x in range(100)],
        }
    )
    bounds = compute_training_range_bounds(df)
    assert bounds.area_low < bounds.area_high
    assert bounds.road_low < bounds.road_high

    cal = {
        "n_calibration": 960,
        "quantiles": {
            "by_land_type": {
                "agricultural": {"n_calibration": 100},
                "commercial": {"n_calibration": 234},
            }
        },
    }
    assert extract_calibration_slice_n(cal, "agricultural") == 100
    assert extract_calibration_slice_n(cal, "commercial") == 234
    assert extract_calibration_slice_n(cal, "unknown_type") == 960
    assert extract_calibration_slice_n(None, "agricultural") is None
    assert "not a guarantee of accuracy" in RELIABILITY_NOTE
    assert "synthetic training dataset" in RELIABILITY_NOTE
