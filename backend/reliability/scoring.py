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
    """Evaluate 5 rule-based reliability signals and return level, reasons, and signals.

    Required keys in ``inputs``:
      - ``area_sqft``: float
      - ``road_width_ft`` (or ``road_width``): float
      - ``land_type``: str
      - ``ml_estimate``: float
      - ``training_bounds``: ``TrainingRangeBounds`` or dict with area_low/area_high/road_low/road_high
      - ``comparables``: output dict from ``find_comparables``
      - ``conformal_half_width``: float | None (relative half-width q_80 for chosen band)
      - ``calibration_slice_n``: int | None (held-out calibration count for land_type)

    Level rules (all thresholds from config.yaml):
      - High: all 5 signals pass.
      - Low: input is outside training range OR >= ``low_fail_count_threshold`` core signals fail.
      - Medium: otherwise (including when small calibration slice caps High -> Medium).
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

    # 1. Input inside training range
    area_too_low = area_sqft < bounds.area_low
    area_too_high = area_sqft > bounds.area_high
    road_too_low = road_width_ft < bounds.road_low
    road_too_high = road_width_ft > bounds.road_high
    in_training_range = not (area_too_low or area_too_high or road_too_low or road_too_high)

    if area_too_high:
        reasons.append(f"Area is larger than {upper_label}% of training plots.")
    elif area_too_low:
        reasons.append(f"Area is smaller than {upper_label}% of training plots.")
    if road_too_high:
        reasons.append(f"Road width is wider than {upper_label}% of training plots.")
    elif road_too_low:
        reasons.append(f"Road width is narrower than {upper_label}% of training plots.")

    # 2. Comparable support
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

    # 3. Comparable agreement
    ratio_diff: Optional[float] = None
    ratio_ok = False
    dispersion_ok = False
    if (
        comp_median is not None
        and float(comp_median) > 0.0
        and math.isfinite(ml_estimate)
        and ml_estimate > 0.0
    ):
        ratio_diff = round(abs((ml_estimate / float(comp_median)) - 1.0), 4)
        ratio_ok = ratio_diff <= cfg.max_estimate_vs_median_ratio_diff

    if comp_dispersion is not None and math.isfinite(float(comp_dispersion)):
        dispersion_ok = float(comp_dispersion) <= cfg.max_comparable_dispersion

    comparable_agreement_passed = ratio_ok and dispersion_ok
    if total_comparables > 0:
        if ratio_diff is not None and not ratio_ok:
            reasons.append("Model estimate differs noticeably from the comparable median.")
        if comp_dispersion is not None and not dispersion_ok:
            reasons.append("Comparable parcel prices show wide spread for this profile.")

    # 4. Conformal interval width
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

    # 5. Calibration support (small land-type slice caps level at Medium)
    cal_n_val: Optional[int] = int(calibration_slice_n) if calibration_slice_n is not None else None
    calibration_support_passed = (
        cal_n_val is None or cal_n_val >= cfg.min_calibration_slice_n
    )
    capped_to_medium = not calibration_support_passed
    if capped_to_medium:
        lt_label = land_type if land_type else "this land type"
        reasons.append(f"Calibration slice for {lt_label} plots is small (n={cal_n_val}).")

    core_signals = (
        in_training_range,
        comparable_support_passed,
        comparable_agreement_passed,
        interval_width_passed,
    )
    core_fail_count = sum(1 for passed in core_signals if not passed)

    if (not in_training_range) or (core_fail_count >= cfg.low_fail_count_threshold):
        level = "Low"
    elif core_fail_count == 0 and calibration_support_passed:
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
            "area_sqft": round(area_sqft, 2),
            "area_bounds": [bounds.area_low, bounds.area_high],
            "road_width_ft": round(road_width_ft, 2),
            "road_width_bounds": [bounds.road_low, bounds.road_high],
        },
        "comparable_support": {
            "passed": comparable_support_passed,
            "total_comparables": total_comparables,
            "similar_count": similar_count,
            "min_required": cfg.min_similar_comparables,
            "similarity_threshold": cfg.comparable_similarity_threshold,
            "relaxed_land_type": relaxed_land_type,
        },
        "comparable_agreement": {
            "passed": comparable_agreement_passed,
            "ratio_diff": ratio_diff,
            "max_ratio_diff": cfg.max_estimate_vs_median_ratio_diff,
            "dispersion": comp_dispersion,
            "max_dispersion": cfg.max_comparable_dispersion,
        },
        "interval_width": {
            "passed": interval_width_passed,
            "conformal_half_width": half_width_val,
            "max_half_width": cfg.max_conformal_half_width,
        },
        "calibration_support": {
            "passed": calibration_support_passed,
            "capped_to_medium": capped_to_medium,
            "land_type": land_type or None,
            "n_calibration": cal_n_val,
            "min_calibration_slice_n": cfg.min_calibration_slice_n,
        },
    }

    return {
        "level": level,
        "reasons": reasons[: cfg.max_reasons],
        "signals": signals,
    }
