"""Comprehensive pytest suite for Module 3: Infrastructure Notice Pipeline & Approval Promotion."""

from __future__ import annotations

import datetime
import importlib.util
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import Session

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for path in (PROJECT_ROOT, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.db.base import Base  # noqa: E402
from app.models.infrastructure_project import (  # noqa: E402
    InfrastructureProject,
    ProjectStageHistory,
)
from app.models.locality import Locality  # noqa: E402
from backend.infrastructure.config import InfrastructureIntelligenceConfig, load_config  # noqa: E402
from backend.infrastructure.extractor import (  # noqa: E402
    PROJECT_STATUS_KEYWORDS,
    PROJECT_TYPE_KEYWORDS,
    NoticeExtractor,
)
from backend.infrastructure.models import (  # noqa: E402
    NoticeRecord,
    ProjectStatus,
    ProjectType,
    ReviewStatus,
)
from backend.infrastructure.pipeline import get_approved_projects, run_pipeline  # noqa: E402
from backend.infrastructure.review_cli import run_cli  # noqa: E402
from backend.infrastructure.sources.base import NoticeSource, RawNotice  # noqa: E402
from backend.infrastructure.sources.live_scraper import LiveScraperNoticeSource  # noqa: E402
from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402


class InMemoryNoticeSource(NoticeSource):
    """Test helper source backed by an in-memory list of RawNotice objects."""

    def __init__(self, notices: list[RawNotice]) -> None:
        self._notices = list(notices)

    def fetch(self) -> list[RawNotice]:
        return list(self._notices)


@pytest.fixture
def config() -> InfrastructureIntelligenceConfig:
    return load_config(PROJECT_ROOT / "config.yaml")


@pytest.fixture
def extractor(config: InfrastructureIntelligenceConfig) -> NoticeExtractor:
    return NoticeExtractor.from_aliases_file(config.locality_aliases_path)


@pytest.fixture
def db_session() -> Session:
    """In-memory SQLite DB seeded with Module 2's 18 Madurai localities."""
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
                    coords_verified=bool(loc.get("coords_verified", False)),
                )
            )
        session.commit()
        yield session


# 1. Every ProjectType keyword (including bus_terminus mapping)
@pytest.mark.parametrize(
    ("expected_type", "keyword"),
    [
        (ptype, kw)
        for ptype, keywords in PROJECT_TYPE_KEYWORDS.items()
        for kw in keywords
    ],
)
def test_every_project_type_keyword(
    extractor: NoticeExtractor,
    expected_type: ProjectType,
    keyword: str,
) -> None:
    text_body = f"Official notice regarding {keyword} in Madurai."
    assert extractor.extract_project_type(text_body) == expected_type


# 2. Every ProjectStatus keyword (canonical 6-stage vocabulary)
@pytest.mark.parametrize(
    ("expected_status", "keyword"),
    [
        (status, kw)
        for status, keywords in PROJECT_STATUS_KEYWORDS.items()
        for kw in keywords
    ],
)
def test_every_project_status_keyword(
    extractor: NoticeExtractor,
    expected_status: ProjectStatus,
    keyword: str,
) -> None:
    text_body = f"Project update: work is currently {keyword} as per department circular."
    assert extractor.extract_status(text_body) == expected_status


# 3. Whole-word boundary check: "probably", "problem", "robust" must NOT trigger FLYOVER
@pytest.mark.parametrize("word", ["probably", "problem", "robust", "ROBUST", "Problematic"])
def test_rob_substrings_do_not_trigger_flyover(extractor: NoticeExtractor, word: str) -> None:
    text_body = f"The committee will {word} review this matter next week."
    assert extractor.extract_project_type(text_body) is None


# 4. Alias and case-insensitive locality matching
@pytest.mark.parametrize(
    ("mention", "expected_canonical"),
    [
        ("kk nagar", "K.K. Nagar"),
        ("K. K. NAGAR", "K.K. Nagar"),
        ("thallakulam", "Tallakulam"),
        ("ARAPPALAYAM", "Arapalayam"),
        ("ss colony", "S.S. Colony"),
        ("y. othakadai", "Othakadai"),
        ("tiruparankundram", "Thiruparankundram"),
        ("MGR Bus Stand", "Mattuthavani"),
        ("கோரிப்பாளையம்", "Goripalayam"),
        ("தல்லாகுளம்", "Tallakulam"),
    ],
)
def test_alias_and_case_insensitive_locality_matching(
    extractor: NoticeExtractor,
    mention: str,
    expected_canonical: str,
) -> None:
    text_body = f"Department notice for infrastructure works near {mention} ward."
    assert extractor.extract_locality(text_body) == expected_canonical


# 5. Earliest-mention locality rule (and tie-breaking to longer alias)
def test_earliest_mention_locality_rule(extractor: NoticeExtractor) -> None:
    tallakulam_first = (
        "The corridor starts at Tallakulam and later connects to Goripalayam Junction."
    )
    goripalayam_first = (
        "The corridor starts at Goripalayam and later connects to Tallakulam."
    )

    assert extractor.extract_locality(tallakulam_first) == "Tallakulam"
    assert extractor.extract_locality(goripalayam_first) == "Goripalayam"


def test_locality_tie_breaks_to_longer_alias() -> None:
    custom_extractor = NoticeExtractor(
        {
            "ShortLoc": ["Anna"],
            "Anna Nagar": ["Anna Nagar"],
        }
    )
    text_body = "Road upgrade in Anna Nagar begins next month."
    assert custom_extractor.extract_locality(text_body) == "Anna Nagar"


# 6. Low-confidence notice saved as pending in infrastructure_notices
def test_low_confidence_notice_saved_as_pending(
    db_session: Session,
    config: InfrastructureIntelligenceConfig,
) -> None:
    low_conf_notice = RawNotice(
        title="General Ward Consultation",
        source_url="https://example.madurai.gov.in/notices/low-conf-1",
        raw_text="Residents in Tallakulam will probably discuss a robust solution to a local problem.",
        published_date=datetime.date(2025, 9, 1),
    )
    stats = run_pipeline(
        db_session,
        source=InMemoryNoticeSource([low_conf_notice]),
        config=config,
    )

    assert stats.fetched == 1
    assert stats.extracted == 1
    assert stats.flagged_low_confidence == 1
    assert stats.skipped_duplicates == 0
    assert stats.saved == 1

    saved = db_session.scalar(select(NoticeRecord))
    assert saved is not None
    assert saved.project_type is None
    assert saved.status is None
    assert saved.locality is not None and saved.locality.name == "Tallakulam"
    assert saved.confidence == pytest.approx(0.45)  # 1.0 - 0.35 (type) - 0.20 (status)
    assert saved.confidence < config.confidence_threshold
    assert saved.review_status == ReviewStatus.PENDING.value


# 7. Pipeline NEVER writes to infrastructure_projects and skips duplicates on second run
def test_pipeline_never_writes_to_infrastructure_projects_and_skips_duplicates(
    db_session: Session,
    config: InfrastructureIntelligenceConfig,
) -> None:
    first_stats = run_pipeline(db_session, config=config)
    assert first_stats.fetched == 8
    assert first_stats.saved == 8
    assert first_stats.skipped_duplicates == 0
    assert first_stats.flagged_low_confidence >= 1

    # Staging table has 8 pending notices; canonical table must still have 0 rows
    notices = list(db_session.scalars(select(NoticeRecord)).all())
    assert len(notices) == 8
    assert all(n.review_status == ReviewStatus.PENDING.value for n in notices)

    project_count = db_session.scalar(select(func.count()).select_from(InfrastructureProject))
    assert project_count == 0

    # Second run skips all 8 as duplicates
    second_stats = run_pipeline(db_session, config=config)
    assert second_stats.fetched == 8
    assert second_stats.saved == 0
    assert second_stats.extracted == 0
    assert second_stats.skipped_duplicates == 8
    assert db_session.scalar(select(func.count()).select_from(InfrastructureProject)) == 0


# 8. Approve promotes notice into infrastructure_projects with is_synthetic=False, provenance_status="unverified"
def test_approve_promotes_notice_into_infrastructure_projects(
    db_session: Session,
    config: InfrastructureIntelligenceConfig,
) -> None:
    notices = [
        RawNotice(
            title="Goripalayam Flyover Construction Notice",
            source_url="https://example.madurai.gov.in/n/1",
            raw_text="Flyover at Goripalayam is under construction.",
        ),
        RawNotice(
            title="Mattuthavani IT Park Pending Notice",
            source_url="https://example.madurai.gov.in/n/2",
            raw_text="IT park at Mattuthavani is announced.",
        ),
        RawNotice(
            title="Arapalayam Bus Terminal Rejected Notice",
            source_url="https://example.madurai.gov.in/n/3",
            raw_text="Bus terminal at Arapalayam has tender floated.",
        ),
    ]
    run_pipeline(db_session, source=InMemoryNoticeSource(notices), config=config)

    staged = list(db_session.scalars(select(NoticeRecord).order_by(NoticeRecord.id)).all())
    assert len(staged) == 3
    assert staged[2].project_type == ProjectType.BUS_TERMINUS.value
    assert staged[2].status == ProjectStatus.TENDERED.value

    # Initially nothing is approved in infrastructure_projects
    assert get_approved_projects(db_session) == []

    # Approve #1, leave #2 pending, reject #3
    assert run_cli(["approve", str(staged[0].id)], session=db_session, config=config) == 0
    assert run_cli(["reject", str(staged[2].id)], session=db_session, config=config) == 0

    db_session.expire_all()
    approved_notice = db_session.get(NoticeRecord, staged[0].id)
    rejected_notice = db_session.get(NoticeRecord, staged[2].id)
    assert approved_notice is not None and approved_notice.review_status == "approved"
    assert rejected_notice is not None and rejected_notice.review_status == "rejected"

    approved_projects = get_approved_projects(db_session)
    assert len(approved_projects) == 1
    proj = approved_projects[0]
    assert proj.name == "Goripalayam Flyover Construction Notice"
    assert proj.project_type == ProjectType.FLYOVER.value
    assert proj.status == ProjectStatus.UNDER_CONSTRUCTION.value
    assert proj.locality_id == staged[0].locality_id
    assert proj.is_synthetic is False
    assert proj.is_verified is False
    assert proj.provenance_status == "unverified"
    assert proj.impact_radius_km == pytest.approx(config.impact_defaults.impact_radius_km)
    assert proj.impact_strength == pytest.approx(config.impact_defaults.impact_strength)
    assert proj.confidence == pytest.approx(1.0)
    assert proj.raw_text == notices[0].raw_text

    # Stage transition recorded in project_stage_histories
    transitions = list(
        db_session.scalars(
            select(ProjectStageHistory).where(ProjectStageHistory.project_id == proj.id)
        ).all()
    )
    assert len(transitions) == 1
    assert transitions[0].stage == ProjectStatus.UNDER_CONSTRUCTION.value
    assert transitions[0].provenance_status == "unverified"

    # Locality filter works on infrastructure_projects
    goripalayam_id = staged[0].locality_id
    mattuthavani_id = staged[1].locality_id
    assert [p.id for p in get_approved_projects(db_session, locality_id=goripalayam_id)] == [proj.id]
    assert get_approved_projects(db_session, locality_id=mattuthavani_id) == []


# 9. Approve refuses when locality_id is null
def test_approve_refuses_when_locality_id_is_null(
    db_session: Session,
    config: InfrastructureIntelligenceConfig,
    capsys: pytest.CaptureFixture[str],
) -> None:
    no_locality_notice = RawNotice(
        title="Unlocated Madurai Flyover Notice",
        source_url="https://example.madurai.gov.in/n/no-loc",
        raw_text="A new flyover has been announced in the district.",
    )
    run_pipeline(db_session, source=InMemoryNoticeSource([no_locality_notice]), config=config)

    staged = db_session.scalar(select(NoticeRecord))
    assert staged is not None
    assert staged.locality_id is None

    rc = run_cli(["approve", str(staged.id)], session=db_session, config=config)
    stderr = capsys.readouterr().err
    assert rc == 1
    assert "locality_id is null" in stderr

    db_session.expire_all()
    reloaded = db_session.get(NoticeRecord, staged.id)
    assert reloaded is not None and reloaded.review_status == ReviewStatus.PENDING.value
    assert db_session.scalar(select(func.count()).select_from(InfrastructureProject)) == 0


# 10. Stage remap migration logic on a small in-memory DB
def test_stage_remap_migration_logic_on_in_memory_db() -> None:
    migration_path = (
        BACKEND_DIR
        / "alembic"
        / "versions"
        / "9c4a1e2f7b10_add_infrastructure_notices_and_stage_vocab.py"
    )
    spec = importlib.util.spec_from_file_location("stage_remap_migration", migration_path)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)

    engine = create_engine("sqlite:///:memory:")
    with engine.begin() as conn:
        conn.execute(
            text(
                "CREATE TABLE infrastructure_projects ("
                "id INTEGER PRIMARY KEY, status VARCHAR(32) NOT NULL)"
            )
        )
        conn.execute(
            text(
                "CREATE TABLE project_stage_histories ("
                "id INTEGER PRIMARY KEY, project_id INTEGER NOT NULL, "
                "stage VARCHAR(32) NOT NULL, effective_from DATE NOT NULL)"
            )
        )
        conn.execute(
            text(
                "INSERT INTO infrastructure_projects (id, status) VALUES "
                "(1, 'proposed'), (2, 'approved'), (3, 'tender_floated'), "
                "(4, 'delayed'), (5, 'cancelled'), (6, 'on_hold')"
            )
        )
        conn.execute(
            text(
                "INSERT INTO project_stage_histories (id, project_id, stage, effective_from) VALUES "
                "(1, 1, 'proposed', '2021-01-01'), "
                "(2, 1, 'approved', '2022-01-01'), "
                "(3, 2, 'tender_floated', '2022-06-01'), "
                "(4, 3, 'delayed', '2023-01-01'), "
                "(5, 4, 'cancelled', '2023-05-01'), "
                "(6, 5, 'on_hold', '2023-08-01')"
            )
        )

        module.remap_stage_values(conn)

        proj_statuses = dict(
            conn.execute(text("SELECT id, status FROM infrastructure_projects")).fetchall()
        )
        assert proj_statuses == {
            1: "announced",
            2: "announced",
            3: "tendered",
            4: "on_hold",
            5: "cancelled",
            6: "on_hold",
        }

        hist_stages = dict(
            conn.execute(text("SELECT id, stage FROM project_stage_histories")).fetchall()
        )
        assert hist_stages == {
            1: "announced",
            2: "announced",
            3: "tendered",
            4: "on_hold",
            5: "cancelled",
            6: "on_hold",
        }

        # Duplicate (project_id, effective_from) must raise RuntimeError before remapping
        conn.execute(
            text(
                "INSERT INTO project_stage_histories (id, project_id, stage, effective_from) "
                "VALUES (7, 1, 'proposed', '2021-01-01')"
            )
        )
        with pytest.raises(RuntimeError, match="duplicate"):
            module.remap_stage_values(conn)


# 11. Config validation, live scraper stub, and review CLI list/show
def test_config_validation_rejects_invalid_threshold(tmp_path: Path) -> None:
    bad_cfg = tmp_path / "bad_config.yaml"
    bad_cfg.write_text(
        "infrastructure_intelligence:\n"
        "  confidence_threshold: 1.5\n"
        "  fixtures_dir: data/fixtures/gov_notices\n"
        "  locality_aliases_path: backend/infrastructure/locality_aliases.yaml\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="between 0.0 and 1.0"):
        load_config(bad_cfg)


def test_live_scraper_raises_not_implemented() -> None:
    scraper = LiveScraperNoticeSource()
    with pytest.raises(NotImplementedError):
        scraper.fetch()


def test_review_cli_list_and_show(
    db_session: Session,
    config: InfrastructureIntelligenceConfig,
    capsys: pytest.CaptureFixture[str],
) -> None:
    run_pipeline(db_session, config=config)
    assert run_cli(["list"], session=db_session, config=config) == 0
    list_out = capsys.readouterr().out
    assert "Total notices: 8" in list_out

    first_row = db_session.scalar(select(NoticeRecord).order_by(NoticeRecord.id))
    assert first_row is not None
    assert run_cli(["show", str(first_row.id)], session=db_session, config=config) == 0
    show_out = capsys.readouterr().out
    assert first_row.title in show_out


# 12. Sample-flag ingestion, persistence, and approval refusal
def test_fixture_source_sets_is_sample_flag_correctly(tmp_path: Path) -> None:
    from backend.infrastructure.sources.fixture_source import FixtureNoticeSource

    sample_file = tmp_path / "01_sample.txt"
    sample_file.write_text(
        "# SAMPLE DATA - NOT AN OFFICIAL GOVERNMENT NOTICE\n"
        "TITLE: Sample Flyover\n"
        "SOURCE_URL: https://www.tn.gov.in/sample\n"
        "---\n"
        "Flyover at Goripalayam is under construction.\n",
        encoding="utf-8",
    )
    real_file = tmp_path / "02_real.txt"
    real_file.write_text(
        "TITLE: Official Flyover\n"
        "SOURCE_URL: https://www.tn.gov.in/official\n"
        "---\n"
        "Flyover at Tallakulam is under construction.\n",
        encoding="utf-8",
    )

    notices = FixtureNoticeSource(tmp_path).fetch()
    assert len(notices) == 2
    assert notices[0].title == "Sample Flyover"
    assert notices[0].is_sample is True
    assert "SAMPLE DATA" not in notices[0].raw_text

    assert notices[1].title == "Official Flyover"
    assert notices[1].is_sample is False


def test_pipeline_stores_is_sample_and_approve_refuses_sample_notice(
    db_session: Session,
    config: InfrastructureIntelligenceConfig,
    capsys: pytest.CaptureFixture[str],
) -> None:
    notices = [
        RawNotice(
            title="Sample Notice Flyover",
            source_url="https://www.tn.gov.in/s1",
            raw_text="Flyover at Goripalayam is under construction.",
            is_sample=True,
        ),
        RawNotice(
            title="Real Notice Flyover",
            source_url="https://www.tn.gov.in/r1",
            raw_text="Flyover at Tallakulam is under construction.",
            is_sample=False,
        ),
    ]
    stats = run_pipeline(db_session, source=InMemoryNoticeSource(notices), config=config)
    assert stats.saved == 2
    assert stats.sample_notices == 1

    rows = list(db_session.scalars(select(NoticeRecord).order_by(NoticeRecord.id)).all())
    assert rows[0].is_sample is True
    assert rows[1].is_sample is False

    # Approving a sample notice must be refused and leave review_status unchanged
    rc = run_cli(["approve", str(rows[0].id)], session=db_session, config=config)
    err = capsys.readouterr().err
    assert rc != 0
    assert f"Notice {rows[0].id} is sample data and cannot be approved." in err

    db_session.expire_all()
    reloaded = db_session.get(NoticeRecord, rows[0].id)
    assert reloaded is not None and reloaded.review_status == ReviewStatus.PENDING.value
    assert db_session.scalar(select(func.count()).select_from(InfrastructureProject)) == 0
