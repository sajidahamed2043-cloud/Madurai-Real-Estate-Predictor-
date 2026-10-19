"""Configuration and domain constants for infrastructure project proximity features.

Defines the agreed stage vocabulary, feature weights, provenance policies,
and spatial decay parameters.
"""

from __future__ import annotations

import math
from typing import Dict, Mapping

# ---------------------------------------------------------------------------
# Stage Vocabulary & Assumed Feature Weights
# ---------------------------------------------------------------------------
# These values are ASSUMED engineering feature weights for ML representations,
# NOT empirically measured land price capitalization multipliers.
VALID_STAGES = (
    "proposed",
    "approved",
    "under_construction",
    "completed",
    "on_hold",
    "cancelled",
)

DEFAULT_STAGE_WEIGHTS: Dict[str, float] = {
    "proposed": 0.20,
    "approved": 0.40,
    "under_construction": 0.70,
    "completed": 1.00,
    "on_hold": 0.10,
    "cancelled": 0.00,
}

# Deterministic lifecycle stage progression rank for resolving same-date conflicts
STAGE_PRECEDENCE: Dict[str, int] = {
    "proposed": 1,
    "approved": 2,
    "under_construction": 3,
    "completed": 4,
    "on_hold": 2,
    "cancelled": 0,
}

# ---------------------------------------------------------------------------
# Provenance Policies
# ---------------------------------------------------------------------------
# verified_only: Both project and applicable stage-history records must be verified.
# include_unverified: Verified and unverified records are eligible; assumed records excluded.
# include_assumed: All provenance classes are eligible (synthetic/assumed benchmarks).
VALID_PROVENANCE_POLICIES = (
    "verified_only",
    "include_unverified",
    "include_assumed",
)

DEFAULT_PROVENANCE_POLICY = "verified_only"

VALID_PROVENANCE_STATUSES = (
    "verified",
    "unverified",
    "assumed",
)

# ---------------------------------------------------------------------------
# Spatial Constants & Defaults
# ---------------------------------------------------------------------------
# Earth radius in metres (WGS84 spherical approximation)
EARTH_RADIUS_METRES: float = 6371008.8

# Spatial exponential decay default (in metres)
DEFAULT_DECAY_DISTANCE_M: float = 2000.0

# Standard proximity boundary cutoffs (in metres, inclusive)
RADIUS_3KM_METRES: float = 3000.0
RADIUS_5KM_METRES: float = 5000.0


def validate_stage_weights(weights: Mapping[str, float]) -> Dict[str, float]:
    """Validate that every supported stage has a finite weight bounded in [0.0, 1.0]."""
    validated: Dict[str, float] = {}
    for stage in VALID_STAGES:
        if stage not in weights:
            raise ValueError(f"Missing required stage weight for: '{stage}'")
        weight = float(weights[stage])
        if not math.isfinite(weight):
            raise ValueError(f"Stage weight for '{stage}' must be finite, got: {weight}")
        if not (0.0 <= weight <= 1.0):
            raise ValueError(f"Stage weight for '{stage}' must be in [0.0, 1.0], got: {weight}")
        validated[stage] = weight

    # Cancelled must strictly have zero weight
    if validated["cancelled"] != 0.0:
        raise ValueError(f"Stage weight for 'cancelled' must be 0.0, got: {validated['cancelled']}")

    return validated


def validate_decay_distance_m(decay_m: float) -> float:
    """Validate that spatial exponential decay parameter is strictly positive and finite."""
    if not isinstance(decay_m, (int, float)):
        raise TypeError(f"decay_distance_m must be a number, got {type(decay_m)}")
    val = float(decay_m)
    if not math.isfinite(val) or val <= 0.0:
        raise ValueError(f"decay_distance_m must be finite and > 0, got: {decay_m}")
    return val


def validate_provenance_policy(policy: str) -> str:
    """Validate policy string."""
    if policy not in VALID_PROVENANCE_POLICIES:
        raise ValueError(
            f"Invalid provenance_policy: '{policy}'. Must be one of {VALID_PROVENANCE_POLICIES}"
        )
    return policy


def validate_provenance_status(status: str) -> str:
    """Validate provenance status string."""
    val = str(status).lower()
    if val not in VALID_PROVENANCE_STATUSES:
        raise ValueError(
            f"Invalid provenance_status: '{status}'. Must be one of {VALID_PROVENANCE_STATUSES}"
        )
    return val

