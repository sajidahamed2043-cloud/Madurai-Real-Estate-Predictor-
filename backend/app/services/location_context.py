"""Location-derived valuation context builder using the exact training reference sets.

Computes for any Madurai locality centroid:
- 7 amenity/hub distances via ``min_haversine_km`` over ``ml/data_generation/constants.py``
- 15 infrastructure-project proximity features via ``ml/features/project_proximity.py``
  using the same ``as_of_date="2026-10-01"`` and ``provenance_policy="include_assumed"``
  that generated ``data/processed/parcels_with_projects.csv``
- Nearest named reference landmarks (parallel names from ``landmark_names.py``)
- Per-locality ``land_type`` shares, allowed/default land types, and typical area / road width
"""

from __future__ import annotations

from typing import Any

import pandas as pd

from app.services.landmark_names import (
    BUS_STAND_NAMED,
    CITY_CENTRE_NAMED,
    COMMERCIAL_HUB_NAMED,
    HOSPITAL_NAMED,
    MAIN_ROAD_NAMED,
    RAILWAY_NAMED,
    SCHOOL_NAMED,
    NamedLandmark,
)
from ml.data_generation.constants import (
    BUS_STAND_POINTS,
    CITY_CENTRE_POINT,
    COMMERCIAL_HUB_POINTS,
    HOSPITAL_POINTS,
    MAIN_ROAD_NODES,
    RAILWAY_POINTS,
    SCHOOL_POINTS,
)
from ml.data_generation.generate_parcels import haversine_km, min_haversine_km
from ml.data_generation.localities import MADURAI_LOCALITIES, derive_urban_rural
from ml.data_generation.projects import MADURAI_INFRASTRUCTURE_PROJECTS
from ml.features.config import DEFAULT_DECAY_DISTANCE_M
from ml.features.project_proximity import compute_project_features

# Exact dataset-build parameters from ml/data_generation/add_project_features.py
DATASET_AS_OF_DATE: str = "2026-10-01"
DATASET_PROVENANCE_POLICY: str = "include_assumed"
LANDMARK_REFERENCE_NOTE: str = (
    "Landmark coordinates are approximate reference points used during model training, "
    "not survey-grade parcel distances."
)
CANONICAL_LAND_TYPES: tuple[str, ...] = ("residential", "commercial", "agricultural")

_CENTROID_BY_NAME: dict[str, tuple[float, float]] = {
    str(loc["name"]): (float(loc["latitude"]), float(loc["longitude"]))
    for loc in MADURAI_LOCALITIES
}

_INFRA_CATEGORICAL_COLS: tuple[str, ...] = (
    "nearest_project_name",
    "nearest_project_category",
    "nearest_project_stage_as_of_date",
    "nearest_project_location_precision",
)
_INFRA_INT_COLS: tuple[str, ...] = (
    "project_count_within_3km",
    "project_count_within_5km",
)
_INFRA_FLOAT_COLS: tuple[str, ...] = (
    "nearest_project_distance_km",
    "nearest_project_stage_weight",
    "nearest_project_weighted_influence",
    "weighted_influence_within_3km",
    "weighted_influence_within_5km",
    "dist_nearest_metro_km",
    "dist_nearest_ring_road_km",
    "dist_nearest_it_park_km",
    "dist_nearest_hospital_project_km",
)


def _nearest_named(
    lat: float,
    lon: float,
    named_landmarks: tuple[NamedLandmark, ...],
) -> tuple[str, float]:
    best = min(
        named_landmarks,
        key=lambda lm: haversine_km(lat, lon, lm.latitude, lm.longitude),
    )
    dist = round(haversine_km(lat, lon, best.latitude, best.longitude), 4)
    return best.name, dist


def derive_coordinate_features(
    lat: float,
    lon: float,
) -> tuple[dict[str, Any], dict[str, dict[str, Any]]]:
    """Compute the exact 7 landmark distances, nearest named landmarks, and 15 project snapshot features for (lat, lon)."""
    # 1. Exact 7 training distances via min_haversine_km over constants.py reference sets
    dist_main_road_km = round(min_haversine_km(lat, lon, MAIN_ROAD_NODES), 4)
    dist_bus_stand_km = round(min_haversine_km(lat, lon, BUS_STAND_POINTS), 4)
    dist_railway_km = round(min_haversine_km(lat, lon, RAILWAY_POINTS), 4)
    dist_hospital_km = round(min_haversine_km(lat, lon, HOSPITAL_POINTS), 4)
    dist_school_km = round(min_haversine_km(lat, lon, SCHOOL_POINTS), 4)
    dist_commercial_hub_km = round(min_haversine_km(lat, lon, COMMERCIAL_HUB_POINTS), 4)
    dist_city_centre_km = round(
        haversine_km(lat, lon, CITY_CENTRE_POINT[0], CITY_CENTRE_POINT[1]), 4
    )

    # 2. Nearest named landmarks (parallel mapping; main-road entries labeled 'major junction')
    main_road_name, _ = _nearest_named(lat, lon, MAIN_ROAD_NAMED)
    bus_stand_name, _ = _nearest_named(lat, lon, BUS_STAND_NAMED)
    railway_name, _ = _nearest_named(lat, lon, RAILWAY_NAMED)
    hospital_name, _ = _nearest_named(lat, lon, HOSPITAL_NAMED)
    school_name, _ = _nearest_named(lat, lon, SCHOOL_NAMED)
    commercial_hub_name, _ = _nearest_named(lat, lon, COMMERCIAL_HUB_NAMED)
    city_centre_name, _ = _nearest_named(lat, lon, CITY_CENTRE_NAMED)

    nearest_landmarks = {
        "main_road": {"name": main_road_name, "distance_km": round(dist_main_road_km, 2)},
        "bus_stand": {"name": bus_stand_name, "distance_km": round(dist_bus_stand_km, 2)},
        "railway": {"name": railway_name, "distance_km": round(dist_railway_km, 2)},
        "hospital": {"name": hospital_name, "distance_km": round(dist_hospital_km, 2)},
        "school": {"name": school_name, "distance_km": round(dist_school_km, 2)},
        "commercial_hub": {
            "name": commercial_hub_name,
            "distance_km": round(dist_commercial_hub_km, 2),
        },
        "city_centre": {"name": city_centre_name, "distance_km": round(dist_city_centre_km, 2)},
    }

    # 3. Exact 15 infrastructure-project features via compute_project_features()
    one_row_df = pd.DataFrame([{"latitude": lat, "longitude": lon}])
    proj_df = compute_project_features(
        parcels_df=one_row_df,
        projects=MADURAI_INFRASTRUCTURE_PROJECTS,
        as_of_date=DATASET_AS_OF_DATE,
        provenance_policy=DATASET_PROVENANCE_POLICY,
        decay_distance_m=DEFAULT_DECAY_DISTANCE_M,
    )
    proj_row = proj_df.iloc[0]

    coord_features: dict[str, Any] = {
        "latitude": lat,
        "longitude": lon,
        "dist_main_road_km": dist_main_road_km,
        "dist_bus_stand_km": dist_bus_stand_km,
        "dist_railway_km": dist_railway_km,
        "dist_hospital_km": dist_hospital_km,
        "dist_school_km": dist_school_km,
        "dist_commercial_hub_km": dist_commercial_hub_km,
        "dist_city_centre_km": dist_city_centre_km,
    }
    for col in _INFRA_CATEGORICAL_COLS:
        coord_features[col] = str(proj_row[col])
    for col in _INFRA_INT_COLS:
        coord_features[col] = int(proj_row[col])
    for col in _INFRA_FLOAT_COLS:
        coord_features[col] = round(float(proj_row[col]), 4)

    return coord_features, nearest_landmarks


def build_locality_context(locality_id: int, parcels_df: pd.DataFrame) -> dict[str, Any]:
    """Compute auto-derived valuation features and reference context for ``locality_id``.

    Raises:
        KeyError: If ``locality_id`` is not found in ``parcels_df``.
    """
    loc_df = parcels_df.loc[parcels_df["locality_id"] == locality_id]
    if loc_df.empty:
        raise KeyError(f"Locality #{locality_id} not found.")

    locality_name = str(loc_df["locality_name"].iloc[0])
    zone_type = str(loc_df["zone_type"].iloc[0])
    urban_rural = derive_urban_rural(zone_type)

    if locality_name in _CENTROID_BY_NAME:
        lat, lon = _CENTROID_BY_NAME[locality_name]
    else:
        lat = round(float(loc_df["latitude"].mean()), 6)
        lon = round(float(loc_df["longitude"].mean()), 6)

    coord_features, nearest_landmarks = derive_coordinate_features(lat, lon)
    model_features: dict[str, Any] = {
        "locality_name": locality_name,
        "zone_type": zone_type,
        **coord_features,
    }

    # 4. Land type shares & typical parcel stats from parcels_df
    counts = loc_df["land_type"].value_counts(normalize=True)
    land_type_shares: dict[str, float] = {
        lt: round(float(counts.get(lt, 0.0)), 4) for lt in CANONICAL_LAND_TYPES
    }
    allowed_land_types = [lt for lt in CANONICAL_LAND_TYPES if land_type_shares[lt] > 0.0]
    default_land_type = max(CANONICAL_LAND_TYPES, key=lambda lt: land_type_shares[lt])

    typical_area_sqft = round(float(loc_df["area_sqft"].median()), 1)
    typical_road_width_ft = round(float(loc_df["road_width_ft"].median()), 1)

    return {
        "locality_id": int(locality_id),
        "locality_name": locality_name,
        "zone_type": zone_type,
        "urban_rural": urban_rural,
        "as_of_date": DATASET_AS_OF_DATE,
        "model_features": model_features,
        "nearest_landmarks": nearest_landmarks,
        "land_type_shares": land_type_shares,
        "allowed_land_types": allowed_land_types,
        "default_land_type": default_land_type,
        "typical_area_sqft": typical_area_sqft,
        "typical_road_width_ft": typical_road_width_ft,
        "note": LANDMARK_REFERENCE_NOTE,
    }
