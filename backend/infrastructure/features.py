"""Pure-Python infrastructure proximity feature engineering.

Distances are great-circle distances in kilometres.  Projects can be supplied as
SQLAlchemy ``InfrastructureProject`` rows or as plain dictionaries, which keeps
the feature functions easy to unit-test without a database.
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any, Optional

EARTH_RADIUS_KM: float = 6371.0088

INFRA_FEATURE_COLUMNS: tuple[str, ...] = (
    "dist_nearest_ring_road_km",
    "dist_nearest_it_park_km",
    "dist_nearest_metro_or_rail_km",
    "dist_nearest_hospital_km",
    "dist_nearest_school_km",
    "count_infra_projects_3km",
    "count_approved_or_under_construction_5km",
    "nearest_project_expected_completion_year",
)

_TYPE_DISTANCE_FEATURES: dict[str, str] = {
    "ring_road": "dist_nearest_ring_road_km",
    "it_park": "dist_nearest_it_park_km",
    "metro_or_rail": "dist_nearest_metro_or_rail_km",
    "hospital": "dist_nearest_hospital_km",
    "school": "dist_nearest_school_km",
}

_ACTIVE_STATUSES = {"approved", "under_construction"}


def _validate_point(latitude: float, longitude: float) -> tuple[float, float]:
    """Return validated ``(latitude, longitude)`` floats or raise ``ValueError``."""
    try:
        lat = float(latitude)
        lon = float(longitude)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"Invalid coordinates: ({latitude!r}, {longitude!r})") from exc

    if not (math.isfinite(lat) and math.isfinite(lon)):
        raise ValueError(f"Coordinates must be finite, got ({lat}, {lon})")
    if not (-90.0 <= lat <= 90.0):
        raise ValueError(f"Latitude must be between -90 and 90, got {lat}")
    if not (-180.0 <= lon <= 180.0):
        raise ValueError(f"Longitude must be between -180 and 180, got {lon}")
    return lat, lon


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute the great-circle distance in kilometres between two WGS84 points.

    Longitude differences are normalised so the calculation remains correct
    across the antimeridian.
    """
    lat1, lon1 = _validate_point(lat1, lon1)
    lat2, lon2 = _validate_point(lat2, lon2)

    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    delta_phi = math.radians(lat2 - lat1)
    delta_lambda = math.radians(lon2 - lon1)
    # Normalise to [-pi, pi] to handle antimeridian wraparound.
    delta_lambda = (delta_lambda + math.pi) % (2.0 * math.pi) - math.pi

    a = (
        math.sin(delta_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(delta_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


# Friendly alias for callers that prefer an explicit name.
haversine_distance_km = haversine_km


def _field(project: Any, name: str, default: Any = None) -> Any:
    """Read a field from a dictionary-like or ORM-like project object."""
    if isinstance(project, Mapping):
        return project.get(name, default)
    return getattr(project, name, default)


def _enum_value(value: Any) -> str:
    """Normalise an enum member or string to its lowercase string value."""
    raw = getattr(value, "value", value)
    return str(raw).strip().lower()


def compute_infra_features(
    parcel_lat: float,
    parcel_lon: float,
    projects: Sequence[Any],
) -> dict[str, Optional[float | int]]:
    """Compute infrastructure proximity features for a single parcel.

    Parameters
    ----------
    parcel_lat, parcel_lon:
        Parcel coordinates in WGS84 decimal degrees.
    projects:
        Iterable of project ORM rows or mappings.  Each item must expose
        ``project_type``, ``status``, ``latitude``, ``longitude`` and
        ``expected_completion_year`` (the latter may be ``None``).

    Returns
    -------
    dict
        The eight feature values.  Distance values are ``None`` when no project
        of that type exists, and counts are zero when no project qualifies.
    """
    parcel_lat, parcel_lon = _validate_point(parcel_lat, parcel_lon)

    nearest_by_type: dict[str, float] = {}
    nearest_any_year: Any = None
    nearest_any_key: Optional[tuple[float, str]] = None
    count_within_3km = 0
    count_active_within_5km = 0

    for project in projects:
        try:
            project_lat, project_lon = _validate_point(
                _field(project, "latitude"),
                _field(project, "longitude"),
            )
            distance = haversine_km(parcel_lat, parcel_lon, project_lat, project_lon)
        except (TypeError, ValueError):
            # Skip malformed project rows rather than corrupting parcel features.
            continue

        project_type = _enum_value(_field(project, "project_type", ""))
        if project_type in _TYPE_DISTANCE_FEATURES:
            current = nearest_by_type.get(project_type)
            if current is None or distance < current:
                nearest_by_type[project_type] = distance

        if distance <= 3.0:
            count_within_3km += 1
        if distance <= 5.0 and _enum_value(_field(project, "status", "")) in _ACTIVE_STATUSES:
            count_active_within_5km += 1

        project_name = str(_field(project, "name", "") or "")
        nearest_key = (distance, project_name)
        if nearest_any_key is None or nearest_key < nearest_any_key:
            nearest_any_key = nearest_key
            nearest_any_year = _field(project, "expected_completion_year")

    features: dict[str, Optional[float | int]] = {
        feature_name: nearest_by_type.get(project_type)
        for project_type, feature_name in _TYPE_DISTANCE_FEATURES.items()
    }
    features["count_infra_projects_3km"] = count_within_3km
    features["count_approved_or_under_construction_5km"] = count_active_within_5km
    features["nearest_project_expected_completion_year"] = _coerce_year(nearest_any_year)
    return features


def _coerce_year(value: Any) -> Optional[int]:
    """Convert an optional expected-completion year to ``int`` safely."""
    if value is None or value == "":
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        return None
