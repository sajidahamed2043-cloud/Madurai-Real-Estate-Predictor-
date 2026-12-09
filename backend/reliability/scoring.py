"""Pure-function rule-based reliability scoring for parcel valuations."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any, Mapping, Optional

import numpy as np
import pandas as pd

from backend.reliability.config import ScoringConfig, load_reliability_config

RELIABILITY_NOTE = (
    "Reflects how much similar data supports this estimate, not a guarantee of accuracy. "
    "Comparables come from the synthetic training dataset."
)


@dataclass(frozen=True)
class TrainingRangeBounds:
    """Percentile bounds for numeric parcel features computed from training data."""

    area_low: float
    area_high: float
    road_low: float
    road_high: float
    lower_pct: float
    upper_pct: float


def compute_training_range_bounds(
    train_df: pd.DataFrame,
    *,
    config: Optional[ScoringConfig] = None,
) -> TrainingRangeBounds:
    """Compute training-set percentile bounds for area_sqft and road_width_ft."""
    cfg = config if config is not None else load_reliability_config().scoring
    road_col = "road_width_ft" if "road_width_ft" in train_df.columns else "road_width"
    if "area_sqft" not in train_df.columns or road_col not in train_df.columns:
        raise ValueError("train_df must contain 'area_sqft' and 'road_width_ft' columns.")
    if train_df.empty:
        raise ValueError("train_df must not be empty.")

    lo = cfg.training_range_lower_pct
    hi = cfg.training_range_upper_pct
    area_low, area_high = np.percentile(train_df["area_sqft"].astype(float), [lo, hi])
    road_low, road_high = np.percentile(train_df[road_col].astype(float), [lo, hi])
    return TrainingRangeBounds(
        area_low=round(float(area_low), 4),
        area_high=round(float(area_high), 4),
        road_low=round(float(road_low), 4),
        road_high=round(float(road_high), 4),
        lower_pct=lo,
        upper_pct=hi,
    )


def extract_calibration_slice_n(
    calibration: Optional[Mapping[str, Any]],
    land_type: Optional[str],
) -> Optional[int]:
    """Return the calibration sample count for ``land_type`` from calibration.json."""
    if not calibration:
        return None
    quantiles = calibration.get("quantiles") or {}
    by_lt = quantiles.get("by_land_type") or {}
    if land_type is not None:
        key = str(land_type).strip().lower()
        for lt_name, grp in by_lt.items():
            if str(lt_name).strip().lower() == key and isinstance(grp, Mapping):
                if "n_calibration" in grp and grp["n_calibration"] is not None:
                    return int(grp["n_calibration"])
    if "n_calibration" in calibration and calibration["n_calibration"] is not None:
        return int(calibration["n_calibration"])
    return None


def _format_pct_label(pct: float) -> str:
    return str(int(pct)) if float(pct).is_integer() else f"{pct:g}"


def _extract_bounds(
    raw_bounds: TrainingRangeBounds | Mapping[str, Any],
    cfg: ScoringConfig,
) -> TrainingRangeBounds:
    if isinstance(raw_bounds, TrainingRangeBounds):
        return raw_bounds
    return TrainingRangeBounds(
        area_low=float(raw_bounds["area_low"]),
        area_high=float(raw_bounds["area_high"]),
        road_low=float(raw_bounds["road_low"]),
        road_high=float(raw_bounds["road_high"]),
        lower_pct=float(raw_bounds.get("lower_pct", cfg.training_range_lower_pct)),
        upper_pct=float(raw_bounds.get("upper_pct", cfg.training_range_upper_pct)),
    )


def score_reliability(
    inputs: Mapping[str, Any],
    *,
    config: Optional[ScoringConfig] = None,
) -> dict[str, Any]:
    """Evaluate rule-based reliability signals and return level, flag, reasons, and signals.

    Core signals (drive ``Low`` when >= ``low_fail_count_threshold`` fail):
      1. ``comparable_support``: enough closely matching comparables without relaxing land_type.
      2. ``comparable_agreement``: |ML estimate / comparable median - 1| within threshold.
      3. ``comparable_dispersion``: comparable IQR/median within threshold.

    Non-core cap signals (can cap ``High`` -> ``Medium``, never drive ``Low`` alone):
      4. ``in_training_range``: sets ``outside_training_range: true`` + reason when outside bounds.
      5. ``interval_width``: conformal relative half-width vs threshold.
      6. ``calibration_support``: small land-type calibration slice (e.g. agricultural n=100).

    High requires all 6 signals passing.
    """
    cfg = config if config is not None else load_reliability_config().scoring

    area_sqft = float(inputs["area_sqft"])
    if "road_width_ft" in inputs and inputs["road_width_ft"] is not None:
        road_width_ft = float(inputs["road_width_ft"])
    elif "road_width" in inputs and inputs["road_width"] is not None:
        road_width_ft = float(inputs["road_width"])
    else:
        raise ValueError("inputs must include 'road_width_ft' or 'road_width'.")

    land_type = str(inputs.get("land_type") or "").strip().lower()
    ml_estimate = float(inputs["ml_estimate"])
    bounds = _extract_bounds(inputs["training_bounds"], cfg)
    comparables = inputs.get("comparables") or {}
    comp_items = list(comparables.get("items") or [])
    comp_median = comparables.get("median")
    comp_dispersion = comparables.get("dispersion")
    relaxed_land_type = bool(comparables.get("relaxed_land_type", False))
    conformal_half_width = inputs.get("conformal_half_width")
    calibration_slice_n = inputs.get("calibration_slice_n")

    upper_label = _format_pct_label(bounds.upper_pct)
    reasons: list[str] = []

    # Core 1: Comparable support
    total_comparables = len(comp_items)
    similar_count = sum(
        1
        for item in comp_items
        if float(item.get("similarity", 0.0)) >= cfg.comparable_similarity_threshold
    )
    comparable_support_passed = (
        similar_count >= cfg.min_similar_comparables and not relaxed_land_type
    )
    if total_comparables == 0:
        reasons.append("No comparable synthetic parcels match this plot.")
    else:
        if relaxed_land_type:
            reasons.append(
                "Few same-land-type parcels exist, so comparable matching was relaxed."
            )
        if similar_count < cfg.min_similar_comparables:
            reasons.append(
                f"Only {similar_count} of {total_comparables} comparable parcels closely match this plot."
            )

    # Core 2: Estimate-vs-comparable agreement
    ratio_diff: Optional[float] = None
    comparable_agreement_passed = False
    if (
        comp_median is not None
        and float(comp_median) > 0.0
        and math.isfinite(ml_estimate)
        and ml_estimate > 0.0
    ):
        ratio_diff = round(abs((ml_estimate / float(comp_median)) - 1.0), 4)
        comparable_agreement_passed = ratio_diff <= cfg.max_estimate_vs_median_ratio_diff

    if total_comparables > 0 and ratio_diff is not None and not comparable_agreement_passed:
        reasons.append("Model estimate differs noticeably from the comparable median.")

    # Core 3: Comparable dispersion
    comparable_dispersion_passed = False
    if comp_dispersion is not None and math.isfinite(float(comp_dispersion)):
        comparable_dispersion_passed = float(comp_dispersion) <= cfg.max_comparable_dispersion

    if total_comparables > 0 and comp_dispersion is not None and not comparable_dispersion_passed:
        reasons.append("Comparable parcel prices show wide spread for this profile.")

    # Non-core 4: Input inside training range (flag + cap at Medium, never Low alone)
    area_too_low = area_sqft < bounds.area_low
    area_too_high = area_sqft > bounds.area_high
    road_too_low = road_width_ft < bounds.road_low
    road_too_high = road_width_ft > bounds.road_high
    in_training_range = not (area_too_low or area_too_high or road_too_low or road_too_high)
    outside_training_range = not in_training_range

    if area_too_high:
        reasons.append(f"Area is larger than {upper_label}% of training plots.")
    elif area_too_low:
        reasons.append(f"Area is smaller than {upper_label}% of training plots.")
    if road_too_high:
        reasons.append(f"Road width is wider than {upper_label}% of training plots.")
    elif road_too_low:
        reasons.append(f"Road width is narrower than {upper_label}% of training plots.")

    # Non-core 5: Conformal interval width (cap at Medium)
    half_width_val: Optional[float] = (
        round(float(conformal_half_width), 4)
        if conformal_half_width is not None and math.isfinite(float(conformal_half_width))
        else None
    )
    interval_width_passed = (
        half_width_val is not None and half_width_val <= cfg.max_conformal_half_width
    )
    if not interval_width_passed:
        reasons.append("The 80% typical price range is wide relative to the estimate.")

    # Non-core 6: Calibration support (small land-type slice caps level at Medium)
    cal_n_val: Optional[int] = int(calibration_slice_n) if calibration_slice_n is not None else None
    calibration_support_passed = (
        cal_n_val is None or cal_n_val >= cfg.min_calibration_slice_n
    )
    capped_to_medium = not calibration_support_passed
    if capped_to_medium:
        lt_label = land_type if land_type else "this land type"
        reasons.append(f"Calibration slice for {lt_label} plots is small (n={cal_n_val}).")

    # Non-core 7: Pin distance to nearest covered locality centroid (caps at Medium)
    far_from_known = bool(inputs.get("far_from_known_localities", False))
    near_known_locality_passed = not far_from_known
    if far_from_known:
        reasons.append("Point is far from the nearest covered locality centroid.")

    core_signals = (
        comparable_support_passed,
        comparable_agreement_passed,
        comparable_dispersion_passed,
    )
    non_core_signals = (
        in_training_range,
        interval_width_passed,
        calibration_support_passed,
        near_known_locality_passed,
    )
    core_fail_count = sum(1 for passed in core_signals if not passed)

    if core_fail_count >= cfg.low_fail_count_threshold:
        level = "Low"
    elif core_fail_count == 0 and all(non_core_signals):
        level = "High"
    else:
        level = "Medium"

    if level == "High" and not reasons:
        reasons = [
            "Area and road width fall within the training data range.",
            f"{similar_count} comparable synthetic parcels align with this estimate.",
        ]

    signals = {
        "in_training_range": {
            "passed": in_training_range,
            "core": False,
            "outside_training_range": outside_training_range,
            "area_sqft": round(area_sqft, 2),
            "area_bounds": [bounds.area_low, bounds.area_high],
            "road_width_ft": round(road_width_ft, 2),
            "road_width_bounds": [bounds.road_low, bounds.road_high],
        },
        "comparable_support": {
            "passed": comparable_support_passed,
            "core": True,
            "total_comparables": total_comparables,
            "similar_count": similar_count,
            "min_required": cfg.min_similar_comparables,
            "similarity_threshold": cfg.comparable_similarity_threshold,
            "relaxed_land_type": relaxed_land_type,
        },
        "comparable_agreement": {
            "passed": comparable_agreement_passed,
            "core": True,
            "ratio_diff": ratio_diff,
            "max_ratio_diff": cfg.max_estimate_vs_median_ratio_diff,
        },
        "comparable_dispersion": {
            "passed": comparable_dispersion_passed,
            "core": True,
            "dispersion": comp_dispersion,
            "max_dispersion": cfg.max_comparable_dispersion,
        },
        "interval_width": {
            "passed": interval_width_passed,
            "core": False,
            "conformal_half_width": half_width_val,
            "max_half_width": cfg.max_conformal_half_width,
        },
        "calibration_support": {
            "passed": calibration_support_passed,
            "core": False,
            "capped_to_medium": capped_to_medium,
            "land_type": land_type or None,
            "n_calibration": cal_n_val,
            "min_calibration_slice_n": cfg.min_calibration_slice_n,
        },
        "far_from_known_localities": {
            "passed": near_known_locality_passed,
            "core": False,
            "far_from_known_localities": far_from_known,
        },
    }

    return {
        "level": level,
        "outside_training_range": outside_training_range,
        "reasons": reasons[: cfg.max_reasons],
        "signals": signals,
    }
