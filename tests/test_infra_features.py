"""Tests for infrastructure features and their merge into parcel data."""

from __future__ import annotations

import inspect
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for path in (ROOT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402
from src.infrastructure import features as features_module  # noqa: E402
from src.infrastructure.features import (  # noqa: E402
    COUNT_COLUMNS,
    INFRA_FEATURE_COLUMNS,
    NEAREST_COMPLETED_COLUMN,
    build_infrastructure_features,
    load_nearest_fill_km,
    merge_infrastructure_features,
)
from src.infrastructure.loader import (  # noqa: E402
    create_infrastructure_tables,
    load_infrastructure_config,
    load_seed_projects,
)
from src.infrastructure.models import (  # noqa: E402
    InfrastructureProject,
    Locality,
    ProjectLocalityLink,
    ProjectStatus,
    ProjectType,
)


@pytest.fixture
def session() -> Session:
    """In-memory DB with the 18 Module 2 localities and the Module 3 seed projects."""
    engine = create_engine("sqlite:///:memory:")
    create_infrastructure_tables(engine)
    with Session(engine) as db:
        for loc in MADURAI_LOCALITIES:
            db.add(
                Locality(
                    name=loc["name"],
                    latitude=float(loc["latitude"]),
                    longitude=float(loc["longitude"]),
                    zone_type=str(loc["zone_type"]),
                    coords_verified=False,
                )
            )
        db.commit()
        load_seed_projects(db)
        yield db


def _locality_id(db: Session, name: str) -> int:
    locality = db.scalar(select(Locality).where(Locality.name == name))
    assert locality is not None
    return locality.id


def _manual_links(db: Session, locality_id: int) -> list[tuple[float, float, ProjectStatus, ProjectType]]:
    """Return (distance_km, impact_weight, status, type) for a locality straight from the DB."""
    rows = db.execute(
        select(
            ProjectLocalityLink.distance_km,
            ProjectLocalityLink.impact_weight,
            InfrastructureProject.status,
            InfrastructureProject.project_type,
        )
        .select_from(ProjectLocalityLink)
        .join(InfrastructureProject, ProjectLocalityLink.project_id == InfrastructureProject.id)
        .where(ProjectLocalityLink.locality_id == locality_id)
    ).all()
    return [(r.distance_km, r.impact_weight, r.status, r.project_type) for r in rows]


def test_locality_without_links_gets_zeros_and_fill_value(session: Session) -> None:
    """A locality far from every project is kept, with zeros and the config fill value."""
    isolated = Locality(
        name="Test Isolated Locality",
        latitude=11.5,
        longitude=79.8,
        zone_type="peripheral",
        coords_verified=False,
    )
    session.add(isolated)
    session.commit()  # added after seeding, so it has no links

    features = build_infrastructure_features(session)
    row = features.loc[isolated.id]
    fill_km = load_nearest_fill_km()

    assert list(features.columns) == INFRA_FEATURE_COLUMNS
    assert len(features) == 19  # 18 seeded + isolated, indexed from the locality table
    for column in INFRA_FEATURE_COLUMNS:
        if column == NEAREST_COMPLETED_COLUMN:
            assert row[column] == pytest.approx(fill_km)
        else:
            assert row[column] == 0


def test_total_equals_sum_of_status_counts(session: Session) -> None:
    """infra_count_total equals the four status buckets and the raw link count."""
    features = build_infrastructure_features(session)
    bucket_sum = (
        features["infra_count_completed"]
        + features["infra_count_under_construction"]
        + features["infra_count_approved_or_proposed"]
        + features["infra_count_cancelled"]
    )
    assert (features["infra_count_total"] == bucket_sum).all()
    assert features["infra_count_total"].sum() == len(session.scalars(select(ProjectLocalityLink)).all())
    assert (features["infra_count_total"] >= 1).all()  # seeded data links every locality


def test_weighted_score_excludes_cancelled(session: Session) -> None:
    """infra_weighted_score matches a manual non-cancelled sum for Goripalayam."""
    locality_id = _locality_id(session, "Goripalayam")
    links = _manual_links(session, locality_id)
    manual = sum(w for _, w, status, _ in links if status != ProjectStatus.CANCELLED)
    with_cancelled = sum(w for _, w, _, _ in links)

    # Guard: this locality really has a cancelled link, so the test is meaningful.
    assert any(status == ProjectStatus.CANCELLED for _, _, status, _ in links)
    assert manual < with_cancelled

    features = build_infrastructure_features(session)
    assert features.loc[locality_id, "infra_weighted_score"] == pytest.approx(manual)
    assert features.loc[locality_id, "infra_count_cancelled"] >= 1


def test_nearest_completed_and_type_weights_match_manual(session: Session) -> None:
    """Nearest-completed distance and type weights match manual DB calculations."""
    locality_id = _locality_id(session, "Simmakkal")
    links = _manual_links(session, locality_id)
    features = build_infrastructure_features(session).loc[locality_id]

    completed = [d for d, _, status, _ in links if status == ProjectStatus.COMPLETED]
    assert completed
    assert features[NEAREST_COMPLETED_COLUMN] == pytest.approx(min(completed))

    def type_sum(types: set[ProjectType]) -> float:
        return sum(
            w for _, w, status, ptype in links
            if ptype in types and status != ProjectStatus.CANCELLED
        )

    assert features["infra_type_road_ring_weight"] == pytest.approx(
        type_sum({ProjectType.ROAD, ProjectType.RING_ROAD})
    )
    assert features["infra_type_transit_weight"] == pytest.approx(
        type_sum({ProjectType.METRO_OR_RAIL, ProjectType.BUS_TERMINAL})
    )
    assert features["infra_type_social_weight"] == pytest.approx(
        type_sum({ProjectType.HOSPITAL, ProjectType.SCHOOL})
    )


def test_fill_value_matches_link_radius_config() -> None:
    """The nearest-completed fill value must stay equal to the link radius."""
    cfg = load_infrastructure_config()
    assert load_nearest_fill_km() == pytest.approx(float(cfg["locality_link_radius_km"]))


def test_merge_keeps_row_count_and_has_no_nan(session: Session) -> None:
    """Merge keeps rows/index/order, fills unmatched localities, and leaves no NaN."""
    rng = np.random.default_rng(0)
    parcels = pd.DataFrame(
        {
            "locality_id": [*rng.integers(1, 19, size=200).tolist(), 999],  # 999 is unknown
            "price_per_sqft": rng.uniform(2000, 9000, size=201),
        },
        index=pd.RangeIndex(1000, 1201),  # non-default index must survive the join
    )
    infra = build_infrastructure_features(session)
    merged = merge_infrastructure_features(parcels, infra)

    assert len(merged) == len(parcels)
    assert merged.index.equals(parcels.index)
    assert (merged["locality_id"].to_numpy() == parcels["locality_id"].to_numpy()).all()
    assert not merged[INFRA_FEATURE_COLUMNS].isna().any().any()
    assert all(merged[c].dtype == np.int64 for c in COUNT_COLUMNS)

    unknown = merged[merged["locality_id"] == 999].iloc[0]
    assert unknown["infra_count_total"] == 0
    assert unknown[NEAREST_COMPLETED_COLUMN] == pytest.approx(load_nearest_fill_km())

    known = merged[merged["locality_id"] == 1].iloc[0]
    assert known["infra_weighted_score"] == pytest.approx(infra.loc[1, "infra_weighted_score"])


def test_infra_features_do_not_depend_on_target(session: Session) -> None:
    """Features never read the target: no reference in code, and identical when it is shuffled."""
    # 1) The builder only takes a DB session (+ config path), and the feature module
    #    never mentions the target or the leaking guideline column.
    params = set(inspect.signature(build_infrastructure_features).parameters)
    assert params == {"session", "config_path"}
    source = inspect.getsource(features_module)
    assert "price_per_sqft" not in source
    assert "guideline_value" not in source

    # 2) Shuffling the target leaves the merged infra columns unchanged.
    rng = np.random.default_rng(1)
    parcels = pd.DataFrame(
        {
            "locality_id": rng.integers(1, 19, size=300),
            "price_per_sqft": rng.uniform(2000, 9000, size=300),
        }
    )
    shuffled = parcels.copy()
    shuffled["price_per_sqft"] = rng.permutation(parcels["price_per_sqft"].to_numpy())
    assert not shuffled["price_per_sqft"].equals(parcels["price_per_sqft"])  # guard

    infra = build_infrastructure_features(session)
    merged_original = merge_infrastructure_features(parcels, infra)
    merged_shuffled = merge_infrastructure_features(shuffled, infra)
    pd.testing.assert_frame_equal(
        merged_original[INFRA_FEATURE_COLUMNS], merged_shuffled[INFRA_FEATURE_COLUMNS]
    )
    pd.testing.assert_frame_equal(infra, build_infrastructure_features(session))


def test_training_pipeline_uses_infra_features_when_enabled(session: Session, tmp_path: Path) -> None:
    """run_training_pipeline(infra_session=...) trains on the 12 infra_ columns; default does not."""
    from ml.training.train import run_training_pipeline

    result = run_training_pipeline(output_dir=tmp_path, run_locality_cv=False, infra_session=session)
    importance = pd.read_csv(tmp_path / "feature_importance.csv")

    assert set(INFRA_FEATURE_COLUMNS).issubset(set(importance["feature"]))
    assert result["metadata"]["dataset"]["total_parcels"] == 6000
    assert np.isfinite(result["metrics"]["lightgbm_baseline"]["r2"])


def test_locality_cv_with_infra_features_matches_baseline_fold_count(
    session: Session, tmp_path: Path
) -> None:
    """Locality-grouped CV completes with infra features and returns the same fold count."""
    from ml.training.train import run_training_pipeline

    baseline_result = run_training_pipeline(
        output_dir=tmp_path / "baseline",
        run_locality_cv=True,
        infra_session=None,
    )
    infra_result = run_training_pipeline(
        output_dir=tmp_path / "with_infra",
        run_locality_cv=True,
        infra_session=session,
    )

    baseline_cv = baseline_result["metrics"]["locality_cv_diagnostic"]
    infra_cv = infra_result["metrics"]["locality_cv_diagnostic"]

    assert baseline_cv is not None
    assert infra_cv is not None
    assert infra_cv["n_folds"] == baseline_cv["n_folds"] == 5
    assert len(infra_cv["fold_details"]) == len(baseline_cv["fold_details"]) == 5
    assert np.isfinite(infra_cv["mean_rmse"])
    assert np.isfinite(infra_cv["mean_r2"])

