"""Fair-price checker combining LightGBM predictions with Module 5 SHAP explanations."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping, Optional, Union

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


def check_fair_price(
    model: lgb.LGBMRegressor,
    preprocessor: ParcelPreprocessor,
    parcel_row: Union[pd.DataFrame, pd.Series, Mapping[str, Any]],
    asking_price_per_sqft: float,
    tolerance_pct: Optional[float] = None,
    explainer: Optional[shap.TreeExplainer] = None,
) -> dict[str, Any]:
    """Compare a parcel's asking price against the model estimate with SHAP rationale.

    Uses an inclusive symmetric band ``[predicted * (1 - tol/100), predicted * (1 + tol/100)]``.
    Values below ``band_low`` are ``"underpriced"``, above ``band_high`` are
    ``"overpriced"``, and inside (including edges) are ``"fair"``.
    """
    _validate_single_row(parcel_row)
    asking = _validate_asking_price(asking_price_per_sqft)
    tol = (
        load_default_tolerance_pct()
        if tolerance_pct is None
        else _validate_tolerance_pct(tolerance_pct)
    )

    shap_result = explain_parcel(
        model=model,
        preprocessor=preprocessor,
        parcel_row=parcel_row,
        explainer=explainer,
    )
    predicted = float(shap_result["predicted_price_per_sqft"])
    if not math.isfinite(predicted) or predicted <= 0.0:
        raise ValueError(f"Model predicted a non-positive price ({predicted!r}); cannot compute gap.")

    band_low = predicted * (1.0 - tol / 100.0)
    band_high = predicted * (1.0 + tol / 100.0)
    price_gap_pct = round(((asking - predicted) / predicted) * 100.0, 2)

    if asking < band_low:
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
        "price_gap_pct": price_gap_pct,
        "verdict": verdict,
        "band_low": band_low,
        "band_high": band_high,
        "explanation": explanation,
    }
