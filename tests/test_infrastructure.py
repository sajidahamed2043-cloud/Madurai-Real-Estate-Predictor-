"""Pytest test suite for Module 3: Madurai infrastructure projects."""

from __future__ import annotations

import math
import sys
from collections import Counter
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for path in (ROOT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402
from src.infrastructure.geo import compute_impact_weight, haversine_km  # noqa: E402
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
from src.infrastructure.queries import get_projects_for_locality  # noqa: E402


@pytest.fixture
def seeded_session() -> Session:
    """Create an in-memory SQLite database pre-populated with Module 2's 18 localities."""
    engine = create_engine("sqlite:///:memory:")
    create_infrastructure_tables(engine)
    with Session(engine) as session:
        for loc in MADURAI_LOCALITIES:
            session.add(
                Locality(
                    name=loc["name"],
                    latitude=float(loc["latitude"]),
                    longitude=float(loc["longitude"]),
                    zone_type=str(loc["zone_type"]),
                    coords_verified=bool(loc.get("coords_verified", False)),
                )
            )
        session.commit()
        yield session


def test_loader_is_idempotent(seeded_session: Session) -> None:
    """Running load_seed_projects twice must not create duplicate projects or links."""
    first_summary = load_seed_projects(seeded_session)
    first_project_count = seeded_session.scalar(
        select(func.count()).select_from(InfrastructureProject)
    )
    first_link_count = seeded_session.scalar(
        select(func.count()).select_from(ProjectLocalityLink)
    )

    second_summary = load_seed_projects(seeded_session)
    second_project_count = seeded_session.scalar(
        select(func.count()).select_from(InfrastructureProject)
    )
    second_link_count = seeded_session.scalar(
        select(func.count()).select_from(ProjectLocalityLink)
    )

    assert first_summary["inserted_projects"] >= 30
    assert first_summary["skipped_projects"] == 0
    assert second_summary["inserted_projects"] == 0
    assert second_summary["skipped_projects"] == first_project_count
    assert second_summary["created_links"] == 0
    assert first_project_count == second_project_count
    assert first_link_count == second_link_count


def test_haversine_identical_and_known_pair() -> None:
    """Haversine returns ~0 for identical points and ~422.1 km for Madurai-Chennai."""
    assert haversine_km(9.9252, 78.1198, 9.9252, 78.1198) == pytest.approx(0.0, abs=1e-9)

    madurai_to_chennai = haversine_km(9.9252, 78.1198, 13.0827, 80.2707)
    chennai_to_madurai = haversine_km(13.0827, 80.2707, 9.9252, 78.1198)

    assert math.isclose(madurai_to_chennai, 422.1, rel_tol=0.01)
    assert madurai_to_chennai == pytest.approx(chennai_to_madurai, rel=1e-12)

    assert compute_impact_weight(0.0, 5.0) == pytest.approx(1.0)
    assert compute_impact_weight(2.5, 5.0) == pytest.approx(0.5)
    assert compute_impact_weight(5.0, 5.0) == pytest.approx(0.0)


def test_every_seeded_project_has_at_least_one_locality_link(
    seeded_session: Session,
) -> None:
    """Every seeded project must link to >= 1 locality, and seed data must cover all enums."""
    cfg = load_infrastructure_config()
    radius_km = float(cfg["locality_link_radius_km"])

    load_seed_projects(seeded_session)
    projects = list(seeded_session.scalars(select(InfrastructureProject)).all())

    assert len(projects) >= 30

    # Verify all project types are covered and every status has at least 3 projects.
    found_types = {p.project_type for p in projects}
    assert found_types == set(ProjectType)

    status_counts = Counter(p.status for p in projects)
    for status in ProjectStatus:
        assert status_counts[status] >= 3, f"Expected >= 3 projects for status {status.value}"

    for project in projects:
        links = list(
            seeded_session.scalars(
                select(ProjectLocalityLink).where(ProjectLocalityLink.project_id == project.id)
            ).all()
        )
        assert len(links) >= 1, f"Project '{project.name}' has no locality links within {radius_km} km"
        for link in links:
            assert 0.0 <= link.distance_km <= radius_km
            assert 0.0 <= link.impact_weight <= 1.0


def test_get_projects_for_locality_sorted_by_impact_weight(
    seeded_session: Session,
) -> None:
    """get_projects_for_locality must sort descending by impact_weight and support status filtering."""
    load_seed_projects(seeded_session)

    # Goripalayam sits in the city core and links to many nearby projects.
    goripalayam = seeded_session.scalar(
        select(Locality).where(Locality.name == "Goripalayam")
    )
    assert goripalayam is not None

    all_links = get_projects_for_locality(seeded_session, goripalayam.id)
    assert len(all_links) >= 2

    weights = [link.impact_weight for link in all_links]
    assert weights == sorted(weights, reverse=True)

    # Verify optional status filtering works with both enum and string inputs.
    under_construction_enum = get_projects_for_locality(
        seeded_session,
        goripalayam.id,
        status=ProjectStatus.UNDER_CONSTRUCTION,
    )
    under_construction_str = get_projects_for_locality(
        seeded_session,
        goripalayam.id,
        status="under_construction",
    )
    assert len(under_construction_enum) >= 1
    assert [l.project_id for l in under_construction_enum] == [
        l.project_id for l in under_construction_str
    ]
    assert all(
        link.project.status == ProjectStatus.UNDER_CONSTRUCTION
        for link in under_construction_enum
    )
    uc_weights = [link.impact_weight for link in under_construction_enum]
    assert uc_weights == sorted(uc_weights, reverse=True)
