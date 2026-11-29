"""Comprehensive unit and integration tests for Module 3 Infrastructure Projects.

Covers all 19 domain requirements:
1. Historical stage before and after transition.
2. Future-stage leakage prevention.
3. Missing history handling.
4. Conflicting same-date transitions rejection.
5. Provenance filtering at project and stage-history levels.
6. Correct weights for every stage.
7. Exclusion of cancelled projects from active counts and zero influence.
8. Haversine distance in metres, including invalid coordinates and longitude wraparound.
9. Inclusive 3 km and 5 km boundaries.
10. Correct exponential decay calculation.
11. Multiple-project influence sums.
12. Distinct project counts despite multiple corridor waypoints.
13. Missing coordinates and unknown stage diagnostics in skipped reasons.
14. No eligible projects handling.
15. Deterministic nearest-project tie-breaking.
16. Invalid decay distance validation.
17. Current-stage changes not affecting historical queries.
18. SQLite foreign-key enforcement.
19. Migration upgrade/downgrade on a temporary database.
"""

from __future__ import annotations

import datetime
import math
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import create_engine, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.models.infrastructure_project import (  # noqa: E402
    InfrastructureProject,
    ProjectPoint,
    ProjectStageHistory,
)
from ml.data_generation.projects import MADURAI_INFRASTRUCTURE_PROJECTS  # noqa: E402
from ml.data_generation.seed_projects import seed_infrastructure_projects  # noqa: E402
from ml.features.config import (  # noqa: E402
    DEFAULT_STAGE_WEIGHTS,
    VALID_STAGES,
    validate_decay_distance_m,
    validate_stage_weights,
)
from ml.features.project_proximity import (  # noqa: E402
    compute_project_features,
    haversine_distance_metres,
)


@pytest.fixture
def memory_db_session():
    """Create a fresh SQLite in-memory database with foreign keys enabled."""
    engine = create_engine("sqlite:///:memory:")
    with engine.connect() as conn:
        conn.execute(text("PRAGMA foreign_keys=ON;"))
    Base.metadata.create_all(bind=engine)
    session = Session(bind=engine)
    try:
        yield session
    finally:
        session.close()


# 1. Historical stage before and after a transition
def test_historical_stage_before_and_after_transition() -> None:
    proj = {
        "name": "Test Hospital",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "proposed", "effective_from": "2021-01-01", "provenance_status": "verified"},
            {"stage": "approved", "effective_from": "2022-01-01", "provenance_status": "verified"},
            {"stage": "completed", "effective_from": "2023-01-01", "provenance_status": "verified"},
        ],
    }
    parcels = pd.DataFrame({"latitude": [9.92], "longitude": [78.12]})

    # Before proposed -> no known stage
    f0 = compute_project_features(parcels, [proj], as_of_date="2020-06-01", provenance_policy="verified_only")
    assert f0.loc[0, "eligible_project_count"] == 0

    # Between proposed and approved -> proposed
    f1 = compute_project_features(parcels, [proj], as_of_date="2021-06-01", provenance_policy="verified_only")
    assert f1.loc[0, "nearest_project_stage_as_of_date"] == "proposed"
    assert f1.loc[0, "nearest_project_stage_weight"] == 0.20

    # After completed -> completed
    f2 = compute_project_features(parcels, [proj], as_of_date="2023-06-01", provenance_policy="verified_only")
    assert f2.loc[0, "nearest_project_stage_as_of_date"] == "completed"
    assert f2.loc[0, "nearest_project_stage_weight"] == 1.00


# 2. Future-stage leakage
def test_future_stage_leakage_is_prevented() -> None:
    proj = {
        "name": "Future Metro",
        "latitude": 9.93,
        "longitude": 78.13,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "proposed", "effective_from": "2020-01-01", "provenance_status": "verified"},
            {"stage": "under_construction", "effective_from": "2025-01-01", "provenance_status": "verified"},
            {"stage": "completed", "effective_from": "2030-01-01", "provenance_status": "verified"},
        ],
    }
    parcels = pd.DataFrame({"latitude": [9.93], "longitude": [78.13]})

    f_query = compute_project_features(parcels, [proj], as_of_date="2022-01-01", provenance_policy="verified_only")
    assert f_query.loc[0, "nearest_project_stage_as_of_date"] == "proposed"
    assert f_query.loc[0, "nearest_project_stage_weight"] == 0.20


# 3. Missing history
def test_missing_history_yields_unknown_historical_stage() -> None:
    proj = {
        "name": "No History Project",
        "latitude": 9.93,
        "longitude": 78.13,
        "provenance_status": "verified",
        "stage_history": [],
    }
    parcels = pd.DataFrame({"latitude": [9.93], "longitude": [78.13]})

    res = compute_project_features(parcels, [proj], as_of_date="2024-01-01", provenance_policy="verified_only")
    assert res.loc[0, "eligible_project_count"] == 0
    assert res.loc[0, "skipped_project_count"] == 1
    assert "no_known_stage_as_of_date" in res.loc[0, "skipped_project_reasons"]


# 4. Conflicting same-date transitions
def test_conflicting_same_date_transitions_rejected(memory_db_session) -> None:
    proj = InfrastructureProject(
        name="Conflict Test",
        project_type="civic",
        status="announced",
        announced_date=datetime.date(2021, 1, 1),
        latitude=9.92,
        longitude=78.12,
        impact_radius_km=2.0,
        impact_strength=0.5,
        source_name="Test Dept",
        provenance_status="verified",
    )
    memory_db_session.add(proj)
    memory_db_session.commit()

    proj.record_stage_transition(stage="announced", effective_from=datetime.date(2021, 1, 1), provenance_status="verified")
    memory_db_session.commit()

    with pytest.raises(ValueError, match="Conflicting stage transition"):
        proj.record_stage_transition(stage="tendered", effective_from=datetime.date(2021, 1, 1), provenance_status="verified")


# 5. Provenance filtering at project and stage-history level
def test_provenance_filtering_at_both_levels() -> None:
    # Project 1: unverified project, verified transition
    p1 = {
        "name": "Unverified Proj",
        "latitude": 9.90,
        "longitude": 78.10,
        "provenance_status": "unverified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    # Project 2: verified project, assumed transition
    p2 = {
        "name": "Verified Proj Assumed Hist",
        "latitude": 9.91,
        "longitude": 78.11,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "assumed"}],
    }
    # Project 3: fully verified
    p3 = {
        "name": "Fully Verified",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    parcels = pd.DataFrame({"latitude": [9.92], "longitude": [78.12]})

    # Under verified_only, only p3 is eligible
    f_ver = compute_project_features(parcels, [p1, p2, p3], as_of_date="2024-01-01", provenance_policy="verified_only")
    assert f_ver.loc[0, "eligible_project_count"] == 1
    assert f_ver.loc[0, "nearest_project_name"] == "Fully Verified"

    # Under include_unverified, p1 and p3 eligible, p2 excluded (has assumed transition)
    f_unv = compute_project_features(parcels, [p1, p2, p3], as_of_date="2024-01-01", provenance_policy="include_unverified")
    assert f_unv.loc[0, "eligible_project_count"] == 2

    # Under include_assumed, all 3 eligible
    f_all = compute_project_features(parcels, [p1, p2, p3], as_of_date="2024-01-01", provenance_policy="include_assumed")
    assert f_all.loc[0, "eligible_project_count"] == 3


# 6. Correct weights for every stage
def test_correct_weights_for_every_stage() -> None:
    expected = {
        "proposed": 0.20,
        "approved": 0.40,
        "under_construction": 0.70,
        "completed": 1.00,
        "on_hold": 0.10,
        "cancelled": 0.00,
    }
    validated = validate_stage_weights(DEFAULT_STAGE_WEIGHTS)
    for stage, weight in expected.items():
        assert math.isclose(validated[stage], weight, rel_tol=1e-6)


# 7. Exclusion of cancelled projects
def test_exclusion_of_cancelled_projects() -> None:
    cancelled_proj = {
        "id": 101,
        "name": "Scrapped Monorail",
        "latitude": 9.9252,
        "longitude": 78.1198,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "proposed", "effective_from": "2020-01-01", "provenance_status": "verified"},
            {"stage": "cancelled", "effective_from": "2022-01-01", "provenance_status": "verified"},
        ],
    }
    parcels = pd.DataFrame({"latitude": [9.9252], "longitude": [78.1198]})

    res = compute_project_features(parcels, [cancelled_proj], as_of_date="2024-01-01", provenance_policy="verified_only")
    assert res.loc[0, "nearest_project_stage_weight"] == 0.0
    assert res.loc[0, "nearest_project_weighted_influence"] == 0.0
    # Cancelled project excluded from active counts
    assert res.loc[0, "project_count_within_3km"] == 0
    assert res.loc[0, "project_count_within_5km"] == 0
    assert res.loc[0, "weighted_influence_within_5km"] == 0.0


# 8. Haversine distance, including invalid coordinates and longitude wraparound
def test_haversine_wraparound_and_invalid_coordinates() -> None:
    # Near antimeridian wraparound (179.9 E and -179.9 W at equator)
    dist = haversine_distance_metres(0.0, 179.9, 0.0, -179.9)
    # 0.2 degrees at equator is ~ 0.2 * 111.319 km ~ 22.2 km ~ 22,239 m
    assert 22000.0 < dist < 22500.0

    # Invalid coordinates rejected
    bad_parcels = pd.DataFrame({"latitude": [95.0], "longitude": [78.0]})
    with pytest.raises(ValueError, match="latitude"):
        compute_project_features(bad_parcels, MADURAI_INFRASTRUCTURE_PROJECTS, as_of_date="2026-10-01")


# 9. Inclusive 3 km and 5 km boundaries
def test_inclusive_3km_and_5km_boundaries() -> None:
    # 3000m north of (0, 0): delta_lat = 3000 / (EARTH_RADIUS * pi / 180)
    deg_per_m = 180.0 / (math.pi * 6371008.8)
    lat_3km = 3000.0 * deg_per_m
    lat_5km = 5000.0 * deg_per_m

    p_at_3km = {
        "id": 1,
        "name": "P3",
        "latitude": lat_3km,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    p_at_5km = {
        "id": 2,
        "name": "P5",
        "latitude": lat_5km,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    parcels = pd.DataFrame({"latitude": [0.0], "longitude": [0.0]})

    res = compute_project_features(parcels, [p_at_3km, p_at_5km], as_of_date="2024-01-01", provenance_policy="verified_only")
    # P3 is at 3000m -> inclusive within 3km and 5km
    # P5 is at 5000m -> inclusive within 5km
    assert res.loc[0, "project_count_within_3km"] == 1
    assert res.loc[0, "project_count_within_5km"] == 2


# 10. Correct exponential decay calculation
def test_correct_exponential_decay_calculation() -> None:
    # Completed project (weight=1.0) placed exactly 2000m away with decay=2000m
    deg_per_m = 180.0 / (math.pi * 6371008.8)
    lat_2000m = 2000.0 * deg_per_m

    proj = {
        "name": "Exact Decay",
        "latitude": lat_2000m,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    parcels = pd.DataFrame({"latitude": [0.0], "longitude": [0.0]})

    res = compute_project_features(parcels, [proj], as_of_date="2024-01-01", provenance_policy="verified_only", decay_distance_m=2000.0)
    # Influence should be 1.0 * exp(-2000 / 2000) = 1/e ~ 0.367879
    expected_influence = math.exp(-1.0)
    actual_influence = res.loc[0, "nearest_project_weighted_influence"]
    assert math.isclose(actual_influence, expected_influence, rel_tol=1e-3)


# 11. Multiple-project influence sums
def test_multiple_project_influence_sums() -> None:
    deg_per_m = 180.0 / (math.pi * 6371008.8)
    p1 = {
        "id": 1,
        "name": "P1",
        "latitude": 1000.0 * deg_per_m,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    p2 = {
        "id": 2,
        "name": "P2",
        "latitude": 2000.0 * deg_per_m,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [{"stage": "approved", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    parcels = pd.DataFrame({"latitude": [0.0], "longitude": [0.0]})

    res = compute_project_features(parcels, [p1, p2], as_of_date="2024-01-01", provenance_policy="verified_only", decay_distance_m=2000.0)
    inf1 = 1.00 * math.exp(-1000.0 / 2000.0)
    inf2 = 0.40 * math.exp(-2000.0 / 2000.0)
    expected_sum = inf1 + inf2

    actual_sum = res.loc[0, "weighted_influence_within_5km"]
    assert math.isclose(actual_sum, expected_sum, rel_tol=1e-3)


# 12. Distinct project counts despite multiple waypoints
def test_distinct_project_counts_despite_multiple_waypoints() -> None:
    # A single linear metro project with 8 waypoints, all within 3km of parcel
    linear_metro = {
        "id": 77,
        "name": "Multi-Waypoint Metro",
        "project_type": "metro",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "route_points": [
            {"seq": 1, "latitude": 9.920, "longitude": 78.120},
            {"seq": 2, "latitude": 9.921, "longitude": 78.121},
            {"seq": 3, "latitude": 9.922, "longitude": 78.122},
            {"seq": 4, "latitude": 9.923, "longitude": 78.123},
        ],
        "stage_history": [{"stage": "under_construction", "effective_from": "2021-01-01", "provenance_status": "verified"}],
    }
    parcels = pd.DataFrame({"latitude": [9.9205], "longitude": [78.1205]})

    res = compute_project_features(parcels, [linear_metro], as_of_date="2024-01-01", provenance_policy="verified_only")
    # Must count as 1 distinct project, NOT 4!
    assert res.loc[0, "project_count_within_3km"] == 1
    assert res.loc[0, "project_count_within_5km"] == 1


# 13. Missing coordinates and unknown stage diagnostics
def test_missing_coordinates_and_unknown_stage_diagnostics() -> None:
    p_no_coords = {
        "id": 1,
        "name": "No Coords",
        "latitude": None,
        "longitude": None,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    p_future_stage = {
        "id": 2,
        "name": "Future Only",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2030-01-01", "provenance_status": "verified"}],
    }
    parcels = pd.DataFrame({"latitude": [9.92], "longitude": [78.12]})

    res = compute_project_features(parcels, [p_no_coords, p_future_stage], as_of_date="2024-01-01", provenance_policy="verified_only")
    assert res.loc[0, "eligible_project_count"] == 0
    assert res.loc[0, "skipped_project_count"] == 2
    reasons = res.loc[0, "skipped_project_reasons"]
    assert "missing_coordinates" in reasons
    assert "no_known_stage_as_of_date" in reasons


# 14. No eligible projects
def test_no_eligible_projects_returns_clean_defaults() -> None:
    parcels = pd.DataFrame({"latitude": [9.92], "longitude": [78.12]})
    res = compute_project_features(parcels, MADURAI_INFRASTRUCTURE_PROJECTS, as_of_date="2026-10-01", provenance_policy="verified_only")

    # All candidate projects are assumed, so 0 eligible under verified_only default
    assert res.loc[0, "eligible_project_count"] == 0
    assert math.isnan(res.loc[0, "nearest_project_distance_m"])
    assert res.loc[0, "nearest_project_id"] is None
    assert res.loc[0, "project_count_within_3km"] == 0
    assert res.loc[0, "weighted_influence_within_5km"] == 0.0


# 15. Deterministic nearest-project tie-breaking
def test_deterministic_nearest_project_tie_breaking() -> None:
    # Two identical projects placed at the exact same distance (1000m north)
    deg_per_m = 180.0 / (math.pi * 6371008.8)
    lat_1000m = 1000.0 * deg_per_m

    p_beta = {
        "id": "proj_b",
        "name": "Project Beta",
        "latitude": lat_1000m,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    p_alpha = {
        "id": "proj_a",
        "name": "Project Alpha",
        "latitude": lat_1000m,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }
    parcels = pd.DataFrame({"latitude": [0.0], "longitude": [0.0]})

    # Regardless of input list order, proj_a must break the tie deterministically
    res1 = compute_project_features(parcels, [p_beta, p_alpha], as_of_date="2024-01-01", provenance_policy="verified_only")
    res2 = compute_project_features(parcels, [p_alpha, p_beta], as_of_date="2024-01-01", provenance_policy="verified_only")

    assert res1.loc[0, "nearest_project_id"] == "proj_a"
    assert res2.loc[0, "nearest_project_id"] == "proj_a"


# 16. Invalid decay distance
def test_invalid_decay_distance_rejected() -> None:
    with pytest.raises(ValueError, match="decay_distance_m"):
        validate_decay_distance_m(-500.0)
    with pytest.raises(ValueError, match="decay_distance_m"):
        validate_decay_distance_m(0.0)
    with pytest.raises(ValueError, match="decay_distance_m"):
        validate_decay_distance_m(float("inf"))


# 17. Current-stage changes not affecting historical results
def test_current_stage_changes_not_affecting_historical_results(memory_db_session) -> None:
    proj = InfrastructureProject(
        name="Dynamic Hospital",
        project_type="hospital",
        status="announced",
        announced_date=datetime.date(2020, 1, 1),
        latitude=9.92,
        longitude=78.12,
        impact_radius_km=3.0,
        impact_strength=0.8,
        source_name="Govt",
        provenance_status="verified",
    )
    memory_db_session.add(proj)
    memory_db_session.commit()

    proj.record_stage_transition(stage="announced", effective_from=datetime.date(2020, 1, 1), provenance_status="verified")
    memory_db_session.commit()

    # Query in 2021
    res_2021 = proj.resolve_stage_as_of(datetime.date(2021, 6, 1), policy="verified_only")
    assert res_2021.stage == "announced"

    # Add a transition later in 2023
    proj.record_stage_transition(stage="completed", effective_from=datetime.date(2023, 1, 1), provenance_status="verified")
    memory_db_session.commit()

    # Query in 2021 again must still be announced
    res_2021_again = proj.resolve_stage_as_of(datetime.date(2021, 6, 1), policy="verified_only")
    assert res_2021_again.stage == "announced"

    # Query in 2024 should be completed
    res_2024 = proj.resolve_stage_as_of(datetime.date(2024, 1, 1), policy="verified_only")
    assert res_2024.stage == "completed"


# 18. SQLite foreign-key enforcement
def test_sqlite_foreign_key_enforcement(memory_db_session) -> None:
    # Attempting to insert ProjectStageHistory with nonexistent project_id must fail
    orphan_history = ProjectStageHistory(
        project_id=999999,
        stage="announced",
        effective_from=datetime.date(2021, 1, 1),
        provenance_status="verified",
    )
    memory_db_session.add(orphan_history)
    with pytest.raises(IntegrityError):
        memory_db_session.commit()


# 19. Seed is idempotent
def test_seed_projects_is_idempotent() -> None:
    map_first = seed_infrastructure_projects()
    map_second = seed_infrastructure_projects()

    assert len(map_first) == len(MADURAI_INFRASTRUCTURE_PROJECTS)
    assert len(map_first) == len(map_second)
    assert map_first == map_second


# 20. Migration backfill with duplicate dates and lifecycle reversion
def test_migration_backfill_handles_duplicate_dates_and_lifecycle_reversion(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config

    test_db_path = tmp_path / "test_migration.db"
    test_db_url = f"sqlite:///{test_db_path.as_posix()}"

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_db_url)

    # 1. Upgrade to pre-Module-3 revision 5e0b077e7407
    command.upgrade(alembic_cfg, "5e0b077e7407")

    # 2. Insert representative projects into pre-migration table, including duplicate lifecycle dates
    test_engine = create_engine(test_db_url)
    with test_engine.connect() as conn:
        # P1: Normal distinct dates
        conn.execute(
            text(
                "INSERT INTO infrastructure_projects "
                "(id, name, project_type, status, announced_date, approval_date, construction_start_date, completed_date, "
                "latitude, longitude, impact_radius_km, impact_strength, source_name, is_verified, is_synthetic) "
                "VALUES (1, 'P1 Normal', 'civic', 'completed', '2020-01-01', '2020-06-01', '2021-01-01', '2022-01-01', "
                "9.92, 78.12, 2.0, 0.5, 'Test Source', 0, 1)"
            )
        )
        # P2: Duplicate announced and approval dates ('2021-03-01')
        conn.execute(
            text(
                "INSERT INTO infrastructure_projects "
                "(id, name, project_type, status, announced_date, approval_date, construction_start_date, completed_date, "
                "latitude, longitude, impact_radius_km, impact_strength, source_name, is_verified, is_synthetic) "
                "VALUES (2, 'P2 Ann-App Dup', 'highway', 'under_construction', '2021-03-01', '2021-03-01', '2021-09-01', NULL, "
                "9.93, 78.13, 2.5, 0.6, 'Test Source', 0, 1)"
            )
        )
        # P3: Duplicate construction start and completed dates ('2021-12-01')
        conn.execute(
            text(
                "INSERT INTO infrastructure_projects "
                "(id, name, project_type, status, announced_date, approval_date, construction_start_date, completed_date, "
                "latitude, longitude, impact_radius_km, impact_strength, source_name, is_verified, is_synthetic) "
                "VALUES (3, 'P3 Const-Comp Dup', 'hospital', 'completed', '2020-05-01', '2020-08-01', '2021-12-01', '2021-12-01', "
                "9.94, 78.14, 3.0, 0.7, 'Test Source', 0, 1)"
            )
        )
        # P4: All 4 milestone dates identical ('2022-01-01')
        conn.execute(
            text(
                "INSERT INTO infrastructure_projects "
                "(id, name, project_type, status, announced_date, approval_date, construction_start_date, completed_date, "
                "latitude, longitude, impact_radius_km, impact_strength, source_name, is_verified, is_synthetic) "
                "VALUES (4, 'P4 All Identical', 'metro', 'completed', '2022-01-01', '2022-01-01', '2022-01-01', '2022-01-01', "
                "9.95, 78.15, 3.5, 0.8, 'Test Source', 0, 1)"
            )
        )
        # P5: Only announced date present, optional dates are NULL
        conn.execute(
            text(
                "INSERT INTO infrastructure_projects "
                "(id, name, project_type, status, announced_date, approval_date, construction_start_date, completed_date, "
                "latitude, longitude, impact_radius_km, impact_strength, source_name, is_verified, is_synthetic) "
                "VALUES (5, 'P5 Only Announced', 'it_park', 'announced', '2023-01-01', NULL, NULL, NULL, "
                "9.96, 78.16, 2.0, 0.4, 'Test Source', 0, 1)"
            )
        )
        conn.commit()

    # 3. Upgrade to eb8cf53087b5 - must succeed without unique constraint error!
    command.upgrade(alembic_cfg, "eb8cf53087b5")

    # 4. Verify backfilled records
    with test_engine.connect() as conn:
        # P2: on '2021-03-01', stage must be 'approved' (defensible milestone, not 'proposed')
        p2_rows = conn.execute(
            text("SELECT stage, effective_from FROM project_stage_histories WHERE project_id = 2 ORDER BY effective_from")
        ).fetchall()
        assert len(p2_rows) == 2
        assert p2_rows[0] == ("approved", "2021-03-01")
        assert p2_rows[1] == ("under_construction", "2021-09-01")

        # P3: on '2021-12-01', stage must be 'completed' (not 'under_construction')
        p3_rows = conn.execute(
            text("SELECT stage, effective_from FROM project_stage_histories WHERE project_id = 3 ORDER BY effective_from")
        ).fetchall()
        assert len(p3_rows) == 3
        assert p3_rows[0] == ("proposed", "2020-05-01")
        assert p3_rows[1] == ("approved", "2020-08-01")
        assert p3_rows[2] == ("completed", "2021-12-01")

        # P4: on '2022-01-01', exactly 1 row with stage 'completed'
        p4_rows = conn.execute(
            text("SELECT stage, effective_from FROM project_stage_histories WHERE project_id = 4")
        ).fetchall()
        assert len(p4_rows) == 1
        assert p4_rows[0] == ("completed", "2022-01-01")

        # P5: status normalized from 'announced' to 'proposed'
        p5_status = conn.execute(
            text("SELECT status FROM infrastructure_projects WHERE id = 5")
        ).scalar()
        assert p5_status == "proposed"
        p5_rows = conn.execute(
            text("SELECT stage, effective_from FROM project_stage_histories WHERE project_id = 5")
        ).fetchall()
        assert len(p5_rows) == 1
        assert p5_rows[0] == ("proposed", "2023-01-01")

    # 5. Test downgrade to 5e0b077e7407
    command.downgrade(alembic_cfg, "5e0b077e7407")

    with test_engine.connect() as conn:
        # Table project_stage_histories should no longer exist
        tables = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='project_stage_histories'")
        ).fetchall()
        assert len(tables) == 0

    # 6. Test upgrade back to eb8cf53087b5 succeeds cleanly
    command.upgrade(alembic_cfg, "eb8cf53087b5")

    with test_engine.connect() as conn:
        tables = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='project_stage_histories'")
        ).fetchall()
        assert len(tables) == 1

    test_engine.dispose()


# 20b. Upgrade to head creates infrastructure_notices and remaps legacy stages
def test_migration_to_head_creates_infrastructure_notices_and_remaps_stages(tmp_path: Path) -> None:
    from alembic import command
    from alembic.config import Config

    test_db_path = tmp_path / "test_head_migration.db"
    test_db_url = f"sqlite:///{test_db_path.as_posix()}"

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(BACKEND_DIR / "alembic"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_db_url)

    # Upgrade to pre-remap revision and seed legacy stage rows
    command.upgrade(alembic_cfg, "eb8cf53087b5")
    test_engine = create_engine(test_db_url)
    with test_engine.begin() as conn:
        conn.execute(
            text(
                "INSERT INTO infrastructure_projects "
                "(id, name, project_type, status, announced_date, latitude, longitude, "
                "impact_radius_km, impact_strength, source_name, is_verified, is_synthetic, provenance_status) "
                "VALUES "
                "(1, 'Legacy Proposed', 'metro', 'proposed', '2022-01-01', 9.92, 78.12, 2.0, 0.5, 'Test', 0, 1, 'assumed'), "
                "(2, 'Legacy Approved', 'it_park', 'approved', '2022-06-01', 9.93, 78.13, 2.0, 0.5, 'Test', 0, 1, 'assumed')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO project_stage_histories (project_id, stage, effective_from, provenance_status) VALUES "
                "(1, 'proposed', '2022-01-01', 'assumed'), "
                "(2, 'approved', '2022-06-01', 'assumed')"
            )
        )

    # Upgrade to head (9c4a1e2f7b10)
    command.upgrade(alembic_cfg, "head")

    with test_engine.connect() as conn:
        notices_table = conn.execute(
            text("SELECT name FROM sqlite_master WHERE type='table' AND name='infrastructure_notices'")
        ).fetchall()
        assert len(notices_table) == 1

        statuses = dict(
            conn.execute(text("SELECT id, status FROM infrastructure_projects")).fetchall()
        )
        assert statuses == {1: "announced", 2: "announced"}

        stages = dict(
            conn.execute(text("SELECT project_id, stage FROM project_stage_histories")).fetchall()
        )
        assert stages == {1: "announced", 2: "announced"}

    test_engine.dispose()


# 21. Model-level stage and provenance validation
def test_model_stage_and_provenance_validation(memory_db_session) -> None:
    # 1. Invalid status on InfrastructureProject
    with pytest.raises(ValueError, match="Invalid status"):
        InfrastructureProject(
            name="Bad Status",
            project_type="civic",
            status="flying",
            announced_date=datetime.date(2021, 1, 1),
            latitude=9.92,
            longitude=78.12,
            impact_radius_km=2.0,
            impact_strength=0.5,
            source_name="Govt",
        )

    # 2. Invalid provenance_status on InfrastructureProject
    with pytest.raises(ValueError, match="Invalid provenance_status"):
        InfrastructureProject(
            name="Bad Provenance",
            project_type="civic",
            status="announced",
            announced_date=datetime.date(2021, 1, 1),
            latitude=9.92,
            longitude=78.12,
            impact_radius_km=2.0,
            impact_strength=0.5,
            source_name="Govt",
            provenance_status="rumored",
        )

    proj = InfrastructureProject(
        name="Valid Proj",
        project_type="civic",
        status="announced",
        announced_date=datetime.date(2021, 1, 1),
        latitude=9.92,
        longitude=78.12,
        impact_radius_km=2.0,
        impact_strength=0.5,
        source_name="Govt",
        provenance_status="verified",
    )
    memory_db_session.add(proj)
    memory_db_session.commit()

    # 3. Invalid stage in record_stage_transition
    with pytest.raises(ValueError, match="Invalid stage"):
        proj.record_stage_transition(stage="hypothetical", effective_from=datetime.date(2021, 2, 1))

    # 4. Invalid provenance_status in record_stage_transition
    with pytest.raises(ValueError, match="Invalid provenance_status"):
        proj.record_stage_transition(stage="tendered", effective_from=datetime.date(2021, 2, 1), provenance_status="fake")

    # 5. Invalid policy in resolve_stage_as_of
    with pytest.raises(ValueError, match="Invalid policy"):
        proj.resolve_stage_as_of(datetime.date(2021, 2, 1), policy="all_of_them")

    # 6. Direct ProjectStageHistory validation
    with pytest.raises(ValueError, match="Invalid stage"):
        ProjectStageHistory(
            project_id=proj.id,
            stage="imaginary",
            effective_from=datetime.date(2021, 3, 1),
        )

    with pytest.raises(ValueError, match="Invalid provenance_status"):
        ProjectStageHistory(
            project_id=proj.id,
            stage="tendered",
            effective_from=datetime.date(2021, 3, 1),
            provenance_status="unconfirmed",
        )


# 22. Feature-engine stage history validation
def test_feature_engine_stage_and_provenance_validation() -> None:
    parcels = pd.DataFrame({"latitude": [9.92], "longitude": [78.12]})

    # 1. Invalid stage in history -> structured skip reason, no KeyError
    bad_stage_proj = {
        "name": "Bad Stage",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "nonexistent_stage", "effective_from": "2021-01-01", "provenance_status": "verified"},
        ],
    }
    res1 = compute_project_features(parcels, [bad_stage_proj], as_of_date="2022-01-01", provenance_policy="verified_only")
    assert res1.loc[0, "eligible_project_count"] == 0
    assert "invalid_stage_in_history" in res1.loc[0, "skipped_project_reasons"]

    # 2. Invalid provenance in history
    bad_prov_hist = {
        "name": "Bad Prov Hist",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "proposed", "effective_from": "2021-01-01", "provenance_status": "dubious"},
        ],
    }
    res2 = compute_project_features(parcels, [bad_prov_hist], as_of_date="2022-01-01", provenance_policy="verified_only")
    assert res2.loc[0, "eligible_project_count"] == 0
    assert "invalid_provenance_status_in_history" in res2.loc[0, "skipped_project_reasons"]

    # 3. Invalid project-level provenance
    bad_proj_prov = {
        "name": "Bad Proj Prov",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "invalid_status",
        "stage_history": [
            {"stage": "proposed", "effective_from": "2021-01-01", "provenance_status": "verified"},
        ],
    }
    res3 = compute_project_features(parcels, [bad_proj_prov], as_of_date="2022-01-01", provenance_policy="verified_only")
    assert res3.loc[0, "eligible_project_count"] == 0
    assert "invalid_provenance_status" in res3.loc[0, "skipped_project_reasons"]


# 23. Equal effective-date conflicts deterministic resolution
def test_equal_effective_date_conflicts_deterministic_resolution() -> None:
    parcels = pd.DataFrame({"latitude": [9.92], "longitude": [78.12]})

    # Order 1: proposed then approved on same date
    p_order1 = {
        "id": "p1",
        "name": "Order 1",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "proposed", "effective_from": "2021-01-01", "provenance_status": "verified"},
            {"stage": "approved", "effective_from": "2021-01-01", "provenance_status": "verified"},
        ],
    }

    # Order 2: approved then proposed on same date
    p_order2 = {
        "id": "p2",
        "name": "Order 2",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "approved", "effective_from": "2021-01-01", "provenance_status": "verified"},
            {"stage": "proposed", "effective_from": "2021-01-01", "provenance_status": "verified"},
        ],
    }

    res1 = compute_project_features(parcels, [p_order1], as_of_date="2022-01-01", provenance_policy="verified_only")
    res2 = compute_project_features(parcels, [p_order2], as_of_date="2022-01-01", provenance_policy="verified_only")

    # Both must resolve to approved (higher progression rank)
    assert res1.loc[0, "nearest_project_stage_as_of_date"] == "approved"
    assert res2.loc[0, "nearest_project_stage_as_of_date"] == "approved"


# 24. Corridor waypoint validation and diagnostics
def test_corridor_waypoint_validation_and_diagnostics() -> None:
    parcels = pd.DataFrame({"latitude": [9.92], "longitude": [78.12]})

    # 1. Missing latitude in waypoint
    p_missing_coord = {
        "name": "Missing Coord",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "route_points": [{"seq": 1, "latitude": 9.92, "longitude": 78.12}, {"seq": 2, "longitude": 78.13}],
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }

    # 2. Non-numeric coordinate
    p_bad_val = {
        "name": "Bad Val",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "route_points": [{"seq": 1, "latitude": "invalid_num", "longitude": 78.12}],
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }

    # 3. Out of range coordinate (lat=95.0)
    p_out_of_range = {
        "name": "Out of Range",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "route_points": [{"seq": 1, "latitude": 95.0, "longitude": 78.12}],
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }

    # 4. NaN coordinate
    p_nan_coord = {
        "name": "NaN Coord",
        "latitude": 9.92,
        "longitude": 78.12,
        "provenance_status": "verified",
        "route_points": [{"seq": 1, "latitude": float("nan"), "longitude": 78.12}],
        "stage_history": [{"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"}],
    }

    for p in [p_missing_coord, p_bad_val, p_out_of_range, p_nan_coord]:
        res = compute_project_features(parcels, [p], as_of_date="2022-01-01", provenance_policy="verified_only")
        assert res.loc[0, "eligible_project_count"] == 0
        assert res.loc[0, "skipped_project_count"] == 1
        assert "invalid_route_waypoints" in res.loc[0, "skipped_project_reasons"]
        # Must NOT silently treat as representative point
        assert math.isnan(res.loc[0, "nearest_project_distance_m"])


# 25. Cancelled projects and nearest-active project semantics
def test_cancelled_projects_and_nearest_active_semantics() -> None:
    deg_per_m = 180.0 / (math.pi * 6371008.8)
    # Cancelled project at 500m
    p_cancelled = {
        "id": "proj_cancelled",
        "name": "Cancelled Mono",
        "latitude": 500.0 * deg_per_m,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "proposed", "effective_from": "2020-01-01", "provenance_status": "verified"},
            {"stage": "cancelled", "effective_from": "2021-01-01", "provenance_status": "verified"},
        ],
    }
    # Active project at 1500m
    p_active = {
        "id": "proj_active",
        "name": "Active Metro",
        "latitude": 1500.0 * deg_per_m,
        "longitude": 0.0,
        "provenance_status": "verified",
        "stage_history": [
            {"stage": "completed", "effective_from": "2020-01-01", "provenance_status": "verified"},
        ],
    }
    parcels = pd.DataFrame({"latitude": [0.0], "longitude": [0.0]})

    res = compute_project_features(parcels, [p_cancelled, p_active], as_of_date="2022-01-01", provenance_policy="verified_only")

    # 1. nearest_project_* is the geometrically closest project (p_cancelled at 500m)
    assert res.loc[0, "nearest_project_id"] == "proj_cancelled"
    assert res.loc[0, "nearest_project_stage_as_of_date"] == "cancelled"
    assert res.loc[0, "nearest_project_stage_weight"] == 0.0
    assert res.loc[0, "nearest_project_weighted_influence"] == 0.0
    assert math.isclose(res.loc[0, "nearest_project_distance_m"], 500.0, abs_tol=1.0)

    # 2. nearest_active_project_* is the closest active project (p_active at 1500m)
    assert res.loc[0, "nearest_active_project_id"] == "proj_active"
    assert res.loc[0, "nearest_active_project_stage"] == "completed"
    assert math.isclose(res.loc[0, "nearest_active_project_distance_m"], 1500.0, abs_tol=1.0)
    expected_active_influence = 1.0 * math.exp(-1500.0 / 2000.0)
    assert math.isclose(res.loc[0, "nearest_active_project_weighted_influence"], expected_active_influence, rel_tol=1e-3)

    # 3. Active counts: only p_active is counted; p_cancelled is excluded
    assert res.loc[0, "project_count_within_3km"] == 1
    assert res.loc[0, "project_count_within_5km"] == 1

    # 4. Weighted influence: only p_active contributes (cancelled project has weight 0.0)
    assert math.isclose(res.loc[0, "weighted_influence_within_3km"], expected_active_influence, rel_tol=1e-3)

