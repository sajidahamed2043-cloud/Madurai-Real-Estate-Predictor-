"""Unit tests for backend.reliability.scoring (rule-based reliability levels and signals)."""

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


def test_all_signals_pass_returns_high() -> None:
    res = score_reliability(_good_inputs())
    assert res["level"] == "High"
    assert 1 <= len(res["reasons"]) <= 4
    assert all(sig["passed"] is True for sig in res["signals"].values())
    for reason in res["reasons"]:
        low_r = reason.lower()
        assert "guarantee" not in low_r
        assert "accura" not in low_r


@pytest.mark.parametrize(
    ("overrides", "expected_signal", "expected_level", "reason_substr"),
    [
        # Signal 1: out of training range always forces Low
        ({"area_sqft": 15000.0}, "in_training_range", "Low", "larger than 99%"),
        ({"area_sqft": 300.0}, "in_training_range", "Low", "smaller than 99%"),
        ({"road_width_ft": 150.0}, "in_training_range", "Low", "wider than 99%"),
        ({"road_width_ft": 8.0}, "in_training_range", "Low", "narrower than 99%"),
        # Signal 2: comparable support fail alone -> Medium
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
            "relaxed",
        ),
        # Signal 3: comparable agreement fail alone -> Medium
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
            "differs noticeably",
        ),
        (
            {
                "comparables": {
                    "items": [{"parcel_id": i, "similarity": 0.90} for i in range(1, 6)],
                    "median": 10000.0,
                    "dispersion": 0.50,
                    "relaxed_land_type": False,
                }
            },
            "comparable_agreement",
            "Medium",
            "wide spread",
        ),
        # Signal 4: wide conformal interval fail alone -> Medium
        ({"conformal_half_width": 0.30}, "interval_width", "Medium", "80% typical price range"),
        ({"conformal_half_width": None}, "interval_width", "Medium", "80% typical price range"),
        # Signal 5: small calibration slice (agricultural n=100) caps at Medium
        (
            {"land_type": "agricultural", "calibration_slice_n": 100},
            "calibration_support",
            "Medium",
            "agricultural plots is small (n=100)",
        ),
    ],
)
def test_individual_signal_fail_paths(
    overrides: dict, expected_signal: str, expected_level: str, reason_substr: str
) -> None:
    res = score_reliability(_good_inputs(**overrides))
    assert res["signals"][expected_signal]["passed"] is False
    assert res["level"] == expected_level
    assert any(reason_substr.lower() in r.lower() for r in res["reasons"])


def test_two_core_failures_force_low() -> None:
    # Both interval_width and comparable_agreement fail -> Low
    res = score_reliability(
        _good_inputs(
            conformal_half_width=0.35,
            ml_estimate=16000.0,
        )
    )
    assert res["signals"]["interval_width"]["passed"] is False
    assert res["signals"]["comparable_agreement"]["passed"] is False
    assert res["level"] == "Low"


def test_zero_comparables_forces_low() -> None:
    # Zero comparables fails both comparable_support and comparable_agreement -> Low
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


def test_agricultural_cap_does_not_alone_force_low_with_one_other_warning() -> None:
    # Agricultural (n=100) + 1 core failure -> stays Medium (cap only, not Low)
    res = score_reliability(
        _good_inputs(
            land_type="agricultural",
            calibration_slice_n=100,
            conformal_half_width=0.25,
        )
    )
    assert res["level"] == "Medium"
    assert res["signals"]["calibration_support"]["capped_to_medium"] is True


def test_reasons_capped_at_4_and_ordered_most_important_first() -> None:
    # Trigger all 5+ failure reasons simultaneously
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
    assert len(res["reasons"]) == 4
    # Most important (training range) must appear first
    assert "Area is larger than" in res["reasons"][0]
    assert "Road width is wider than" in res["reasons"][1]


def test_thresholds_read_from_config_change_outcome() -> None:
    default_cfg = load_reliability_config().scoring
    # Under default config (max_conformal_half_width=0.20), 0.16 passes -> High
    assert score_reliability(_good_inputs(conformal_half_width=0.16), config=default_cfg)["level"] == "High"

    # Under stricter config (max_conformal_half_width=0.10), 0.16 fails -> Medium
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
