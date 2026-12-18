"""Fair-price checker combining LightGBM predictions with Module 5 SHAP explanations."""

from __future__ import annotations

import json
import math
from pathlib import Path
from typing import Any, Mapping, Optional, Tuple, Union

import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
import yaml

from ml.explainability.explain import explain_parcel
from ml.preprocessing.pipeline import ParcelPreprocessor
from ml.training.config import PROJECT_ROOT

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
MIN_TOLERANCE_PCT = 0.0
MAX_TOLERANCE_PCT = 50.0
TOP_EXPLANATION_COUNT = 5

# Human-readable labels for known model features (baseline + Module 4 infra features).
FEATURE_LABELS: dict[str, str] = {
    "locality_name": "locality",
    "zone_type": "urban zone type",
    "land_type": "land use category",
    "latitude": "latitude",
    "longitude": "longitude",
    "area_sqft": "plot area",
    "road_width_ft": "road width",
    "dist_main_road_km": "distance to main road",
    "dist_bus_stand_km": "distance to bus stand",
    "dist_railway_km": "distance to railway station",
    "dist_hospital_km": "distance to hospital",
    "dist_school_km": "distance to school",
    "dist_commercial_hub_km": "distance to commercial hub",
    "dist_city_centre_km": "distance to city centre",
    "nearest_project_name": "nearest infrastructure project",
    "nearest_project_category": "nearest project category",
    "nearest_project_stage_as_of_date": "nearest project stage",
    "nearest_project_location_precision": "nearest project location precision",
    "nearest_project_distance_km": "distance to nearest infrastructure project",
    "nearest_project_stage_weight": "nearest project stage weight",
    "nearest_project_weighted_influence": "nearest project weighted influence",
    "project_count_within_3km": "infrastructure projects within 3 km",
    "project_count_within_5km": "infrastructure projects within 5 km",
    "weighted_influence_within_3km": "project influence within 3 km",
    "weighted_influence_within_5km": "project influence within 5 km",
    "dist_nearest_metro_km": "distance to nearest metro project",
    "dist_nearest_ring_road_km": "distance to nearest ring road",
    "dist_nearest_it_park_km": "distance to nearest IT park",
    "dist_nearest_hospital_project_km": "distance to nearest hospital project",
    "infra_count_total": "total linked infrastructure projects",
    "infra_count_completed": "completed infrastructure projects",
    "infra_count_under_construction": "under-construction infrastructure projects",
    "infra_count_approved_or_proposed": "approved or proposed infrastructure projects",
    "infra_count_cancelled": "cancelled infrastructure projects",
    "infra_weighted_score": "overall infrastructure impact score",
    "infra_nearest_completed_km": "distance to nearest completed infrastructure project",
    "infra_type_road_ring_weight": "road and ring road infrastructure impact",
    "infra_type_it_park_weight": "IT park infrastructure impact",
    "infra_type_transit_weight": "transit infrastructure impact",
    "infra_type_social_weight": "hospital and school infrastructure impact",
    "infra_type_policy_weight": "master plan policy impact",
}


def load_default_tolerance_pct(config_path: str | Path | None = None) -> float:
    """Read ``valuation.fair_price_tolerance_pct`` from config.yaml."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    raw_config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    val_cfg = raw_config.get("valuation")
    if not isinstance(val_cfg, dict) or "fair_price_tolerance_pct" not in val_cfg:
        raise ValueError(f"Missing 'valuation.fair_price_tolerance_pct' in {path}.")

    return _validate_tolerance_pct(val_cfg["fair_price_tolerance_pct"])


def _validate_asking_price(value: Any) -> float:
    """Validate that asking_price_per_sqft is a finite positive number."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        raise ValueError(
            f"asking_price_per_sqft must be a finite positive number; got {value!r}."
        )
    price = float(value)
    if not math.isfinite(price) or price <= 0.0:
        raise ValueError(
            f"asking_price_per_sqft must be a finite positive number; got {value!r}."
        )
    return price


def _validate_tolerance_pct(value: Any) -> float:
    """Validate that tolerance_pct is a finite number in [0, 50]."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        raise ValueError(
            f"tolerance_pct must be a number between {MIN_TOLERANCE_PCT} and "
            f"{MAX_TOLERANCE_PCT}; got {value!r}."
        )
    tol = float(value)
    if not math.isfinite(tol) or tol < MIN_TOLERANCE_PCT or tol > MAX_TOLERANCE_PCT:
        raise ValueError(
            f"tolerance_pct must be between {MIN_TOLERANCE_PCT} and "
            f"{MAX_TOLERANCE_PCT}; got {value!r}."
        )
    return tol


def _validate_single_row(
    parcel_row: Union[pd.DataFrame, pd.Series, Mapping[str, Any]],
) -> None:
    """Ensure parcel_row represents exactly one parcel."""
    if isinstance(parcel_row, pd.DataFrame):
        if len(parcel_row) != 1:
            raise ValueError(
                f"parcel_row must be a single row; got DataFrame with {len(parcel_row)} rows."
            )
        return
    if isinstance(parcel_row, pd.Series):
        if parcel_row.empty:
            raise ValueError("parcel_row Series must not be empty.")
        return
    if isinstance(parcel_row, Mapping):
        if not parcel_row:
            raise ValueError("parcel_row mapping must not be empty.")
        return
    raise ValueError(
        f"parcel_row must be a 1-row DataFrame, Series, or Mapping; got {type(parcel_row).__name__}."
    )


def describe_contribution(feature_name: str, shap_value: float) -> str:
    """Format a SHAP contribution into a plain-English sentence."""
    label = FEATURE_LABELS.get(feature_name, feature_name.replace("_", " ").strip())
    magnitude = abs(float(shap_value))
    if magnitude == 0.0:
        return f"{label} has no effect on the estimate (0 INR per sq ft)"

    direction = "raises" if shap_value > 0 else "lowers"
    amount = f"{magnitude:.0f}" if magnitude >= 1.0 else f"{magnitude:.2f}"
    return f"{label} {direction} the estimate by {amount} INR per sq ft"


TOLERANCE_IGNORED_NOTE = (
    "tolerance_pct is accepted for backward compatibility but ignored; "
    "fair-price bands now use calibrated split conformal intervals."
)


def load_calibration(model_dir: str | Path) -> Optional[dict[str, Any]]:
    """Load ``calibration.json`` from ``model_dir`` if present, else return ``None``."""
    cal_path = Path(model_dir) / "calibration.json"
    if not cal_path.is_file():
        return None
    return json.loads(cal_path.read_text(encoding="utf-8"))


def resolve_conformal_quantiles(
    calibration: Mapping[str, Any],
    land_type: Optional[str] = None,
) -> Tuple[float, float]:
    """Return ``(q_80, q_90)`` relative conformal quantiles for the given calibration payload."""
    method = str(calibration.get("method", "global_relative"))
    quantiles = calibration.get("quantiles") or {}
    if method == "land_type_conditional_relative" and land_type is not None:
        by_lt = quantiles.get("by_land_type") or {}
        if str(land_type) in by_lt:
            grp = by_lt[str(land_type)]
            return float(grp["q_80"]), float(grp["q_90"])
    glob = quantiles.get("global") or {}
    return float(glob["q_80"]), float(glob["q_90"])


def grade_conformal_verdict(
    asking: float,
    interval_80_low: float,
    interval_80_high: float,
    interval_90_low: float,
    interval_90_high: float,
) -> str:
    """Return the 5-level graded fair-price verdict with inclusive 80% and 90% edges."""
    if asking < interval_90_low:
        return "underpriced"
    if asking < interval_80_low:
        return "slightly_underpriced"
    if asking <= interval_80_high:
        return "fair"
    if asking <= interval_90_high:
        return "slightly_overpriced"
    return "overpriced"


def check_fair_price(
    model: lgb.LGBMRegressor,
    preprocessor: ParcelPreprocessor,
    parcel_row: Union[pd.DataFrame, pd.Series, Mapping[str, Any]],
    asking_price_per_sqft: Optional[float] = None,
    tolerance_pct: Optional[float] = None,
    explainer: Optional[shap.TreeExplainer] = None,
    calibration: Optional[Mapping[str, Any]] = None,
    *,
    allow_missing_asking_price: bool = False,
) -> dict[str, Any]:
    """Compare a parcel's asking price against the model estimate with SHAP rationale.

    When ``asking_price_per_sqft`` is ``None``, computes the model estimate, conformal
    intervals, and SHAP explanation (including ``base_value_per_sqft``) while returning
    ``None`` for ``asking_price_per_sqft``, ``price_gap_pct``, and ``verdict``.

    When ``calibration`` is supplied, uses split conformal 80% and 90% relative intervals
    and a 5-level graded verdict (``underpriced``, ``slightly_underpriced``, ``fair``,
    ``slightly_overpriced``, ``overpriced``); ``band_low``/``band_high`` equal the 80%
    interval and ``tolerance_pct`` is accepted but ignored (with a note returned).

    When ``calibration`` is ``None`` (legacy fallback), uses the symmetric
    ``tolerance_pct`` band.
    """
    _validate_single_row(parcel_row)
    if asking_price_per_sqft is None and allow_missing_asking_price:
        asking: Optional[float] = None
    else:
        asking = _validate_asking_price(asking_price_per_sqft)

    shap_result = explain_parcel(
        model=model,
        preprocessor=preprocessor,
        parcel_row=parcel_row,
        explainer=explainer,
    )
    predicted = float(shap_result["predicted_price_per_sqft"])
    base_value = float(shap_result["base_value_per_sqft"])
    if not math.isfinite(predicted) or predicted <= 0.0:
        raise ValueError(f"Model predicted a non-positive price ({predicted!r}); cannot compute gap.")

    price_gap_pct: Optional[float] = (
        round(((asking - predicted) / predicted) * 100.0, 2)
        if asking is not None
        else None
    )
    tolerance_pct_note: Optional[str] = None
    calibration_info: Optional[dict[str, Any]] = None

    if calibration is not None:
        if tolerance_pct is not None:
            _validate_tolerance_pct(tolerance_pct)
            tolerance_pct_note = TOLERANCE_IGNORED_NOTE

        if isinstance(parcel_row, pd.DataFrame):
            land_type = str(parcel_row["land_type"].iloc[0]) if "land_type" in parcel_row.columns else None
        elif isinstance(parcel_row, pd.Series):
            land_type = str(parcel_row["land_type"]) if "land_type" in parcel_row.index else None
        else:
            land_type = str(parcel_row["land_type"]) if "land_type" in parcel_row else None

        q_80, q_90 = resolve_conformal_quantiles(calibration, land_type=land_type)
        interval_80_low = predicted * max(0.0, 1.0 - q_80)
        interval_80_high = predicted * (1.0 + q_80)
        interval_90_low = predicted * max(0.0, 1.0 - q_90)
        interval_90_high = predicted * (1.0 + q_90)

        band_low = interval_80_low
        band_high = interval_80_high
        verdict: Optional[str] = (
            grade_conformal_verdict(
                asking,
                interval_80_low,
                interval_80_high,
                interval_90_low,
                interval_90_high,
            )
            if asking is not None
            else None
        )
        calibration_info = {
            "method": str(calibration["method"]),
            "n_calibration": int(calibration["n_calibration"]),
            "groups": list(calibration["groups"]),
            "q_80": round(q_80, 6),
            "q_90": round(q_90, 6),
        }
    else:
        tol = (
            load_default_tolerance_pct()
            if tolerance_pct is None
            else _validate_tolerance_pct(tolerance_pct)
        )
        band_low = predicted * (1.0 - tol / 100.0)
        band_high = predicted * (1.0 + tol / 100.0)
        interval_80_low = band_low
        interval_80_high = band_high
        interval_90_low = None
        interval_90_high = None

        if asking is None:
            verdict = None
        elif asking < band_low:
            verdict = "underpriced"
        elif asking > band_high:
            verdict = "overpriced"
        else:
            verdict = "fair"

    top_five = shap_result["contributions"][:TOP_EXPLANATION_COUNT]
    explanation = [
        {
            "feature": feature_name,
            "value": feature_value,
            "effect": float(shap_val),
            "sentence": describe_contribution(feature_name, shap_val),
        }
        for feature_name, feature_value, shap_val in top_five
    ]

    return {
        "asking_price_per_sqft": asking,
        "predicted_price_per_sqft": predicted,
        "base_value_per_sqft": base_value,
        "price_gap_pct": price_gap_pct,
        "verdict": verdict,
        "band_low": band_low,
        "band_high": band_high,
        "interval_80_low": interval_80_low,
        "interval_80_high": interval_80_high,
        "interval_90_low": interval_90_low,
        "interval_90_high": interval_90_high,
        "calibration": calibration_info,
        "tolerance_pct_note": tolerance_pct_note,
        "explanation": explanation,
    }
