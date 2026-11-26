"""Geospatial distance and linear impact-weight utilities."""

from __future__ import annotations

import math

EARTH_RADIUS_KM: float = 6371.0088


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Return the great-circle distance in kilometres between two WGS-84 points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)

    sin_dphi = math.sin(delta_phi / 2.0)
    sin_dlam = math.sin(delta_lambda / 2.0)

    a = sin_dphi * sin_dphi + math.cos(phi1) * math.cos(phi2) * sin_dlam * sin_dlam
    # Clamp to [0.0, 1.0] to guard against minor floating-point overshoot.
    a = min(1.0, max(0.0, a))
    central_angle = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return EARTH_RADIUS_KM * central_angle


def compute_impact_weight(distance_km: float, max_radius_km: float) -> float:
    """Compute a linear distance-decay weight in [0.0, 1.0].

    Returns 1.0 at 0 km and decreases linearly to 0.0 at max_radius_km (and beyond).
    """
    if max_radius_km <= 0.0:
        raise ValueError(f"max_radius_km must be positive, got {max_radius_km}.")
    if distance_km < 0.0:
        raise ValueError(f"distance_km must be non-negative, got {distance_km}.")
    if distance_km >= max_radius_km:
        return 0.0
    return 1.0 - (distance_km / max_radius_km)
