"""Configuration and schema definitions for Module 4 LightGBM baseline modeling.

Explicitly defines the target variable, approved feature columns, excluded columns
with leak-prevention rationales, and default model hyperparameters.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional

import yaml

# Default filesystem locations
PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DATA_PATH = PROJECT_ROOT / "data" / "processed" / "parcels_with_projects.csv"
TRAINING_PROCESSED_DATA_PATH = DEFAULT_DATA_PATH
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "models_store" / "baseline_lightgbm"
NO_LOCALITY_OUTPUT_DIR = PROJECT_ROOT / "models_store" / "lightgbm_no_locality"
MODEL_DIR = DEFAULT_OUTPUT_DIR
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"

VALID_MODEL_VARIANTS = ("full", "no_locality")
MODEL_VARIANT_DIRS: Dict[str, Path] = {
    "full": DEFAULT_OUTPUT_DIR,
    "no_locality": NO_LOCALITY_OUTPUT_DIR,
}

# Target variable definition
TARGET_COLUMN = "price_per_sqft"
TARGET_UNIT = "INR_per_sqft"
MIN_VALID_PRICE = 250.0  # Synthetic lower bound constraint from Module 2
MIN_PRICE_PER_SQFT = MIN_VALID_PRICE

# Train / Test split parameters
DEFAULT_TEST_SIZE = 0.20
DEFAULT_RANDOM_SEED = 42

# Explicit column exclusions with audit rationales
EXCLUDED_COLUMNS_WITH_REASONS: Dict[str, str] = {
    "price_per_sqft": "Target variable (cannot be used to predict itself).",
    "guideline_value_per_sqft": (
        "Direct mathematical target leakage: in synthetic generation, guideline_value_per_sqft "
        "was generated directly from price_per_sqft * random_ratio [0.40, 0.70]. Using it would "
        "trivially invert the synthetic formula rather than learning spatial and economic drivers."
    ),
    "locality_id": (
        "Arbitrary integer surrogate identifier (1-18). Excluded to prevent ordinal numeric "
        "misinterpretation; locality_name is included as a proper categorical feature."
    ),
    "is_synthetic": "Constant boolean flag (True) across all records (zero variance).",
    "as_of_date": "Constant historical feature evaluation date metadata (zero variance).",
    "provenance_policy": "Constant provenance configuration metadata (zero variance).",
    "eligible_project_count": "Constant diagnostic metadata count (zero variance).",
    "skipped_project_count": "Constant diagnostic metadata count (zero variance).",
    "skipped_project_reasons": "Constant diagnostic metadata string (zero variance).",
    "nearest_project_provenance_status": "Constant provenance status ('assumed') across all records (zero variance).",
    "nearest_project_id": "Exact string duplicate of nearest_project_name.",
    "nearest_project_distance_m": "Exact linear scale duplicate of nearest_project_distance_km (1000x multiplier).",
    "dist_nearest_project_km": "Legacy duplicate of nearest_project_distance_km.",
    "n_projects_within_3km": "Legacy duplicate of project_count_within_3km.",
    "n_projects_within_5km": "Legacy duplicate of project_count_within_5km.",
    "project_influence_score": "Legacy duplicate of weighted_influence_within_5km.",
}

# Approved Categorical Predictors
CATEGORICAL_FEATURES: List[str] = [
    "locality_name",
    "zone_type",
    "land_type",
    "nearest_project_name",
    "nearest_project_category",
    "nearest_project_stage_as_of_date",
    "nearest_project_location_precision",
]

# Approved Numeric Predictors
NUMERIC_FEATURES: List[str] = [
    "latitude",
    "longitude",
    "area_sqft",
    "road_width_ft",
    "dist_main_road_km",
    "dist_bus_stand_km",
    "dist_railway_km",
    "dist_hospital_km",
    "dist_school_km",
    "dist_commercial_hub_km",
    "dist_city_centre_km",
    "nearest_project_distance_km",
    "nearest_project_stage_weight",
    "nearest_project_weighted_influence",
    "project_count_within_3km",
    "project_count_within_5km",
    "weighted_influence_within_3km",
    "weighted_influence_within_5km",
    "dist_nearest_metro_km",
    "dist_nearest_ring_road_km",
    "dist_nearest_it_park_km",
    "dist_nearest_hospital_project_km",
]

CATEGORICAL_FEATURES_NO_LOCALITY: List[str] = [
    c for c in CATEGORICAL_FEATURES if c != "locality_name"
]

ALL_FEATURE_COLUMNS: List[str] = CATEGORICAL_FEATURES + NUMERIC_FEATURES
ALL_FEATURE_COLUMNS_NO_LOCALITY: List[str] = CATEGORICAL_FEATURES_NO_LOCALITY + NUMERIC_FEATURES


def load_model_variant(config_path: Optional[Path | str] = None) -> str:
    """Read and validate ``model.variant`` ('full' | 'no_locality') from config.yaml."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.is_file():
        return "full"
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    model_cfg = raw.get("model")
    if not isinstance(model_cfg, dict) or "variant" not in model_cfg:
        return "full"
    variant = str(model_cfg["variant"]).strip()
    if variant not in VALID_MODEL_VARIANTS:
        raise ValueError(
            f"Invalid model.variant={variant!r} in {path}. Must be one of {VALID_MODEL_VARIANTS}."
        )
    return variant


def resolve_model_dir(
    variant: Optional[str] = None,
    config_path: Optional[Path | str] = None,
) -> Path:
    """Resolve the models_store directory for the requested or configured model variant."""
    chosen = variant if variant is not None else load_model_variant(config_path)
    if chosen not in MODEL_VARIANT_DIRS:
        raise ValueError(
            f"Invalid model variant={chosen!r}. Must be one of {VALID_MODEL_VARIANTS}."
        )
    return MODEL_VARIANT_DIRS[chosen]

# Default LightGBM Regressor Hyperparameters
LIGHTGBM_PARAMS: Dict[str, Any] = {
    "objective": "regression",
    "metric": "rmse",
    "n_estimators": 100,
    "learning_rate": 0.05,
    "num_leaves": 31,
    "subsample": 0.8,
    "colsample_bytree": 0.8,
    "random_state": DEFAULT_RANDOM_SEED,
    "verbose": -1,
    "n_jobs": -1,
}
