"""Tests for review_cli assign-locality, notice->simulator vocabulary mapping, and merged projects API."""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for _path in (ROOT_DIR, BACKEND_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import app.main as app_main  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.infrastructure_project import InfrastructureProject  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.infrastructure.models import NoticeRecord, ReviewStatus  # noqa: E402
from backend.infrastructure.review_cli import run_cli  # noqa: E402
from backend.infrastructure.simulator_mapping import (  # noqa: E402
    FALLBACK_OTHER_NOTICE_PROJECT_TYPES,
    map_project_to_simulator,
)
from src.infrastructure.geo import haversine_km  # noqa: E402

SEED_PATH = ROOT_DIR / "city_packs" / "madurai" / "curated_projects.json"


@pytest.fixture
def cli_db() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        session.add_all(
            [
                Locality(
                    id=1,
                    name="Simmakkal",
                    latitude=9.9260,
                    longitude=78.1215,
                    zone_type="core",
                ),
                Locality(
                    id=2,
                    name="Goripalayam",
                    latitude=9.9315,
                    longitude=78.1310,
                    zone_type="core",
                ),
            ]
        )
        session.commit()
        yield session


# --- 1. Vocabulary mapping tests (all 6 notice statuses + types) ---


@pytest.mark.parametrize(
    ("notice_status", "expected_sim_status"),
    [
        ("announced", "proposed"),
        ("tendered", "approved"),
        ("under_construction", "under_construction"),
        ("completed", "completed"),
        ("cancelled", None),
        ("on_hold", None),
    ],
)
def test_map_project_to_simulator_all_six_statuses(
    notice_status: str, expected_sim_status: str | None
) -> None:
    sim_type, sim_status = map_project_to_simulator("flyover", notice_status)
    assert sim_type == "road"
    assert sim_status == expected_sim_status


@pytest.mark.parametrize(
    ("notice_type", "expected_sim_type"),
    [
        ("flyover", "road"),
        ("highway", "road"),
        ("road_widening", "road"),
        ("ring_road", "ring_road"),
        ("metro", "metro_or_rail"),
        ("railway", "metro_or_rail"),
        ("it_park", "it_park"),
        ("bus_terminus", "bus_terminal"),
        ("hospital", "hospital"),
        ("education", "school"),
        ("other", "other"),
    ],
)
def test_map_project_to_simulator_mapped_notice_types(
    notice_type: str, expected_sim_type: str
) -> None:
    sim_type, sim_status = map_project_to_simulator(notice_type, "announced")
    assert sim_type == expected_sim_type
    assert sim_status == "proposed"


@pytest.mark.parametrize("fallback_type", FALLBACK_OTHER_NOTICE_PROJECT_TYPES)
def test_map_project_to_simulator_five_remapped_types_map_to_other(fallback_type: str) -> None:
    sim_type, sim_status = map_project_to_simulator(fallback_type, "tendered")
    assert sim_type == "other"
    assert sim_status == "approved"

    # Cancelled / on_hold still remain unsimulatable (None) even for remapped types
    _, cancelled_status = map_project_to_simulator(fallback_type, "cancelled")
    _, on_hold_status = map_project_to_simulator(fallback_type, "on_hold")
    assert cancelled_status is None
    assert on_hold_status is None


# --- 2. review_cli assign-locality tests ---


def test_assign_locality_success_by_name_and_id_and_enables_approve(
    cli_db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    notice = NoticeRecord(
        title="Four-Lane Flyover Tender",
        project_type=None,
        status=None,
        locality_id=None,
        source_name="madurai.nic.in",
        source_url="https://madurai.nic.in/notices/flyover-1.pdf",
        raw_text="Tender floated for flyover construction.",
        confidence=0.4,
        review_status=ReviewStatus.PENDING.value,
        is_sample=False,
    )
    cli_db.add(notice)
    cli_db.commit()

    # Assign by case-insensitive name + optional --type and --status
    rc = run_cli(
        [
            "assign-locality",
            str(notice.id),
            "--locality",
            "goripalayam",
            "--type",
            "flyover",
            "--status",
            "tendered",
        ],
        session=cli_db,
    )
    assert rc == 0
    cli_db.refresh(notice)
    assert notice.locality_id == 2
    assert notice.project_type == "flyover"
    assert notice.status == "tendered"

    # Re-assign by numeric locality ID
    rc2 = run_cli(["assign-locality", str(notice.id), "--locality", "1"], session=cli_db)
    assert rc2 == 0
    cli_db.refresh(notice)
    assert notice.locality_id == 1

    # Now approve succeeds cleanly
    rc3 = run_cli(["approve", str(notice.id)], session=cli_db)
    assert rc3 == 0
    cli_db.refresh(notice)
    assert notice.review_status == ReviewStatus.APPROVED.value


def test_assign_locality_rejects_unknown_locality_and_non_pending_and_sample(
    cli_db: Session, capsys: pytest.CaptureFixture[str]
) -> None:
    pending_real = NoticeRecord(
        title="Real Pending Notice",
        project_type="flyover",
        status="announced",
        locality_id=None,
        source_name="madurai.nic.in",
        source_url="https://madurai.nic.in/notices/real-1.pdf",
        raw_text="Pending notice.",
        confidence=0.5,
        review_status=ReviewStatus.PENDING.value,
        is_sample=False,
    )
    approved_notice = NoticeRecord(
        title="Already Approved Notice",
        project_type="flyover",
        status="tendered",
        locality_id=2,
        source_name="madurai.nic.in",
        source_url="https://madurai.nic.in/notices/approved-1.pdf",
        raw_text="Approved notice.",
        confidence=0.9,
        review_status=ReviewStatus.APPROVED.value,
        is_sample=False,
    )
    rejected_notice = NoticeRecord(
        title="Already Rejected Notice",
        project_type="flyover",
        status="announced",
        locality_id=None,
        source_name="madurai.nic.in",
        source_url="https://madurai.nic.in/notices/rejected-1.pdf",
        raw_text="Rejected notice.",
        confidence=0.2,
        review_status=ReviewStatus.REJECTED.value,
        is_sample=False,
    )
    sample_notice = NoticeRecord(
        title="Sample Fixture Notice",
        project_type="flyover",
        status="announced",
        locality_id=None,
        source_name="fixture",
        source_url="https://example.madurai.gov.in/sample.pdf",
        raw_text="Sample notice.",
        confidence=0.5,
        review_status=ReviewStatus.PENDING.value,
        is_sample=True,
    )
    cli_db.add_all([pending_real, approved_notice, rejected_notice, sample_notice])
    cli_db.commit()

    # Unknown locality -> rejected, DB untouched
    assert (
        run_cli(["assign-locality", str(pending_real.id), "--locality", "Atlantis"], session=cli_db)
        == 1
    )
    assert "Unknown locality" in capsys.readouterr().err
    cli_db.refresh(pending_real)
    assert pending_real.locality_id is None

    # Approved notice -> refused, DB untouched
    assert (
        run_cli(["assign-locality", str(approved_notice.id), "--locality", "1"], session=cli_db)
        == 1
    )
    assert "only 'pending'" in capsys.readouterr().err
    cli_db.refresh(approved_notice)
    assert approved_notice.locality_id == 2

    # Rejected notice -> refused, DB untouched
    assert (
        run_cli(["assign-locality", str(rejected_notice.id), "--locality", "1"], session=cli_db)
        == 1
    )
    assert "only 'pending'" in capsys.readouterr().err
    cli_db.refresh(rejected_notice)
    assert rejected_notice.locality_id is None

    # Sample notice -> refused, DB untouched
    assert (
        run_cli(["assign-locality", str(sample_notice.id), "--locality", "1"], session=cli_db) == 1
    )
    assert "sample data" in capsys.readouterr().err
    cli_db.refresh(sample_notice)
    assert sample_notice.locality_id is None


# --- 3. Merged GET /api/v1/infrastructure/projects endpoint tests ---


def test_merged_infrastructure_projects_endpoint_provenance_filter_and_cancelled() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSessionLocal() as db:
        db.add_all(
            [
                Locality(
                    id=2,
                    name="Goripalayam",
                    latitude=9.9315,
                    longitude=78.1310,
                    zone_type="core",
                ),
                Locality(
                    id=7,
                    name="Tallakulam",
                    latitude=9.9365,
                    longitude=78.1345,
                    zone_type="developed",
                ),
            ]
        )
        db.flush()
        db.add_all(
            [
                # Approved non-synthetic real notice (tendered flyover -> road / approved)
                InfrastructureProject(
                    name="Goripalayam Live Flyover Notice",
                    project_type="flyover",
                    status="tendered",
                    announced_date=datetime.date(2026, 12, 1),
                    latitude=9.9315,
                    longitude=78.1310,
                    impact_radius_km=1.0,
                    impact_strength=0.3,
                    source_name="madurai.nic.in",
                    source_url="https://cdn.s3waas.gov.in/madurai/flyover.pdf",
                    locality_id=2,
                    is_verified=False,
                    is_synthetic=False,
                    provenance_status="unverified",
                ),
                # Approved non-synthetic cancelled notice -> simulator_status must be None
                InfrastructureProject(
                    name="Tallakulam Cancelled Bus Bay",
                    project_type="bus_terminus",
                    status="cancelled",
                    announced_date=datetime.date(2026, 11, 15),
                    latitude=9.9365,
                    longitude=78.1345,
                    impact_radius_km=1.0,
                    impact_strength=0.3,
                    source_name="madurai.nic.in",
                    source_url="https://cdn.s3waas.gov.in/madurai/cancelled-bus.pdf",
                    locality_id=7,
                    is_verified=False,
                    is_synthetic=False,
                    provenance_status="unverified",
                ),
                # Synthetic DB row should NOT be included alongside seed JSON
                InfrastructureProject(
                    name="Synthetic DB Duplicate Should Be Excluded",
                    project_type="road",
                    status="completed",
                    announced_date=datetime.date(2024, 1, 1),
                    latitude=9.9315,
                    longitude=78.1310,
                    impact_radius_km=1.0,
                    impact_strength=0.3,
                    source_name="synthetic",
                    source_url=None,
                    locality_id=2,
                    is_verified=False,
                    is_synthetic=True,
                    provenance_status="assumed",
                ),
            ]
        )
        db.commit()

    def override_get_db():
        s = TestingSessionLocal()
        try:
            yield s
        finally:
            s.close()

    test_app = app_main.create_app()
    test_app.dependency_overrides[get_db] = override_get_db

    seed_count = len(json.loads(SEED_PATH.read_text(encoding="utf-8"))["projects"])

    with TestClient(test_app) as client:
        # Unfiltered: seed_count + 2 approved non-synthetic DB rows
        res = client.get("/api/v1/infrastructure/projects")
        assert res.status_code == 200
        body = res.json()
        assert body["count"] == seed_count + 2
        names = [p["name"] for p in body["projects"]]
        assert "Synthetic DB Duplicate Should Be Excluded" not in names

        approved = next(
            p for p in body["projects"] if p["name"] == "Goripalayam Live Flyover Notice"
        )
        assert approved["source_kind"] == "approved_notice"
        assert approved["is_synthetic"] is False
        assert approved["provenance_status"] == "unverified"
        assert approved["locality_id"] == 2
        assert approved["locality_name"] == "Goripalayam"
        assert approved["source_url"] == "https://cdn.s3waas.gov.in/madurai/flyover.pdf"
        assert approved["distance_km_to_locality"] == 0.0
        assert approved["simulator_project_type"] == "road"
        assert approved["simulator_status"] == "approved"

        cancelled = next(
            p for p in body["projects"] if p["name"] == "Tallakulam Cancelled Bus Bay"
        )
        assert cancelled["distance_km_to_locality"] == 0.0
        assert cancelled["simulator_project_type"] == "bus_terminal"
        assert cancelled["simulator_status"] is None

        seed_item = next(p for p in body["projects"] if p["source_kind"] == "seed")
        assert seed_item["is_synthetic"] is True
        assert seed_item["provenance_status"] == "assumed"
        assert seed_item["locality_id"] is not None
        assert seed_item["distance_km_to_locality"] is not None

        # Known seed-project-to-centroid Haversine distance check
        goripalayam_seed = next(
            p
            for p in body["projects"]
            if p["name"] == "Goripalayam Junction Flyover and Grade Separator"
        )
        expected_goripalayam_km = round(haversine_km(9.9318, 78.1302, 9.9315, 78.1310), 2)
        assert goripalayam_seed["locality_name"] == "Goripalayam"
        assert goripalayam_seed["distance_km_to_locality"] == pytest.approx(
            expected_goripalayam_km, abs=1e-2
        )

        tidel_seed = next(
            p
            for p in body["projects"]
            if p["name"] == "TIDEL Park Madurai - Mattuthavani IT Tower"
        )
        expected_tidel_km = round(haversine_km(9.9475, 78.1565, 9.9460, 78.1585), 2)
        assert tidel_seed["locality_name"] == "Mattuthavani"
        assert tidel_seed["distance_km_to_locality"] == pytest.approx(
            expected_tidel_km, abs=1e-2
        )

        # Locality filter (?locality_id=2 -> Goripalayam only)
        res_loc = client.get("/api/v1/infrastructure/projects?locality_id=2")
        assert res_loc.status_code == 200
        loc_body = res_loc.json()
        assert loc_body["count"] >= 2  # at least seed Goripalayam + approved Goripalayam
        assert all(p["locality_id"] == 2 for p in loc_body["projects"])
        assert any(p["source_kind"] == "approved_notice" for p in loc_body["projects"])
        assert any(p["source_kind"] == "seed" for p in loc_body["projects"])

        # Simulator allows distance_km > 5.0 without error and yields 0.0 uplift
        sim_outside = client.post(
            "/api/v1/simulation/infra-uplift",
            json={
                "locality_id": 2,
                "project_type": "other",
                "status": "approved",
                "distance_km": 7.5,
            },
        )
        assert sim_outside.status_code == 200
        assert sim_outside.json()["uplift_fraction"] == 0.0
