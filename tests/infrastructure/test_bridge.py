"""Tests for backend/infrastructure/bridge.py (approved-notice -> ML-side bridge)."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for _path in (ROOT_DIR, BACKEND_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from app.db.base import Base  # noqa: E402
from app.models.infrastructure_project import (  # noqa: E402
    InfrastructureProject as AppInfrastructureProject,
)
from app.models.locality import Locality  # noqa: E402
from backend.infrastructure.bridge import (  # noqa: E402
    STAGE_MAP,
    TYPE_MAP,
    bridge_to_ml,
    format_source_authority,
    map_project,
    run_cli,
)
from backend.infrastructure.config import load_bridge_config  # noqa: E402
from backend.infrastructure.models import NoticeRecord  # noqa: E402
from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402
from src.infrastructure.features import build_infrastructure_features  # noqa: E402
from src.infrastructure.loader import load_seed_projects  # noqa: E402
from src.infrastructure.models import (  # noqa: E402
    InfrastructureProject as MLInfrastructureProject,
    ProjectLocalityLink,
    ProjectStatus as MLProjectStatus,
    ProjectType as MLProjectType,
)


@pytest.fixture
def db_session() -> Session:
    """In-memory SQLite DB with all shared Base tables and the 18 Madurai localities."""
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        for loc in MADURAI_LOCALITIES:
            session.add(
                Locality(
                    name=loc["name"],
                    latitude=float(loc["latitude"]),
                    longitude=float(loc["longitude"]),
                    zone_type=str(loc["zone_type"]),
                    coords_verified=False,
                )
            )
        session.commit()
        yield session


def _get_locality(session: Session, name: str) -> Locality:
    loc = session.scalar(select(Locality).where(Locality.name == name))
    assert loc is not None
    return loc


def _add_notice(
    session: Session,
    *,
    title: str,
    source_url: str,
    review_status: str = "approved",
    locality_id: int | None = None,
    project_type: str = "flyover",
    status: str = "under_construction",
    raw_text: str = "Sample notice text",
    is_sample: bool = False,
) -> NoticeRecord:
    notice = NoticeRecord(
        title=title,
        project_type=project_type,
        status=status,
        locality_id=locality_id,
        source_name="TN Highways",
        source_url=source_url,
        raw_text=raw_text,
        confidence=1.0,
        review_status=review_status,
        is_sample=is_sample,
    )
    session.add(notice)
    session.flush()
    return notice


def _add_app_project(
    session: Session,
    *,
    name: str,
    source_url: str | None,
    locality: Locality | None,
    project_type: str = "flyover",
    status: str = "under_construction",
    is_synthetic: bool = False,
    raw_text: str | None = "App project raw notice text",
) -> AppInfrastructureProject:
    proj = AppInfrastructureProject(
        name=name,
        project_type=project_type,
        status=status,
        announced_date=datetime.date(2025, 2, 14),
        latitude=locality.latitude if locality is not None else 9.9252,
        longitude=locality.longitude if locality is not None else 78.1198,
        impact_radius_km=1.0,
        impact_strength=0.3,
        source_name="TN Highways",
        source_url=source_url,
        locality_id=locality.id if locality is not None else None,
        confidence=1.0,
        raw_text=raw_text,
        is_synthetic=is_synthetic,
        is_verified=False,
        provenance_status="unverified",
    )
    session.add(proj)
    session.flush()
    return proj


# 1. Disabled bridge: zero writes, zero counts
def test_disabled_bridge_makes_zero_writes_and_zero_counts(
    db_session: Session,
    capsys: pytest.CaptureFixture[str],
) -> None:
    loc = _get_locality(db_session, "Goripalayam")
    _add_notice(
        db_session,
        title="Goripalayam Flyover",
        source_url="https://example.gov/1",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Goripalayam Flyover",
        source_url="https://example.gov/1",
        locality=loc,
    )
    db_session.commit()

    counts = bridge_to_ml(db_session, enabled=False)
    assert all(v == 0 for v in counts.values())
    assert db_session.scalar(select(func.count()).select_from(MLInfrastructureProject)) == 0
    assert db_session.scalar(select(func.count()).select_from(ProjectLocalityLink)) == 0

    # CLI --run with default config (include_approved_notices: false) exits 0 and prints message
    rc = run_cli(["--run"], session=db_session)
    assert rc == 0
    assert "bridge disabled in config.yaml" in capsys.readouterr().out
    assert db_session.scalar(select(func.count()).select_from(MLInfrastructureProject)) == 0


# 2. Enabled: only approved, non-synthetic, locality-linked, uniquely-matched rows copied
def test_enabled_bridge_copies_only_eligible_rows_and_handles_suffix(db_session: Session) -> None:
    loc = _get_locality(db_session, "Goripalayam")
    n1 = _add_notice(
        db_session,
        title="Goripalayam Flyover",
        source_url="https://example.gov/1",
        review_status="approved",
        locality_id=loc.id,
    )
    # Suffix case: app name starts with notice title (" (notice <id>)")
    n2 = _add_notice(
        db_session,
        title="Goripalayam Underpass",
        source_url="https://example.gov/2",
        review_status="approved",
        locality_id=loc.id,
    )
    # Pending notice should NOT be matched
    _add_notice(
        db_session,
        title="Pending Project",
        source_url="https://example.gov/3",
        review_status="pending",
        locality_id=loc.id,
    )

    _add_app_project(
        db_session,
        name="Goripalayam Flyover",
        source_url="https://example.gov/1",
        locality=loc,
        raw_text="Flyover civil works underway.",
    )
    _add_app_project(
        db_session,
        name=f"Goripalayam Underpass (notice {n2.id})",
        source_url="https://example.gov/2",
        locality=loc,
        raw_text="",  # Empty raw_text falls back to notice.title
    )
    _add_app_project(
        db_session,
        name="Pending Project",
        source_url="https://example.gov/3",
        locality=loc,
    )
    db_session.commit()

    counts = bridge_to_ml(db_session, enabled=True)
    assert counts["considered"] == 3
    assert counts["copied"] == 2
    assert counts["skipped_unmatched"] == 1
    assert counts["skipped_duplicates"] == 0

    ml_rows = list(
        db_session.scalars(
            select(MLInfrastructureProject).order_by(MLInfrastructureProject.id)
        ).all()
    )
    assert len(ml_rows) == 2
    assert ml_rows[0].source_authority == format_source_authority(n1.id)
    assert ml_rows[0].description == "Flyover civil works underway."
    assert ml_rows[0].estimated_cost_crores is None
    assert ml_rows[1].source_authority == format_source_authority(n2.id)
    assert ml_rows[1].description == "Goripalayam Underpass"

    # Exactly 1 locality link per bridged project with distance_km=0.0 and impact_weight=0.3
    links = list(db_session.scalars(select(ProjectLocalityLink)).all())
    assert len(links) == 2
    for link in links:
        assert link.locality_id == loc.id
        assert link.distance_km == pytest.approx(0.0)
        assert link.impact_weight == pytest.approx(0.3)


# 3. Every STAGE_MAP and TYPE_MAP entry maps correctly
@pytest.mark.parametrize(("app_stage", "expected_ml_stage"), list(STAGE_MAP.items()))
def test_every_stage_map_entry(
    db_session: Session,
    app_stage: str,
    expected_ml_stage: MLProjectStatus,
) -> None:
    loc = _get_locality(db_session, "Tallakulam")
    notice = _add_notice(
        db_session,
        title=f"Stage Test {app_stage}",
        source_url=f"https://example.gov/stage/{app_stage}",
        status=app_stage,
        locality_id=loc.id,
    )
    app_row = _add_app_project(
        db_session,
        name=f"Stage Test {app_stage}",
        source_url=f"https://example.gov/stage/{app_stage}",
        locality=loc,
        status=app_stage,
    )
    mapped = map_project(app_row, notice)
    assert mapped.status == expected_ml_stage


@pytest.mark.parametrize(("app_type", "expected_ml_type"), list(TYPE_MAP.items()))
def test_every_type_map_entry(
    db_session: Session,
    app_type: str,
    expected_ml_type: MLProjectType,
) -> None:
    loc = _get_locality(db_session, "Tallakulam")
    notice = _add_notice(
        db_session,
        title=f"Type Test {app_type}",
        source_url=f"https://example.gov/type/{app_type}",
        project_type=app_type,
        locality_id=loc.id,
    )
    app_row = _add_app_project(
        db_session,
        name=f"Type Test {app_type}",
        source_url=f"https://example.gov/type/{app_type}",
        locality=loc,
        project_type=app_type,
    )
    mapped = map_project(app_row, notice)
    assert mapped.project_type == expected_ml_type


def test_unmapped_type_falls_back_to_other(db_session: Session) -> None:
    loc = _get_locality(db_session, "Tallakulam")
    notice = _add_notice(
        db_session,
        title="Custom Category Project",
        source_url="https://example.gov/type/custom",
        project_type="spaceport",
        locality_id=loc.id,
    )
    app_row = _add_app_project(
        db_session,
        name="Custom Category Project",
        source_url="https://example.gov/type/custom",
        locality=loc,
        project_type="spaceport",
    )
    assert map_project(app_row, notice).project_type == MLProjectType.OTHER


# 4. Synthetic rows never copied even if matched
def test_synthetic_rows_never_copied_even_if_matched(db_session: Session) -> None:
    loc = _get_locality(db_session, "Anna Nagar")
    _add_notice(
        db_session,
        title="Synthetic Demo Project",
        source_url="https://example.gov/syn",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Synthetic Demo Project",
        source_url="https://example.gov/syn",
        locality=loc,
        is_synthetic=True,
    )
    db_session.commit()

    counts = bridge_to_ml(db_session, enabled=True)
    assert counts["considered"] == 0
    assert counts["copied"] == 0
    assert db_session.scalar(select(func.count()).select_from(MLInfrastructureProject)) == 0


# 5. Rows with no locality or no unique notice match are skipped and counted
def test_no_locality_and_ambiguous_notice_matches_skipped(db_session: Session) -> None:
    loc = _get_locality(db_session, "Sellur")

    # Row with no locality
    _add_notice(
        db_session,
        title="No Locality Project",
        source_url="https://example.gov/no-loc",
        review_status="approved",
    )
    _add_app_project(
        db_session,
        name="No Locality Project",
        source_url="https://example.gov/no-loc",
        locality=None,
    )

    # Row with 0 matching approved notices
    _add_app_project(
        db_session,
        name="Orphan App Project",
        source_url="https://example.gov/orphan",
        locality=loc,
    )

    # Row with 2 matching approved notices (ambiguous prefix match on same source_url)
    _add_notice(
        db_session,
        title="Sellur Road",
        source_url="https://example.gov/ambig",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_notice(
        db_session,
        title="Sellur Road Expansion",
        source_url="https://example.gov/ambig",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Sellur Road Expansion Phase 1",
        source_url="https://example.gov/ambig",
        locality=loc,
    )
    db_session.commit()

    counts = bridge_to_ml(db_session, enabled=True)
    assert counts["considered"] == 3
    assert counts["copied"] == 0
    assert counts["skipped_no_locality"] == 1
    assert counts["skipped_unmatched"] == 2
    assert db_session.scalar(select(func.count()).select_from(MLInfrastructureProject)) == 0


# 6. Name collision is skipped, not overwritten
def test_name_collision_skipped_not_overwritten(db_session: Session) -> None:
    loc = _get_locality(db_session, "Mattuthavani")
    existing_ml = MLInfrastructureProject(
        name="Mattuthavani IT Park",
        project_type=MLProjectType.IT_PARK,
        description="Original curated description",
        source_authority="Curated Seed",
        source_url="https://seed.example/1",
        status=MLProjectStatus.COMPLETED,
        announced_date=datetime.date(2020, 1, 1),
        latitude=loc.latitude,
        longitude=loc.longitude,
    )
    db_session.add(existing_ml)
    _add_notice(
        db_session,
        title="Mattuthavani IT Park",
        source_url="https://example.gov/collision",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Mattuthavani IT Park",
        source_url="https://example.gov/collision",
        locality=loc,
        raw_text="Should not overwrite",
    )
    db_session.commit()

    counts = bridge_to_ml(db_session, enabled=True)
    assert counts["copied"] == 0
    assert counts["skipped_duplicates"] == 1

    db_session.expire_all()
    reloaded = db_session.scalar(
        select(MLInfrastructureProject).where(MLInfrastructureProject.name == "Mattuthavani IT Park")
    )
    assert reloaded is not None
    assert reloaded.description == "Original curated description"
    assert reloaded.source_authority == "Curated Seed"


# 7. Idempotent: running twice copies nothing the second time
def test_bridge_is_idempotent_and_never_writes_app_table(db_session: Session) -> None:
    loc = _get_locality(db_session, "Vandiyur")
    _add_notice(
        db_session,
        title="Vandiyur Ring Road",
        source_url="https://example.gov/rr",
        review_status="approved",
        locality_id=loc.id,
        project_type="ring_road",
        status="on_hold",
    )
    _add_app_project(
        db_session,
        name="Vandiyur Ring Road",
        source_url="https://example.gov/rr",
        locality=loc,
        project_type="ring_road",
        status="on_hold",
    )
    db_session.commit()

    app_count_before = db_session.scalar(
        select(func.count()).select_from(AppInfrastructureProject)
    )

    first = bridge_to_ml(db_session, enabled=True)
    assert first["copied"] == 1
    assert first["skipped_duplicates"] == 0

    second = bridge_to_ml(db_session, enabled=True)
    assert second["copied"] == 0
    assert second["skipped_duplicates"] == 1

    # App table must be completely untouched
    app_count_after = db_session.scalar(
        select(func.count()).select_from(AppInfrastructureProject)
    )
    assert app_count_after == app_count_before == 1
    assert db_session.scalar(select(func.count()).select_from(MLInfrastructureProject)) == 1
    assert db_session.scalar(select(func.count()).select_from(ProjectLocalityLink)) == 1


# 8. With flag false, features for an existing locality are identical before and after
def test_disabled_bridge_leaves_ml_features_identical(db_session: Session) -> None:
    load_seed_projects(db_session)

    loc = _get_locality(db_session, "Goripalayam")
    _add_notice(
        db_session,
        title="Goripalayam New Flyover",
        source_url="https://example.gov/new-flyover",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Goripalayam New Flyover",
        source_url="https://example.gov/new-flyover",
        locality=loc,
    )
    db_session.commit()

    features_before = build_infrastructure_features(db_session)
    counts = bridge_to_ml(db_session, enabled=False)
    features_after = build_infrastructure_features(db_session)

    assert counts["copied"] == 0
    pd.testing.assert_frame_equal(features_before, features_after)


# 9. Config validation rejects non-boolean flag
def test_bridge_config_validates_bool(tmp_path: Path) -> None:
    bad_cfg = tmp_path / "bad.yaml"
    bad_cfg.write_text(
        "infra_bridge:\n  include_approved_notices: 'yes'\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="must be a boolean"):
        load_bridge_config(bad_cfg)


# 10. Blocked sample hosts are never copied; real official hosts remain eligible
def test_blocked_sample_hosts_skipped_and_real_host_eligible(db_session: Session) -> None:
    loc = _get_locality(db_session, "Goripalayam")

    # Blocked exact host
    _add_notice(
        db_session,
        title="Sample Fixture Flyover",
        source_url="https://example.madurai.gov.in/notices/sample-1",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Sample Fixture Flyover",
        source_url="https://example.madurai.gov.in/notices/sample-1",
        locality=loc,
    )

    # Blocked subdomain
    _add_notice(
        db_session,
        title="Sample Subdomain Notice",
        source_url="https://portal.example.madurai.gov.in/notices/sample-2",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Sample Subdomain Notice",
        source_url="https://portal.example.madurai.gov.in/notices/sample-2",
        locality=loc,
    )

    # Blocked example.invalid host
    _add_notice(
        db_session,
        title="Invalid Placeholder Notice",
        source_url="https://example.invalid/notices/3",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Invalid Placeholder Notice",
        source_url="https://example.invalid/notices/3",
        locality=loc,
    )

    # Real official host -> eligible
    real_notice = _add_notice(
        db_session,
        title="Official TN Highways Flyover",
        source_url="https://www.tn.gov.in/x",
        review_status="approved",
        locality_id=loc.id,
    )
    _add_app_project(
        db_session,
        name="Official TN Highways Flyover",
        source_url="https://www.tn.gov.in/x",
        locality=loc,
    )
    db_session.commit()

    counts = bridge_to_ml(db_session, enabled=True)
    assert counts["considered"] == 4
    assert counts["skipped_sample_source"] == 3
    assert counts["copied"] == 1

    ml_rows = list(db_session.scalars(select(MLInfrastructureProject)).all())
    assert len(ml_rows) == 1
    assert ml_rows[0].name == "Official TN Highways Flyover"
    assert ml_rows[0].source_authority == format_source_authority(real_notice.id)
    assert ml_rows[0].source_url == "https://www.tn.gov.in/x"


# 11. Sample notice (is_sample=True) is never bridged even on a non-blocked real host
def test_sample_flagged_notice_never_bridged_even_on_real_host(db_session: Session) -> None:
    loc = _get_locality(db_session, "Tallakulam")
    _add_notice(
        db_session,
        title="Sample On Real Host",
        source_url="https://www.tn.gov.in/real-looking-url",
        review_status="approved",
        locality_id=loc.id,
        is_sample=True,
    )
    _add_app_project(
        db_session,
        name="Sample On Real Host",
        source_url="https://www.tn.gov.in/real-looking-url",
        locality=loc,
    )
    db_session.commit()

    counts = bridge_to_ml(db_session, enabled=True)
    assert counts["considered"] == 1
    assert counts["copied"] == 0
    assert counts["skipped_sample_source"] == 1
    assert db_session.scalar(select(func.count()).select_from(MLInfrastructureProject)) == 0
