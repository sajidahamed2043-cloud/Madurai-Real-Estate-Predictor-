"""Infrastructure data layer and parcel-level proximity features."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pandas as pd
from sqlalchemy import select

from .features import (
    INFRA_FEATURE_COLUMNS,
    compute_infra_features,
    haversine_distance_km,
    haversine_km,
)
from .models import (
    PROJECT_STATUS_VALUES,
    PROJECT_TYPE_VALUES,
    InfrastructureProject,
    ProjectStatus,
    ProjectType,
)

if TYPE_CHECKING:
    from sqlalchemy.orm import Session

__all__ = [
    "INFRA_FEATURE_COLUMNS",
    "InfrastructureProject",
    "PROJECT_STATUS_VALUES",
    "PROJECT_TYPE_VALUES",
    "ProjectStatus",
    "ProjectType",
    "build_infra_feature_frame",
    "compute_infra_features",
    "haversine_distance_km",
    "haversine_km",
    "load_seed_projects",
]


def __getattr__(name: str):
    """Lazily expose the loader without importing it during package startup."""
    if name == "load_seed_projects":
        from .loader import load_seed_projects

        return load_seed_projects
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


def build_infra_feature_frame(parcels_df: pd.DataFrame, session: "Session") -> pd.DataFrame:
    """Append infrastructure proximity features to a Module 2 parcel DataFrame.

    The input DataFrame must contain ``latitude`` and ``longitude`` columns.  The
    returned frame preserves the input index and row order (and therefore the
    Module 2 parcel ids), with one row per input parcel.  Existing feature columns
    are replaced if present.  Nothing is written to disk.

    Parameters
    ----------
    parcels_df:
        Module 2 parcel dataset (typically loaded from CSV or the database).
    session:
        SQLAlchemy session used to read curated infrastructure projects.

    Returns
    -------
    pandas.DataFrame
        A copy of ``parcels_df`` with the eight infrastructure feature columns.
    """
    if not isinstance(parcels_df, pd.DataFrame):
        raise TypeError("parcels_df must be a pandas DataFrame.")
    missing = {"latitude", "longitude"} - set(parcels_df.columns)
    if missing:
        raise ValueError(
            f"parcels_df is missing required column(s): {', '.join(sorted(missing))}."
        )

    projects = (
        session.execute(select(InfrastructureProject).order_by(InfrastructureProject.id))
        .scalars()
        .all()
    )

    records = [
        compute_infra_features(float(latitude), float(longitude), projects)
        for latitude, longitude in zip(
            parcels_df["latitude"].to_numpy(),
            parcels_df["longitude"].to_numpy(),
        )
    ]
    feature_df = pd.DataFrame(
        records,
        index=parcels_df.index,
        columns=list(INFRA_FEATURE_COLUMNS),
    )

    result = parcels_df.copy()
    for column in INFRA_FEATURE_COLUMNS:
        result[column] = feature_df[column]
    return result
