"""Pure, vectorized infrastructure proximity and influence feature engine.

Features are computed dynamically as of an arbitrary historical evaluation date (`as_of_date`),
enforcing explicit provenance policies, effective-dated stage transitions, and exponential spatial decay.
"""

from __future__ import annotations

import datetime
import json
import math
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple, Union

import numpy as np
import pandas as pd

from ml.features.config import (
    DEFAULT_DECAY_DISTANCE_M,
    DEFAULT_PROVENANCE_POLICY,
    DEFAULT_STAGE_WEIGHTS,
    EARTH_RADIUS_METRES,
    RADIUS_3KM_METRES,
    RADIUS_5KM_METRES,
    STAGE_PRECEDENCE,
    VALID_PROVENANCE_POLICIES,
    VALID_PROVENANCE_STATUSES,
    VALID_STAGES,
    validate_decay_distance_m,
    validate_provenance_policy,
    validate_stage_weights,
)


def parse_date(date_val: Union[str, datetime.date, datetime.datetime, None]) -> Optional[datetime.date]:
    """Safely parse input to a datetime.date object."""
    if date_val is None or (isinstance(date_val, float) and np.isnan(date_val)):
        return None
    if isinstance(date_val, datetime.date) and not isinstance(date_val, datetime.datetime):
        return date_val
    if isinstance(date_val, datetime.datetime):
        return date_val.date()
    if isinstance(date_val, str):
        date_str = date_val.strip()
        if not date_str:
            return None
        return datetime.date.fromisoformat(date_str)
    raise TypeError(f"Unsupported date format: {type(date_val)} ({date_val})")


def haversine_distance_metres(
    lat1: float, lon1: float, lat2: float, lon2: float
) -> float:
    """Compute Haversine distance in metres with antimeridian wraparound handling."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlam = math.radians(lon2 - lon1)

    # Normalize delta lambda to [-pi, pi] for antimeridian wraparound
    dlam = (dlam + math.pi) % (2.0 * math.pi) - math.pi

    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlam / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_METRES * c


def numpy_haversine_matrix_metres(
    lat1: np.ndarray, lon1: np.ndarray, lat2: np.ndarray, lon2: np.ndarray
) -> np.ndarray:
    """Vectorized Haversine distance matrix in metres between (N, 1) and (1, M) coordinates.

    Handles longitude wraparound seamlessly.
    """
    phi1 = np.radians(lat1)
    phi2 = np.radians(lat2)
    dphi = np.radians(lat2 - lat1)
    dlam = np.radians(lon2 - lon1)

    # Wraparound to [-pi, pi]
    dlam = (dlam + np.pi) % (2.0 * np.pi) - np.pi

    a = np.sin(dphi / 2.0) ** 2 + np.cos(phi1) * np.cos(phi2) * np.sin(dlam / 2.0) ** 2
    c = 2.0 * np.arctan2(np.sqrt(a), np.sqrt(np.maximum(0.0, 1.0 - a)))
    return EARTH_RADIUS_METRES * c


def _resolve_project_stage_and_provenance(
    proj: Dict[str, Any],
    as_of: datetime.date,
    policy: str,
) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    """Resolve project stage as of date under the provenance policy.

    Returns:
        (stage, provenance_status, skip_reason)
        If eligible, skip_reason is None.
    """
    raw_proj_prov = proj.get("provenance_status", "assumed")
    if raw_proj_prov is None:
        return None, None, "missing_provenance_status"
    proj_prov = str(raw_proj_prov).lower()
    if proj_prov not in VALID_PROVENANCE_STATUSES:
        return None, None, "invalid_provenance_status"

    # Project-level provenance check
    if policy == "verified_only" and proj_prov != "verified":
        return None, None, "project_not_verified"
    if policy == "include_unverified" and proj_prov == "assumed":
        return None, None, "project_is_assumed"

    history = proj.get("stage_history")
    if history is None:
        return None, None, "no_known_stage_as_of_date"
    if not isinstance(history, (list, tuple)):
        return None, None, "invalid_stage_history"

    eligible_transitions = []

    for h in history:
        if not isinstance(h, (dict, Mapping)):
            return None, None, "invalid_stage_history_entry"

        eff_date = parse_date(h.get("effective_from"))
        if eff_date is None or eff_date > as_of:
            continue  # Future transition never affects a past query

        raw_stage = h.get("stage")
        if raw_stage is None:
            return None, None, "missing_stage_in_history"
        h_stage = str(raw_stage).lower()
        if h_stage not in VALID_STAGES:
            return None, None, "invalid_stage_in_history"

        raw_prov = h.get("provenance_status", proj_prov)
        if raw_prov is None:
            return None, None, "missing_provenance_status_in_history"
        h_prov = str(raw_prov).lower()
        if h_prov not in VALID_PROVENANCE_STATUSES:
            return None, None, "invalid_provenance_status_in_history"

        if policy == "verified_only" and h_prov != "verified":
            continue
        if policy == "include_unverified" and h_prov == "assumed":
            continue

        eligible_transitions.append((eff_date, h_stage, h_prov))

    if not eligible_transitions:
        # If no eligible stage history exists before as_of_date, stage is unknown
        return None, None, "no_known_stage_as_of_date"

    # Select latest transition effective on or before as_of_date
    # Deterministic tie-breaking on equal effective_from date using STAGE_PRECEDENCE
    latest_eff_date, latest_stage, latest_prov = max(
        eligible_transitions,
        key=lambda t: (t[0], STAGE_PRECEDENCE.get(t[1], 0), t[1]),
    )
    return latest_stage, latest_prov, None


def compute_project_features(
    parcels_df: pd.DataFrame,
    projects: Sequence[Dict[str, Any]] | pd.DataFrame,
    as_of_date: Union[str, datetime.date, datetime.datetime],
    provenance_policy: str = DEFAULT_PROVENANCE_POLICY,
    decay_distance_m: float = DEFAULT_DECAY_DISTANCE_M,
    stage_weights: Optional[Mapping[str, float]] = None,
    corridor_distance_mode: str = "nearest_waypoint",
) -> pd.DataFrame:
    """Compute infrastructure project proximity and exponential influence features for each parcel.

    Provenance Policies
    -------------------
    - 'verified_only' (default): Project and transition records must be verified.
    - 'include_unverified': Verified and unverified records are admitted; assumed records excluded.
    - 'include_assumed': All records admitted (verified, unverified, assumed).

    Corridor Waypoint Validation Policy
    -----------------------------------
    When corridor_distance_mode='nearest_waypoint' and a project defines route_points,
    all waypoints are strictly validated. If any waypoint has missing, malformed, non-finite,
    or out-of-range coordinates, the project is marked with diagnostic skip reason
    'invalid_route_waypoints' and skipped. It is NOT silently converted into a representative point.

    Cancelled Project & Nearest Project Semantics
    ---------------------------------------------
    - 'nearest_project_*': Reports the geometrically closest eligible project in space as of
      as_of_date, regardless of lifecycle stage. Its stage is explicitly reported in
      'nearest_project_stage_as_of_date'. If cancelled, its weight and weighted influence are strictly 0.0.
    - 'nearest_active_project_*': Reports the geometrically closest active (non-cancelled) eligible project.
    - 'project_count_within_3km' and 'project_count_within_5km': Exclude cancelled projects.
    - 'weighted_influence_within_3km' and 'weighted_influence_within_5km': Exclude cancelled influence (weight=0.0).

    Parameters
    ----------
    parcels_df : pd.DataFrame
        DataFrame containing `latitude` and `longitude` columns.
    projects : Sequence[Dict[str, Any]] | pd.DataFrame
        Project definitions with coordinates, route points, and effective-dated stage history.
    as_of_date : str | datetime.date | datetime.datetime
        Evaluation date defining historical project lifecycle stages.
    provenance_policy : str
        One of 'verified_only' (default), 'include_unverified', or 'include_assumed'.
    decay_distance_m : float
        Exponential spatial decay distance in metres (default: 2000.0 m).
    stage_weights : Optional[Mapping[str, float]]
        Custom stage weights dictionary. Defaults to DEFAULT_STAGE_WEIGHTS.
    corridor_distance_mode : str
        'nearest_waypoint' (default) to compute distance to closest route waypoint for linear corridors,
        or 'representative_point' to strictly use project centroid.

    Returns
    -------
    pd.DataFrame
        Enriched feature DataFrame aligned with parcels_df index.
    """
    # 1. Parameter validations
    as_of = parse_date(as_of_date)
    if as_of is None:
        raise ValueError("as_of_date is required and must be a valid date.")

    policy = validate_provenance_policy(provenance_policy)
    decay_m = validate_decay_distance_m(decay_distance_m)
    weights = validate_stage_weights(stage_weights or DEFAULT_STAGE_WEIGHTS)

    n_parcels = len(parcels_df)
    if n_parcels == 0:
        return pd.DataFrame()

    # Validate parcel coordinates
    if "latitude" not in parcels_df.columns or "longitude" not in parcels_df.columns:
        raise ValueError("parcels_df must contain 'latitude' and 'longitude' columns.")

    raw_lat = parcels_df["latitude"].to_numpy(dtype=np.float64)
    raw_lon = parcels_df["longitude"].to_numpy(dtype=np.float64)

    if not np.all(np.isfinite(raw_lat)) or not np.all(np.isfinite(raw_lon)):
        raise ValueError("parcels_df coordinates contain NaN or Infinite values.")

    if np.any(raw_lat < -90.0) or np.any(raw_lat > 90.0):
        raise ValueError("parcels_df latitude values must be bounded within [-90.0, 90.0].")

    if np.any(raw_lon < -180.0) or np.any(raw_lon > 180.0):
        raise ValueError("parcels_df longitude values must be bounded within [-180.0, 180.0].")

    parcels_lat = raw_lat[:, np.newaxis]  # (N, 1)
    parcels_lon = raw_lon[:, np.newaxis]  # (N, 1)

    # 2. Extract and filter projects under the provenance policy and historical date
    project_list: List[Dict[str, Any]] = (
        projects.to_dict(orient="records") if isinstance(projects, pd.DataFrame) else list(projects)
    )

    total_projects = len(project_list)
    eligible_projects: List[Dict[str, Any]] = []
    skipped_reasons: Dict[str, int] = {}

    for proj in project_list:
        # Check usable coordinates
        lat = proj.get("latitude")
        lon = proj.get("longitude")
        if lat is None or lon is None:
            skipped_reasons["missing_coordinates"] = skipped_reasons.get("missing_coordinates", 0) + 1
            continue
        try:
            plat = float(lat)
            plon = float(lon)
            if not (math.isfinite(plat) and math.isfinite(plon) and -90.0 <= plat <= 90.0 and -180.0 <= plon <= 180.0):
                skipped_reasons["invalid_coordinates"] = skipped_reasons.get("invalid_coordinates", 0) + 1
                continue
        except (ValueError, TypeError):
            skipped_reasons["invalid_coordinates"] = skipped_reasons.get("invalid_coordinates", 0) + 1
            continue

        stage, prov_status, skip_reason = _resolve_project_stage_and_provenance(proj, as_of, policy)
        if skip_reason is not None:
            skipped_reasons[skip_reason] = skipped_reasons.get(skip_reason, 0) + 1
            continue

        stage_weight = weights[stage]

        # Route points validation for corridor modelling
        route_pts = proj.get("route_points")
        has_route = False
        valid_route_pts = []

        if route_pts is not None:
            if not isinstance(route_pts, (list, tuple)):
                skipped_reasons["invalid_route_waypoints"] = skipped_reasons.get("invalid_route_waypoints", 0) + 1
                continue
            if len(route_pts) > 0:
                is_route_valid = True
                for pt in route_pts:
                    if not isinstance(pt, (dict, Mapping)):
                        is_route_valid = False
                        break
                    pt_lat = pt.get("latitude")
                    pt_lon = pt.get("longitude")
                    if pt_lat is None or pt_lon is None:
                        is_route_valid = False
                        break
                    try:
                        w_lat = float(pt_lat)
                        w_lon = float(pt_lon)
                        if not (math.isfinite(w_lat) and math.isfinite(w_lon) and -90.0 <= w_lat <= 90.0 and -180.0 <= w_lon <= 180.0):
                            is_route_valid = False
                            break
                    except (ValueError, TypeError):
                        is_route_valid = False
                        break

                if not is_route_valid:
                    # Deterministic policy: malformed corridors are skipped with a structured diagnostic reason.
                    # They are NOT silently converted into representative-point projects.
                    skipped_reasons["invalid_route_waypoints"] = skipped_reasons.get("invalid_route_waypoints", 0) + 1
                    continue

                if corridor_distance_mode == "nearest_waypoint":
                    has_route = True
                    valid_route_pts = list(route_pts)

        eligible_projects.append(
            {
                "id": proj.get("id") or proj.get("name"),
                "name": str(proj.get("name")),
                "project_type": str(proj.get("project_type", "civic")),
                "latitude": plat,
                "longitude": plon,
                "stage": stage,
                "stage_weight": stage_weight,
                "provenance_status": prov_status,
                "location_precision": "corridor_waypoint" if has_route else "representative_point",
                "route_points": valid_route_pts if has_route else [],
                "is_cancelled": (stage == "cancelled"),
            }
        )

    k_eligible = len(eligible_projects)
    skipped_count = total_projects - k_eligible
    skipped_reasons_str = json.dumps(skipped_reasons, sort_keys=True)

    # 3. Handle case where NO eligible projects exist
    if k_eligible == 0:
        empty_res = pd.DataFrame(
            {
                "as_of_date": str(as_of),
                "provenance_policy": policy,
                "nearest_project_distance_m": np.full(n_parcels, np.nan, dtype=np.float64),
                "nearest_project_distance_km": np.full(n_parcels, np.nan, dtype=np.float64),
                "nearest_project_id": [None] * n_parcels,
                "nearest_project_name": [None] * n_parcels,
                "nearest_project_category": [None] * n_parcels,
                "nearest_project_stage_as_of_date": [None] * n_parcels,
                "nearest_project_provenance_status": [None] * n_parcels,
                "nearest_project_location_precision": [None] * n_parcels,
                "nearest_project_stage_weight": np.zeros(n_parcels, dtype=np.float64),
                "nearest_project_weighted_influence": np.zeros(n_parcels, dtype=np.float64),
                "nearest_active_project_id": [None] * n_parcels,
                "nearest_active_project_name": [None] * n_parcels,
                "nearest_active_project_category": [None] * n_parcels,
                "nearest_active_project_stage": [None] * n_parcels,
                "nearest_active_project_distance_m": np.full(n_parcels, np.nan, dtype=np.float64),
                "nearest_active_project_distance_km": np.full(n_parcels, np.nan, dtype=np.float64),
                "nearest_active_project_weighted_influence": np.zeros(n_parcels, dtype=np.float64),
                "project_count_within_3km": np.zeros(n_parcels, dtype=np.int32),
                "project_count_within_5km": np.zeros(n_parcels, dtype=np.int32),
                "weighted_influence_within_3km": np.zeros(n_parcels, dtype=np.float64),
                "weighted_influence_within_5km": np.zeros(n_parcels, dtype=np.float64),
                "eligible_project_count": np.full(n_parcels, 0, dtype=np.int32),
                "skipped_project_count": np.full(n_parcels, skipped_count, dtype=np.int32),
                "skipped_project_reasons": [skipped_reasons_str] * n_parcels,
            },
            index=parcels_df.index,
        )
        return empty_res

    # 4. Compute vectorized distance matrix in metres from each parcel to each eligible project: shape (N, K)
    dist_matrix_m = np.zeros((n_parcels, k_eligible), dtype=np.float64)

    for k, p in enumerate(eligible_projects):
        if p["route_points"]:
            pts_lat = np.array([float(pt["latitude"]) for pt in p["route_points"]], dtype=np.float64)[np.newaxis, :]
            pts_lon = np.array([float(pt["longitude"]) for pt in p["route_points"]], dtype=np.float64)[np.newaxis, :]
            route_dists = numpy_haversine_matrix_metres(parcels_lat, parcels_lon, pts_lat, pts_lon)
            dist_matrix_m[:, k] = np.min(route_dists, axis=1)
        else:
            plat = np.array([[p["latitude"]]], dtype=np.float64)
            plon = np.array([[p["longitude"]]], dtype=np.float64)
            dist_matrix_m[:, k] = numpy_haversine_matrix_metres(parcels_lat, parcels_lon, plat, plon)[:, 0]

    # Stage weights array of shape (1, K)
    stage_weights_arr = np.array([p["stage_weight"] for p in eligible_projects], dtype=np.float64)[np.newaxis, :]
    is_cancelled_arr = np.array([p["is_cancelled"] for p in eligible_projects], dtype=bool)[np.newaxis, :]

    # 5. Deterministic tie-breaking for nearest project: sort by (distance_m, project_id)
    # Generate stable sorting keys for each project
    proj_ids = [str(p["id"]) for p in eligible_projects]
    # For nearest project determination, find argmin with deterministic tie-breaking
    # In vectorized form, add tiny epsilon perturbation based on project index or rank
    # or iterate deterministically across the N parcels:
    nearest_idx = np.zeros(n_parcels, dtype=np.int32)
    for i in range(n_parcels):
        dists_i = dist_matrix_m[i, :]
        # Min distance
        min_d = np.min(dists_i)
        # Find candidates within 1e-4 metres
        cands = np.where(np.abs(dists_i - min_d) < 1e-4)[0]
        if len(cands) == 1:
            nearest_idx[i] = cands[0]
        else:
            # Deterministic tie-break by project stable ID
            cands_sorted = sorted(cands, key=lambda idx: (dists_i[idx], proj_ids[idx]))
            nearest_idx[i] = cands_sorted[0]

    nearest_dist_m = dist_matrix_m[np.arange(n_parcels), nearest_idx]
    nearest_dist_km = nearest_dist_m / 1000.0

    nearest_p = [eligible_projects[idx] for idx in nearest_idx]
    nearest_id = [p["id"] for p in nearest_p]
    nearest_name = [p["name"] for p in nearest_p]
    nearest_cat = [p["project_type"] for p in nearest_p]
    nearest_stage = [p["stage"] for p in nearest_p]
    nearest_prov = [p["provenance_status"] for p in nearest_p]
    nearest_prec = [p["location_precision"] for p in nearest_p]
    nearest_weight = np.array([p["stage_weight"] for p in nearest_p], dtype=np.float64)

    # Nearest project exponential influence: stage_weight * exp(-dist_m / decay_m)
    nearest_weighted_influence = nearest_weight * np.exp(-nearest_dist_m / decay_m)

    # 5b. Nearest active project computation (excluding cancelled projects)
    active_indices = np.where(~is_cancelled_arr[0])[0]
    if len(active_indices) > 0:
        active_dist_matrix = dist_matrix_m[:, active_indices]
        active_projects = [eligible_projects[idx] for idx in active_indices]
        active_proj_ids = [str(p["id"]) for p in active_projects]
        active_nearest_idx = np.zeros(n_parcels, dtype=np.int32)
        for i in range(n_parcels):
            dists_i = active_dist_matrix[i, :]
            min_d = np.min(dists_i)
            cands = np.where(np.abs(dists_i - min_d) < 1e-4)[0]
            if len(cands) == 1:
                active_nearest_idx[i] = cands[0]
            else:
                cands_sorted = sorted(cands, key=lambda idx: (dists_i[idx], active_proj_ids[idx]))
                active_nearest_idx[i] = cands_sorted[0]

        nearest_active_dist_m = active_dist_matrix[np.arange(n_parcels), active_nearest_idx]
        nearest_active_dist_km = nearest_active_dist_m / 1000.0
        nearest_active_p = [active_projects[idx] for idx in active_nearest_idx]
        nearest_active_id = [p["id"] for p in nearest_active_p]
        nearest_active_name = [p["name"] for p in nearest_active_p]
        nearest_active_cat = [p["project_type"] for p in nearest_active_p]
        nearest_active_stage = [p["stage"] for p in nearest_active_p]
        nearest_active_weight = np.array([p["stage_weight"] for p in nearest_active_p], dtype=np.float64)
        nearest_active_influence = nearest_active_weight * np.exp(-nearest_active_dist_m / decay_m)
    else:
        nearest_active_id = [None] * n_parcels
        nearest_active_name = [None] * n_parcels
        nearest_active_cat = [None] * n_parcels
        nearest_active_stage = [None] * n_parcels
        nearest_active_dist_m = np.full(n_parcels, np.nan, dtype=np.float64)
        nearest_active_dist_km = np.full(n_parcels, np.nan, dtype=np.float64)
        nearest_active_influence = np.zeros(n_parcels, dtype=np.float64)

    # 6. Active project counts within 3 km and 5 km (inclusive, excluding cancelled projects)
    # Cancelled projects have weight 0 and are excluded from active counts by default
    active_mask = ~is_cancelled_arr  # (1, K)
    within_3km_active = (dist_matrix_m <= RADIUS_3KM_METRES) & active_mask
    within_5km_active = (dist_matrix_m <= RADIUS_5KM_METRES) & active_mask

    project_count_3km = np.sum(within_3km_active, axis=1).astype(np.int32)
    project_count_5km = np.sum(within_5km_active, axis=1).astype(np.int32)

    # 7. Weighted influence sums: sum over projects of stage_weight * exp(-dist_m / decay_m)
    influence_matrix = stage_weights_arr * np.exp(-dist_matrix_m / decay_m)

    within_3km_all = dist_matrix_m <= RADIUS_3KM_METRES
    within_5km_all = dist_matrix_m <= RADIUS_5KM_METRES

    weighted_influence_3km = np.sum(np.where(within_3km_all, influence_matrix, 0.0), axis=1)
    weighted_influence_5km = np.sum(np.where(within_5km_all, influence_matrix, 0.0), axis=1)

    # Optional corridor-specific legacy distances in km for backward compatibility
    metro_indices = [k for k, p in enumerate(eligible_projects) if p["project_type"] == "metro"]
    ring_road_indices = [k for k, p in enumerate(eligible_projects) if p["project_type"] == "ring_road"]
    it_park_indices = [k for k, p in enumerate(eligible_projects) if p["project_type"] == "it_park"]
    hospital_indices = [k for k, p in enumerate(eligible_projects) if p["project_type"] == "hospital"]

    dist_metro_km = np.min(dist_matrix_m[:, metro_indices], axis=1) / 1000.0 if metro_indices else np.nan
    dist_ring_road_km = np.min(dist_matrix_m[:, ring_road_indices], axis=1) / 1000.0 if ring_road_indices else np.nan
    dist_it_park_km = np.min(dist_matrix_m[:, it_park_indices], axis=1) / 1000.0 if it_park_indices else np.nan
    dist_hospital_km = np.min(dist_matrix_m[:, hospital_indices], axis=1) / 1000.0 if hospital_indices else np.nan

    features_df = pd.DataFrame(
        {
            "as_of_date": str(as_of),
            "provenance_policy": policy,
            "nearest_project_distance_m": np.round(nearest_dist_m, 2),
            "nearest_project_distance_km": np.round(nearest_dist_km, 4),
            "nearest_project_id": nearest_id,
            "nearest_project_name": nearest_name,
            "nearest_project_category": nearest_cat,
            "nearest_project_stage_as_of_date": nearest_stage,
            "nearest_project_provenance_status": nearest_prov,
            "nearest_project_location_precision": nearest_prec,
            "nearest_project_stage_weight": np.round(nearest_weight, 4),
            "nearest_project_weighted_influence": np.round(nearest_weighted_influence, 4),
            "nearest_active_project_id": nearest_active_id,
            "nearest_active_project_name": nearest_active_name,
            "nearest_active_project_category": nearest_active_cat,
            "nearest_active_project_stage": nearest_active_stage,
            "nearest_active_project_distance_m": np.round(nearest_active_dist_m, 2),
            "nearest_active_project_distance_km": np.round(nearest_active_dist_km, 4),
            "nearest_active_project_weighted_influence": np.round(nearest_active_influence, 4),
            "project_count_within_3km": project_count_3km,
            "project_count_within_5km": project_count_5km,
            "weighted_influence_within_3km": np.round(weighted_influence_3km, 4),
            "weighted_influence_within_5km": np.round(weighted_influence_5km, 4),
            "eligible_project_count": np.full(n_parcels, k_eligible, dtype=np.int32),
            "skipped_project_count": np.full(n_parcels, skipped_count, dtype=np.int32),
            "skipped_project_reasons": [skipped_reasons_str] * n_parcels,
            # Legacy fields preserved for backward compatibility
            "dist_nearest_project_km": np.round(nearest_dist_km, 4),
            "dist_nearest_metro_km": np.round(dist_metro_km, 4),
            "dist_nearest_ring_road_km": np.round(dist_ring_road_km, 4),
            "dist_nearest_it_park_km": np.round(dist_it_park_km, 4),
            "dist_nearest_hospital_project_km": np.round(dist_hospital_km, 4),
            "n_projects_within_3km": project_count_3km,
            "n_projects_within_5km": project_count_5km,
            "project_influence_score": np.round(weighted_influence_5km, 4),
        },
        index=parcels_df.index,
    )

    return features_df
