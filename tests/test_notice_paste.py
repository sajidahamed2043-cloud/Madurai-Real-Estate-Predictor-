"""Tests for offline paste-assisted real infrastructure notice ingestion."""

from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.db.base import Base  # noqa: E402
from app.models.infrastructure_project import InfrastructureProject  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.infrastructure import paste_ingest as np_mod  # noqa: E402
from backend.infrastructure.models import NoticeRecord, ReviewStatus  # noqa: E402
from scripts import ingest_notice_paste as cli_mod  # noqa: E402

FIXTURES_DIR = PROJECT_ROOT / "tests" / "fixtures" / "paste"

SAMPLE_LOCALITIES: tuple[tuple[str, str, float, float], ...] = (
    ("Simmakkal", "urban_core", 9.9260, 78.1210),
    ("Mattuthavani", "suburban", 9.9440, 78.1560),
    ("Thiruparankundram", "suburban", 9.8820, 78.0710),
    ("Anna Nagar", "urban_core", 9.9270, 78.1460),
    ("Tallakulam", "urban_core", 9.9350, 78.1330),
    ("Goripalayam", "urban_core", 9.9300, 78.1290),
    ("Sellur", "urban_core", 9.9370, 78.1150),
    ("K.K. Nagar", "urban_core", 9.9380, 78.1450),
)


def _init_temp_db(db_file: Path) -> sessionmaker[Session]:
    engine = create_engine(f"sqlite:///{db_file.as_posix()}")
    Base.metadata.create_all(bind=engine)
    NoticeRecord.__table__.create(bind=engine, checkfirst=True)
    SessionMaker = sessionmaker(bind=engine)
    with SessionMaker() as db:
        for name, zone, lat, lng in SAMPLE_LOCALITIES:
            db.add(Locality(name=name, zone_type=zone, latitude=lat, longitude=lng))
        db.commit()
    return SessionMaker


def test_fixture_parsing_relevance_overrides_flags_dedup_and_summary_cap() -> None:
    text = (FIXTURES_DIR / "notices_fake.txt").read_text(encoding="utf-8")
    res = np_mod.parse_notice_paste_text(text)

    # 3 ready notices, 4 review_needed, 2 irrelevant dropped, 1 in-batch duplicate dropped
    assert len(res.ready_rows) == 3
    assert len(res.review_rows) == 4
    assert res.dropped_irrelevant == 2
    assert res.duplicates_dropped == 1
    assert res.non_official_flagged == 1
    assert res.has_blocked_or_placeholder_host is False

    r1, r2, r3 = res.ready_rows
    # Notice 1: file defaults + summary truncated to <= 300 chars + provenance in source_name
    assert r1.locality == "Simmakkal"
    assert r1.project_type == "drainage"
    assert r1.stage == "tendered"
    assert r1.published_date == "2026-12-01"
    assert r1.source_url == "https://madurai.nic.in/notice/fake-test-fixture-01"
    assert "pasted manually" in r1.source_name
    assert r1.flags == ()
    assert len(r1.summary) <= 300

    # Notice 2: per-block overrides (# source_url, # source_name, # published_date, # locality_hint)
    assert r2.locality == "Mattuthavani"
    assert r2.project_type == "flyover"
    assert r2.stage == "under_construction"
    assert r2.published_date == "2026-12-02"
    assert r2.source_url == "https://maduraicorporation.gov.in/tenders/fake-test-fixture-02"
    assert r2.flags == ()

    # Notice 3: non-official domain flagged (not blocked) + fuzzy locality ("Tiruparankundram")
    assert r3.locality == "Thiruparankundram"
    assert r3.project_type == "bus_terminus"
    assert r3.stage == "completed"
    assert r3.flags == ("non_official_source",)

    # Review reasons cover conflicting stage, missing stage, http:// rejection, and unmatched locality
    reasons = [r.reason for r in res.review_rows]
    assert any("conflicting stage keywords" in r for r in reasons)
    assert any("no stage keywords matched" in r for r in reasons)
    assert any("https:// scheme" in r for r in reasons)
    assert any("Locality not matched" in r for r in reasons)


@pytest.mark.parametrize(
    ("phrase", "expected_stage"),
    [
        ("Corporation invites tenders for new storm water drain in Simmakkal.", "tendered"),
        ("Foundation stone laid and work commenced for Simmakkal flyover.", "under_construction"),
        ("New bus stand terminal in Simmakkal was inaugurated today.", "completed"),
        ("Proposed ring road link near Simmakkal will be taken up next year.", "announced"),
        ("Flyover widening work in Simmakkal is on hold pending utility shifting.", "on_hold"),
        ("Earlier tender for Simmakkal footbridge stands cancelled and withdrawn.", "cancelled"),
    ],
)
def test_each_configured_stage_keyword_mapping(phrase: str, expected_stage: str) -> None:
    text = (
        "# source_url=https://madurai.nic.in/notice/fake-stage-test\n"
        "Infrastructure road and flyover notice in Simmakkal\n"
        f"{phrase}\n"
    )
    res = np_mod.parse_notice_paste_text(text)
    assert len(res.ready_rows) == 1
    assert res.ready_rows[0].stage == expected_stage


def test_short_locality_whole_token_matches_but_similar_word_rejected() -> None:
    # "Sellur" (6 chars) matches when present as a whole token
    ok_text = (
        "# source_url=https://madurai.nic.in/notice/fake-sellur-ok\n"
        "Storm water drainage upgrade in Sellur ward\n"
        "Madurai Corporation invites tenders for storm water drainage works in Sellur.\n"
    )
    ok_res = np_mod.parse_notice_paste_text(ok_text)
    assert len(ok_res.ready_rows) == 1
    assert ok_res.ready_rows[0].locality == "Sellur"

    # "seller" / "cellar" must NOT fuzzy-match "Sellur"
    bad_text = (
        "# source_url=https://madurai.nic.in/notice/fake-sellur-fp\n"
        "Storm water drainage upgrade near cellar market\n"
        "Madurai Corporation invites tenders for storm water drainage works near cellar vendor zone.\n"
    )
    bad_res = np_mod.parse_notice_paste_text(bad_text)
    assert len(bad_res.ready_rows) == 0
    assert len(bad_res.review_rows) == 1
    assert "Locality not matched" in bad_res.review_rows[0].reason


@pytest.mark.parametrize(
    "bad_url",
    [
        "https://example.invalid/notice/1",
        "https://example.madurai.gov.in/notice/2",
        "https://example.com/notice/3",
        "https://portal.test/notice/4",
        "https://localhost/notice/5",
        "https://127.0.0.1/notice/6",
    ],
)
def test_blocked_and_placeholder_hosts_rejected_and_refused_on_commit(
    bad_url: str, tmp_path: Path
) -> None:
    paste_file = tmp_path / "bad_host.txt"
    paste_file.write_text(
        f"# source_url={bad_url}\n"
        "Road widening project in Simmakkal\n"
        "Highways department invites tenders for road widening in Simmakkal.\n"
        "---\n"
        "# source_url=https://madurai.nic.in/notice/fake-valid-alongside-bad\n"
        "Flyover construction in Mattuthavani\n"
        "Highways department invites tenders for flyover construction in Mattuthavani.\n",
        encoding="utf-8",
    )
    db_file = tmp_path / "temp_test.db"
    SessionMaker = _init_temp_db(db_file)
    out_dir = tmp_path / "out"

    rc = cli_mod.main(
        [
            str(paste_file),
            "--out-dir",
            str(out_dir),
            "--db-path",
            str(db_file),
            "--commit",
        ]
    )
    assert rc != 0

    # Zero rows staged because --commit refused the entire batch due to the bad host
    with SessionMaker() as db:
        staged = db.scalars(select(NoticeRecord)).all()
        assert len(staged) == 0


def test_privacy_stripping_across_csvs_stdout_and_staged_db(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    db_file = tmp_path / "temp_privacy.db"
    SessionMaker = _init_temp_db(db_file)
    out_dir = tmp_path / "exported"

    rc = cli_mod.main(
        [
            str(FIXTURES_DIR / "notices_fake.txt"),
            "--out-dir",
            str(out_dir),
            "--db-path",
            str(db_file),
            "--commit",
        ]
    )
    assert rc == 0

    captured = capsys.readouterr()
    ready_csv = (out_dir / "notices_ready.csv").read_text(encoding="utf-8")
    review_csv = (out_dir / "notices_review_needed.csv").read_text(encoding="utf-8")

    with SessionMaker() as db:
        db_rows = db.scalars(select(NoticeRecord)).all()
        db_text = "\n".join(
            f"{r.title}\n{r.source_name}\n{r.raw_text}" for r in db_rows
        )

    combined_surface = "\n".join([captured.out, captured.err, ready_csv, review_csv, db_text])

    forbidden_tokens = [
        "Fake Officer R. Rajesh",
        "98765 43210",
        "9876543210",
        "0452-2530521",
        "9123456789",
        "fake.officer@madurai-demo.org",
        "https://tracking-fake.org/session/998877",
        "Superintending Engineer",
    ]
    for tok in forbidden_tokens:
        assert tok not in combined_surface, f"Sensitive token leaked: {tok!r}"


def test_dry_run_writes_nothing_then_commit_stages_pending_backs_up_and_dedups_existing(
    tmp_path: Path,
) -> None:
    db_file = tmp_path / "throwaway_notices.db"
    SessionMaker = _init_temp_db(db_file)
    out_dir = tmp_path / "exported"

    # 1. Default dry-run: writes CSVs only, zero DB rows, zero .bak files
    rc_dry = cli_mod.main(
        [
            str(FIXTURES_DIR / "notices_fake.txt"),
            "--out-dir",
            str(out_dir),
            "--db-path",
            str(db_file),
        ]
    )
    assert rc_dry == 0
    assert (out_dir / "notices_ready.csv").is_file()
    assert (out_dir / "notices_review_needed.csv").is_file()
    assert list(tmp_path.glob("throwaway_notices.db.bak.*")) == []

    with SessionMaker() as db:
        assert db.scalars(select(NoticeRecord)).all() == []
        assert db.scalars(select(InfrastructureProject)).all() == []

    # Verify ready CSV headers match specification
    with (out_dir / "notices_ready.csv").open("r", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        assert reader.fieldnames == [
            "title",
            "project_type",
            "stage",
            "locality",
            "published_date",
            "source_url",
            "source_name",
            "flags",
        ]
        ready_dicts = list(reader)
    assert len(ready_dicts) == 3

    # 2. Explicit --commit: creates timestamped backup, stages 3 PENDING notices (is_sample=False), never approves
    rc_commit = cli_mod.main(
        [
            str(FIXTURES_DIR / "notices_fake.txt"),
            "--out-dir",
            str(out_dir),
            "--db-path",
            str(db_file),
            "--commit",
        ]
    )
    assert rc_commit == 0
    backups = list(tmp_path.glob("throwaway_notices.db.bak.*"))
    assert len(backups) == 1

    with SessionMaker() as db:
        staged = db.scalars(select(NoticeRecord).order_by(NoticeRecord.id)).all()
        assert len(staged) == 3
        cfg = np_mod.load_notice_paste_config()
        for rec in staged:
            assert rec.review_status == ReviewStatus.PENDING.value
            assert rec.is_sample is False
            assert "pasted manually" in rec.source_name
            assert rec.locality_id is not None
            assert len(rec.raw_text) <= cfg.max_raw_text_chars
        # Never auto-approved into infrastructure_projects
        assert db.scalars(select(InfrastructureProject)).all() == []

    # 3. Re-running against the same DB deduplicates all 3 already-staged notices
    rc_second = cli_mod.main(
        [
            str(FIXTURES_DIR / "notices_fake.txt"),
            "--out-dir",
            str(out_dir),
            "--db-path",
            str(db_file),
        ]
    )
    assert rc_second == 0
    with (out_dir / "notices_ready.csv").open("r", encoding="utf-8") as fh:
        second_rows = list(csv.DictReader(fh))
    assert second_rows == []


def test_staged_row_all_db_columns_store_only_sanitized_text_capped_by_max_raw_text_chars(
    tmp_path: Path,
) -> None:
    """Ensure NoticeRecord.raw_text and every other DB column store only sanitized text, capped at max_raw_text_chars."""
    long_clean_clause = (
        "Reinforced concrete storm water drainage culvert and carriageway widening works in Simmakkal ward. "
    )
    raw_input = (
        "# source_url=https://madurai.nic.in/notice/fake-raw-text-audit-01\n"
        "# source_name=Madurai Corporation Engineering Wing (FAKE)\n"
        "# published_date=2026-12-05\n"
        "Storm water drainage and road widening tender in Simmakkal https://body-url-leak.org/track/777\n"
        "Madurai City Municipal Corporation invites tenders for storm water drainage works in Simmakkal. "
        "Queries before bid opening at hidden.inline@madurai-demo.org or +91 97890 11223 or 0452-2334455 will be logged.\n"
        "Inline mobile +91 98421 55667 and landline 0452-2445566 and email inline.leak@madurai-demo.org must vanish.\n"
        "Nodal Officer: Er. K. Subramanian\n"
        "Contact Phone: 98421-55667 | Email: officer.leak@madurai-demo.org\n"
        "Signature: Sd/- Chief Engineer\n"
        + (long_clean_clause * 25)
    )

    cfg = np_mod.load_notice_paste_config()
    parsed = np_mod.parse_notice_paste_text(raw_input, config=cfg)
    assert len(parsed.ready_rows) == 1
    ready_row = parsed.ready_rows[0]

    assert len(ready_row.summary) <= cfg.max_summary_chars
    assert len(ready_row.sanitized_text) <= cfg.max_raw_text_chars
    assert len(ready_row.sanitized_text) == cfg.max_raw_text_chars

    db_file = tmp_path / "audit_columns.db"
    SessionMaker = _init_temp_db(db_file)
    with SessionMaker() as db:
        staged_ids, _ = np_mod.commit_ready_notices(db, parsed, config=cfg)
        assert len(staged_ids) == 1
        rec = db.get(NoticeRecord, staged_ids[0])
        assert rec is not None

        # NoticeRecord.raw_text must equal the exact capped sanitized text
        assert rec.raw_text == ready_row.sanitized_text
        assert len(rec.raw_text) <= cfg.max_raw_text_chars

        forbidden = [
            "97890 11223",
            "9789011223",
            "0452-2334455",
            "hidden.inline@madurai-demo.org",
            "98421 55667",
            "98421-55667",
            "9842155667",
            "0452-2445566",
            "inline.leak@madurai-demo.org",
            "officer.leak@madurai-demo.org",
            "Er. K. Subramanian",
            "Chief Engineer",
            "Sd/-",
            "https://body-url-leak.org/track/777",
            "body-url-leak.org",
        ]

        # Check summary, title, raw_text, and EVERY DB column on NoticeRecord
        surfaces_to_check: dict[str, str] = {
            "ready_row.summary": ready_row.summary,
            "ready_row.title": ready_row.title,
            "ready_row.sanitized_text": ready_row.sanitized_text,
        }
        for col in NoticeRecord.__table__.columns:
            val = getattr(rec, col.name)
            surfaces_to_check[f"NoticeRecord.{col.name}"] = "" if val is None else str(val)

        for field_label, content in surfaces_to_check.items():
            for token in forbidden:
                assert token not in content, (
                    f"Personal/unsanitized token {token!r} leaked into {field_label}"
                )

