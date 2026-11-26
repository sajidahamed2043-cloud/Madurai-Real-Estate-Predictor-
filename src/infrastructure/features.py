"""Locality-level infrastructure features for the LightGBM training pipeline.

Features are derived only from the database (localities, projects, locality links)
plus the ``infrastructure`` section of config.yaml. Nothing here reads parcel data
or any price column, so the features cannot leak the training target.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Optional

import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from src.infrastructure.loader import load_infrastructure_config
from src.infrastructure.models import (
    InfrastructureProject,
    Locality,
    ProjectLocalityLink,
    ProjectStatus,
    ProjectType,
)

logger = logging.getLogger("madurai_land_intelligence.infra_features")

LOCALITY_ID_COLUMN = "locality_id"
NEAREST_COMPLETED_COLUMN = "infra_nearest_completed_km"

# Integer count features (one per status bucket plus the total).
COUNT_COLUMNS: tuple[str, ...] = (
    "infra_count_total",
    "infra_count_completed",
    "infra_count_under_construction",
    "infra_count_approved_or_proposed",
    "infra_count_cancelled",
)

# Float impact-weight features.
WEIGHT_COLUMNS: tuple[str, ...] = (
    "infra_weighted_score",
    "infra_type_road_ring_weight",
    "infra_type_it_park_weight",
    "infra_type_transit_weight",
    "infra_type_social_weight",
    "infra_type_policy_weight",
)

INFRA_FEATURE_COLUMNS: list[str] = [
    *COUNT_COLUMNS,
    "infra_weighted_score",
    NEAREST_COMPLETED_COLUMN,
    *WEIGHT_COLUMNS[1:],
]

# Project types summed into each type-weight feature ("other" has no type feature).
_TYPE_GROUPS: dict[str, frozenset[ProjectType]] = {
    "infra_type_road_ring_weight": frozenset({ProjectType.ROAD, ProjectType.RING_ROAD}),
    "infra_type_it_park_weight": frozenset({ProjectType.IT_PARK}),
    "infra_type_transit_weight": frozenset(
        {ProjectType.METRO_OR_RAIL, ProjectType.BUS_TERMINAL}
    ),
    "infra_type_social_weight": frozenset({ProjectType.HOSPITAL, ProjectType.SCHOOL}),
    "infra_type_policy_weight": frozenset({ProjectType.MASTER_PLAN_CHANGE}),
}


def load_nearest_fill_km(config_path: str | Path | None = None) -> float:
    """Read ``infrastructure.infra_nearest_fill_km`` from config.yaml."""
    infra_cfg = load_infrastructure_config(config_path)
    if "infra_nearest_fill_km" not in infra_cfg:
        raise ValueError("Missing 'infrastructure.infra_nearest_fill_km' in config.yaml.")
    fill_km = float(infra_cfg["infra_nearest_fill_km"])
    if fill_km <= 0.0:
        raise ValueError(f"'infra_nearest_fill_km' must be > 0, got {fill_km}.")
    return fill_km


def _load_links(session: Session) -> pd.DataFrame:
    """Load every project-locality link with its project's status and type."""
    stmt = (
        select(
            ProjectLocalityLink.locality_id,
            ProjectLocalityLink.distance_km,
            ProjectLocalityLink.impact_weight,
            InfrastructureProject.status,
            InfrastructureProject.project_type,
        )
        .select_from(ProjectLocalityLink)
        .join(InfrastructureProject, ProjectLocalityLink.project_id == InfrastructureProject.id)
    )
    records = [
        (r.locality_id, r.distance_km, r.impact_weight, r.status, r.project_type)
        for r in session.execute(stmt).all()
    ]
    return pd.DataFrame(
        records,
        columns=["locality_id", "distance_km", "impact_weight", "status", "project_type"],
    )


def build_infrastructure_features(
    session: Session,
    config_path: str | Path | None = None,
) -> pd.DataFrame:
    """Build locality-level infrastructure features, indexed by ``locality_id``.

    The index comes from the localities table, so localities without any links are
    kept with zero counts/weights and ``infra_nearest_completed_km`` set to the
    configured fill value. Cancelled projects are counted in ``infra_count_cancelled``
    but excluded from every weight feature.
    """
    fill_km = load_nearest_fill_km(config_path)
    locality_ids = session.scalars(select(Locality.id).order_by(Locality.id)).all()
    index = pd.Index(locality_ids, name=LOCALITY_ID_COLUMN)
    links = _load_links(session)

    def count(mask: pd.Series) -> pd.Series:
        return links[mask].groupby("locality_id").size().reindex(index, fill_value=0)

    def weight_sum(frame: pd.DataFrame) -> pd.Series:
        return frame.groupby("locality_id")["impact_weight"].sum().reindex(index, fill_value=0.0)

    status = links["status"]
    active = links[status != ProjectStatus.CANCELLED]  # non-cancelled links only
    completed = links[status == ProjectStatus.COMPLETED]

    features = pd.DataFrame(index=index)
    features["infra_count_total"] = count(status.notna())
    features["infra_count_completed"] = count(status == ProjectStatus.COMPLETED)
    features["infra_count_under_construction"] = count(status == ProjectStatus.UNDER_CONSTRUCTION)
    features["infra_count_approved_or_proposed"] = count(
        status.isin([ProjectStatus.APPROVED, ProjectStatus.PROPOSED])
    )
    features["infra_count_cancelled"] = count(status == ProjectStatus.CANCELLED)
    features["infra_weighted_score"] = weight_sum(active)
    features[NEAREST_COMPLETED_COLUMN] = (
        completed.groupby("locality_id")["distance_km"].min().reindex(index, fill_value=fill_km)
    )
    for column, types in _TYPE_GROUPS.items():
        features[column] = weight_sum(active[active["project_type"].isin(types)])

    features = features[INFRA_FEATURE_COLUMNS]
    features[list(COUNT_COLUMNS)] = features[list(COUNT_COLUMNS)].astype("int64")
    float_columns = [c for c in INFRA_FEATURE_COLUMNS if c not in COUNT_COLUMNS]
    features[float_columns] = features[float_columns].astype("float64")
    return features


def merge_infrastructure_features(
    parcels_df: pd.DataFrame,
    infra_df: pd.DataFrame,
    locality_col: str = LOCALITY_ID_COLUMN,
    fill_km: Optional[float] = None,
    config_path: str | Path | None = None,
) -> pd.DataFrame:
    """Left-join infra features onto parcel rows via ``locality_col``.

    Row count and row order are preserved. Parcels whose locality is missing from
    ``infra_df`` get 0 for counts/weights and the config fill value for
    ``infra_nearest_completed_km`` (a warning is logged so id mismatches are visible).
    """
    if locality_col not in parcels_df.columns:
        raise KeyError(f"Parcel DataFrame has no '{locality_col}' column to join on.")
    missing = [c for c in INFRA_FEATURE_COLUMNS if c not in infra_df.columns]
    if missing:
        raise ValueError(f"infra_df is missing feature columns: {missing}")
    overlap = [c for c in INFRA_FEATURE_COLUMNS if c in parcels_df.columns]
    if overlap:
        raise ValueError(f"Parcel DataFrame already contains infra columns: {overlap}")
    if not infra_df.index.is_unique:
        raise ValueError("infra_df index (locality_id) must be unique.")

    fill_value = load_nearest_fill_km(config_path) if fill_km is None else float(fill_km)
    n_rows = len(parcels_df)

    merged = parcels_df.join(infra_df[INFRA_FEATURE_COLUMNS], on=locality_col, how="left")
    assert len(merged) == n_rows, f"Row count changed in merge: {n_rows} -> {len(merged)}"

    unmatched = int(merged[INFRA_FEATURE_COLUMNS].isna().any(axis=1).sum())
    if unmatched:
        logger.warning(
            "%d parcel rows have a %s with no infra features; filling defaults.",
            unmatched,
            locality_col,
        )
    fill_map: dict[str, float] = {col: 0 for col in COUNT_COLUMNS}
    fill_map.update({col: 0.0 for col in WEIGHT_COLUMNS})
    fill_map[NEAREST_COMPLETED_COLUMN] = fill_value
    merged = merged.fillna(value=fill_map)
    merged[list(COUNT_COLUMNS)] = merged[list(COUNT_COLUMNS)].astype("int64")

    assert not merged[INFRA_FEATURE_COLUMNS].isna().any().any(), "NaN remains in infra_ columns"
    assert len(merged) == n_rows, "Row count changed after fill"
    return merged
