"""Rule-based infrastructure impact simulator layered over baseline predictions.

Because the synthetic training target does not encode Module 4's ``infra_*``
features, this module applies a transparent, config-driven rule-based uplift on
top of the saved LightGBM baseline estimate and reports both parts separately.
"""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Mapping, Optional

import numpy as np
import pandas as pd
import yaml

from ml.preprocessing.pipeline import ParcelPreprocessor
from ml.training.config import PROJECT_ROOT
from src.infrastructure.geo import compute_impact_weight
from src.infrastructure.loader import load_infrastructure_config
from src.infrastructure.models import ProjectStatus, ProjectType

DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"
ASSUMPTION_NOTE = "Infrastructure uplift is a rule-based assumption, not a model output."
NON_CANCELLED_STATUSES: tuple[ProjectStatus, ...] = tuple(
    status for status in ProjectStatus if status != ProjectStatus.CANCELLED
)


def _validate_finite_float(value: Any, field_name: str) -> float:
    """Ensure a config or input value is a finite real number (excluding bool)."""
    if isinstance(value, bool) or not isinstance(value, (int, float, np.number)):
        raise ValueError(f"{field_name} must be a finite number; got {value!r}.")
    num = float(value)
    if not math.isfinite(num):
        raise ValueError(f"{field_name} must be finite; got {value!r}.")
    return num


def load_simulation_config(config_path: str | Path | None = None) -> dict[str, Any]:
    """Read and validate the ``valuation_simulation`` block from config.yaml."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")

    raw_config = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    sim_cfg = raw_config.get("valuation_simulation")
    if not isinstance(sim_cfg, dict):
        raise ValueError(f"Missing 'valuation_simulation' block in {path}.")

    if "uplift_pct_per_unit_impact" not in sim_cfg:
        raise ValueError(f"Missing 'uplift_pct_per_unit_impact' in {path}.")
    uplift_pct = _validate_finite_float(
        sim_cfg["uplift_pct_per_unit_impact"], "uplift_pct_per_unit_impact"
    )
    if uplift_pct < 0.0:
        raise ValueError(
            f"'uplift_pct_per_unit_impact' must be >= 0, got {uplift_pct}."
        )

    raw_multipliers = sim_cfg.get("status_multipliers")
    if not isinstance(raw_multipliers, dict):
        raise ValueError(f"Missing 'status_multipliers' mapping in {path}.")

    validated_multipliers: dict[str, float] = {}
    for status in NON_CANCELLED_STATUSES:
        if status.value not in raw_multipliers:
            raise ValueError(
                f"Missing status multiplier for '{status.value}' in {path}."
            )
        mult = _validate_finite_float(
            raw_multipliers[status.value], f"status_multipliers[{status.value!r}]"
        )
        if mult < 0.0 or mult > 1.0:
            raise ValueError(
                f"Multiplier for '{status.value}' must be in [0, 1], got {mult}."
            )
        validated_multipliers[status.value] = mult

    return {
        "uplift_pct_per_unit_impact": uplift_pct,
        "status_multipliers": validated_multipliers,
    }


def _validate_project_spec(project_spec: Mapping[str, Any]) -> tuple[ProjectType, ProjectStatus, float]:
    """Validate project_type, status (non-cancelled), and distance_km."""
    if not isinstance(project_spec, Mapping):
        raise ValueError("project_spec must be a mapping with project_type, status, distance_km.")

    raw_type = project_spec.get("project_type")
    try:
        project_type = ProjectType(str(raw_type))
    except ValueError as exc:
        allowed = [t.value for t in ProjectType]
        raise ValueError(
            f"Unknown project_type {raw_type!r}. Must be one of {allowed}."
        ) from exc

    raw_status = project_spec.get("status")
    try:
        status = ProjectStatus(str(raw_status))
    except ValueError as exc:
        allowed = [s.value for s in NON_CANCELLED_STATUSES]
        raise ValueError(
            f"Unknown status {raw_status!r}. Must be one of {allowed}."
        ) from exc

    if status == ProjectStatus.CANCELLED:
        raise ValueError(
            "Cannot simulate a 'cancelled' project: cancelled projects have zero uplift by design."
        )

    if "distance_km" not in project_spec:
        raise ValueError("project_spec must include 'distance_km'.")
    distance_km = _validate_finite_float(project_spec["distance_km"], "distance_km")
    if distance_km < 0.0:
        raise ValueError(f"distance_km must be >= 0, got {distance_km}.")

    return project_type, status, distance_km


def simulate_infra_uplift(
    model: Any,
    preprocessor: ParcelPreprocessor,
    parcels_df: pd.DataFrame,
    locality_id: int,
    project_spec: Mapping[str, Any],
    config_path: Optional[str | Path] = None,
) -> dict[str, Any]:
    """Simulate rule-based infrastructure uplift for parcels in a single locality.

    Does not mutate ``parcels_df``, ``model``, or ``preprocessor``, and performs no
    database or file writes.
    """
    if "locality_id" not in parcels_df.columns:
        raise ValueError("parcels_df must contain a 'locality_id' column.")

    loc_mask = parcels_df["locality_id"] == locality_id
    if not bool(loc_mask.any()):
        raise ValueError(f"Unknown locality_id {locality_id!r}: no matching parcels found.")

    project_type, status, distance_km = _validate_project_spec(project_spec)

    infra_cfg = load_infrastructure_config(config_path)
    radius_km = float(infra_cfg["locality_link_radius_km"])
    sim_cfg = load_simulation_config(config_path)

    impact_weight = compute_impact_weight(distance_km, radius_km)
    status_multiplier = sim_cfg["status_multipliers"][status.value]
    uplift_fraction = (
        (sim_cfg["uplift_pct_per_unit_impact"] / 100.0)
        * impact_weight
        * status_multiplier
    )

    loc_parcels = parcels_df.loc[loc_mask]
    encoded = preprocessor.transform(loc_parcels)
    baseline_prices = np.asarray(model.predict(encoded), dtype=np.float64)
    uplift_amounts = baseline_prices * uplift_fraction
    combined_prices = baseline_prices + uplift_amounts

    per_parcel = pd.DataFrame(
        {
            "parcel_index": loc_parcels.index.to_numpy(),
            "baseline_price": baseline_prices,
            "uplift_amount": uplift_amounts,
            "combined_price": combined_prices,
        }
    )

    return {
        "locality_id": locality_id,
        "project_spec": {
            "project_type": project_type.value,
            "status": status.value,
            "distance_km": distance_km,
        },
        "uplift_fraction": float(uplift_fraction),
        "baseline_mean_price": float(np.mean(baseline_prices)),
        "uplift_mean_amount": float(np.mean(uplift_amounts)),
        "combined_mean_price": float(np.mean(combined_prices)),
        "per_parcel": per_parcel,
        "assumption_note": ASSUMPTION_NOTE,
    }
