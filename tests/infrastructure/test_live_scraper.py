"""Fixture-based tests for LiveScraperNoticeSource (zero network calls)."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import httpx
import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
for _path in (ROOT_DIR, BACKEND_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

from app.db.base import Base  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.documents.pipeline import pdf_support_available  # noqa: E402
from backend.infrastructure.config import LiveScraperConfig  # noqa: E402
from backend.infrastructure.models import NoticeRecord, ReviewStatus, ScrapeRun  # noqa: E402
from backend.infrastructure.pipeline import run_cli, run_pipeline  # noqa: E402
from backend.infrastructure.sources.live_scraper import (  # noqa: E402
    LiveScraperNoticeSource,
    compile_keyword_patterns,
    evaluate_notice_relevance,
    parse_s3waas_notice_rows,
)

FIXTURE_HTML_PATH = (
    Path(__file__).resolve().parent / "fixtures" / "madurai_nic_announcements.html"
)
LISTING_URL = "https://madurai.nic.in/notice_category/announcements/"


def _make_pdf_bytes(text: str) -> bytes:
    pymupdf = pytest.importorskip("pymupdf", exc_type=ImportError)
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=200)
    page.insert_text((36, 72), text, fontsize=11)
    payload = doc.tobytes()
    doc.close()
    return payload


@pytest.fixture
def db_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        session.add(
            Locality(
                name="Goripalayam",
                latitude=9.9315,
                longitude=78.1310,
                zone_type="core",
            )
        )
        session.commit()
        yield session


def _build_mock_client(
    *,
    robots_status: int = 204,
    robots_body: str = "",
    listing_status: int = 200,
    listing_html: str | None = None,
    raise_timeout: bool = False,
    pdf_bytes_by_url: dict[str, bytes] | None = None,
) -> httpx.Client:
    html = listing_html if listing_html is not None else FIXTURE_HTML_PATH.read_text(encoding="utf-8")
    pdf_map = pdf_bytes_by_url or {}

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if raise_timeout:
            raise httpx.ReadTimeout("Simulated timeout", request=request)
        if url.endswith("/robots.txt"):
            return httpx.Response(robots_status, text=robots_body)
        if url == LISTING_URL:
            return httpx.Response(listing_status, text=html)
        if url in pdf_map:
            return httpx.Response(
                200,
                content=pdf_map[url],
                headers={"content-type": "application/pdf"},
            )
        return httpx.Response(404, text="Not Found")

    return httpx.Client(transport=httpx.MockTransport(handler))


def test_parse_s3waas_notice_rows_extracts_per_row_urls_and_rejects_listing_url() -> None:
    html = FIXTURE_HTML_PATH.read_text(encoding="utf-8")
    rows = parse_s3waas_notice_rows(html, LISTING_URL)
    assert len(rows) == 5

    # First 4 rows have distinct per-row PDF URLs (never the listing URL)
    per_row_urls = [r["source_url"] for r in rows[:4]]
    assert all(isinstance(u, str) and u.startswith("https://cdn.s3waas.gov.in/") for u in per_row_urls)
    assert len(set(per_row_urls)) == 4
    assert all(u != LISTING_URL for u in per_row_urls)

    # Row 5 pointed back to the listing URL, so parser rejects it (source_url=None)
    assert rows[4]["source_url"] is None
    assert rows[2]["start_date"] == datetime.date(2026, 12, 1)


def test_relevance_filter_keeps_infra_drops_recruitment_and_extracts_pdf_text() -> None:
    flyover_pdf_url = (
        "https://cdn.s3waas.gov.in/s3f5f8590cd58a54e94377e6ae2eded4d9/"
        "uploads/2026/12/goripalayam-flyover-tender.pdf"
    )
    drainage_pdf_url = (
        "https://cdn.s3waas.gov.in/s3f5f8590cd58a54e94377e6ae2eded4d9/"
        "uploads/2026/12/drainage-water-supply.pdf"
    )
    client = _build_mock_client(
        pdf_bytes_by_url={
            flyover_pdf_url: _make_pdf_bytes("Estimated project cost Rs 120 crore at Goripalayam."),
            drainage_pdf_url: _make_pdf_bytes("Drainage tender document."),
        }
    )
    cfg = LiveScraperConfig(
        category_urls=(LISTING_URL,),
        min_delay_seconds=0.0,
        extract_pdf_text=True,
    )
    source = LiveScraperNoticeSource(config=cfg, http_client=client)
    notices = source.fetch()

    assert len(notices) == 2
    assert source.last_stats.rows_fetched == 5
    assert source.last_stats.rows_kept == 2
    assert source.last_stats.rows_skipped_irrelevant == 2
    assert source.last_stats.rows_skipped_no_url == 1

    titles = [n.title for n in notices]
    assert any("Flyover" in t for t in titles)
    assert any("Drainage" in t for t in titles)
    assert not any("Panchayat Secretary" in t for t in titles)
    assert not any("Staff Nurse" in t for t in titles)

    # Per-row source_url, source_name, is_sample=False, and PDF snippet appended
    assert all(n.source_name == "madurai.nic.in" for n in notices)
    assert all(n.is_sample is False for n in notices)
    assert all(n.source_url != LISTING_URL for n in notices)
    assert len({n.source_url for n in notices}) == 2
    flyover_notice = next(n for n in notices if "Flyover" in n.title)
    assert "Rs 120 crore" in flyover_notice.raw_text


def test_pipeline_stages_pending_dedupes_on_rerun_and_keeps_unmatched_locality_null(
    db_session: Session,
) -> None:
    cfg = LiveScraperConfig(
        category_urls=(LISTING_URL,),
        min_delay_seconds=0.0,
        extract_pdf_text=False,
    )
    source1 = LiveScraperNoticeSource(config=cfg, http_client=_build_mock_client())
    stats1 = run_pipeline(db_session, source=source1)
    assert stats1.fetched == 2
    assert stats1.saved == 2
    assert stats1.skipped_duplicates == 0
    assert stats1.sample_notices == 0

    rows = list(db_session.scalars(select(NoticeRecord).order_by(NoticeRecord.id)).all())
    assert len(rows) == 2
    assert all(r.is_sample is False for r in rows)
    assert all(r.review_status == ReviewStatus.PENDING.value for r in rows)

    flyover_row = next(r for r in rows if "Flyover" in r.title)
    drainage_row = next(r for r in rows if "Drainage" in r.title)
    assert flyover_row.locality_id is not None
    assert drainage_row.locality_id is None

    # Re-run must deduplicate cleanly on (source_url, title)
    source2 = LiveScraperNoticeSource(config=cfg, http_client=_build_mock_client())
    stats2 = run_pipeline(db_session, source=source2)
    assert stats2.fetched == 2
    assert stats2.saved == 0
    assert stats2.skipped_duplicates == 2


def test_robots_disallow_timeout_and_http_error_return_cleanly_without_crashing(
    db_session: Session,
) -> None:
    cfg = LiveScraperConfig(
        category_urls=(LISTING_URL,),
        min_delay_seconds=0.0,
        extract_pdf_text=False,
    )

    # 1. robots.txt disallows /notice_category/
    robots_client = _build_mock_client(
        robots_status=200,
        robots_body="User-agent: *\nDisallow: /notice_category/\n",
    )
    src_robots = LiveScraperNoticeSource(config=cfg, http_client=robots_client)
    stats_robots = run_pipeline(db_session, source=src_robots)
    assert stats_robots.fetched == 0
    assert src_robots.last_stats.urls_blocked_by_robots == 1

    # 2. Timeout
    timeout_client = _build_mock_client(raise_timeout=True)
    src_timeout = LiveScraperNoticeSource(config=cfg, http_client=timeout_client)
    stats_timeout = run_pipeline(db_session, source=src_timeout)
    assert stats_timeout.fetched == 0

    # 3. HTTP 503 error on listing page
    err_client = _build_mock_client(listing_status=503)
    src_err = LiveScraperNoticeSource(config=cfg, http_client=err_client)
    stats_err = run_pipeline(db_session, source=src_err)
    assert stats_err.fetched == 0
    assert src_err.last_stats.urls_failed == 1


def test_rate_limiter_enforces_min_delay_seconds() -> None:
    sleeps: list[float] = []
    clock = [100.0]

    def fake_monotonic() -> float:
        return clock[0]

    def fake_sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    cfg = LiveScraperConfig(
        category_urls=(LISTING_URL,),
        min_delay_seconds=1.0,
        extract_pdf_text=False,
    )
    src = LiveScraperNoticeSource(
        config=cfg,
        http_client=_build_mock_client(),
        sleep_fn=fake_sleep,
        monotonic_fn=fake_monotonic,
    )
    src.fetch()
    # 2 requests (robots.txt + listing page) -> 1 sleep of 1.0s between them
    assert len(sleeps) == 1
    assert sleeps[0] == pytest.approx(1.0)


def test_cli_live_defaults_to_dry_run_and_stage_flag_persists(db_session: Session) -> None:
    cfg = LiveScraperConfig(
        category_urls=(LISTING_URL,),
        min_delay_seconds=0.0,
        extract_pdf_text=False,
    )

    # Default --source live -> dry-run (writes nothing)
    dry_source = LiveScraperNoticeSource(config=cfg, http_client=_build_mock_client())
    rc_dry = run_cli(["--source", "live"], session=db_session, source_override=dry_source)
    assert rc_dry == 0
    assert list(db_session.scalars(select(NoticeRecord)).all()) == []

    # Explicit --source live --stage -> persists 2 pending rows
    stage_source = LiveScraperNoticeSource(config=cfg, http_client=_build_mock_client())
    rc_stage = run_cli(
        ["--source", "live", "--stage"], session=db_session, source_override=stage_source
    )
    assert rc_stage == 0
    staged_rows = list(db_session.scalars(select(NoticeRecord)).all())
    assert len(staged_rows) == 2
    assert all(r.review_status == ReviewStatus.PENDING.value and not r.is_sample for r in staged_rows)


def test_prefilter_skips_blood_donation_camp_with_hospital_only_in_description() -> None:
    cfg = LiveScraperConfig()
    kw = compile_keyword_patterns(cfg.relevance_keywords)
    intent = compile_keyword_patterns(cfg.project_intent_keywords)

    result = evaluate_notice_relevance(
        title="Tentative Voluntary Blood Donation Camp Schedule 2026 to 2027",
        description="Voluntary blood donation camp schedule at Government Rajaji Hospital Madurai.",
        compiled_keywords=kw,
        compiled_intent_keywords=intent,
    )
    assert result is None


def test_prefilter_keeps_description_keyword_paired_with_project_intent_word() -> None:
    cfg = LiveScraperConfig()
    kw = compile_keyword_patterns(cfg.relevance_keywords)
    intent = compile_keyword_patterns(cfg.project_intent_keywords)

    result = evaluate_notice_relevance(
        title="Public Works Department District Circular",
        description="Sanction accorded for construction of new hospital building in Madurai.",
        compiled_keywords=kw,
        compiled_intent_keywords=intent,
    )
    assert result is not None
    assert "hospital" in result


def test_prefilter_keeps_relevance_keyword_in_title_alone() -> None:
    cfg = LiveScraperConfig()
    kw = compile_keyword_patterns(cfg.relevance_keywords)
    intent = compile_keyword_patterns(cfg.project_intent_keywords)

    result = evaluate_notice_relevance(
        title="Madurai Metro Phase 1 Public Consultation Notice",
        description="Stakeholder meeting scheduled at District Collectorate.",
        compiled_keywords=kw,
        compiled_intent_keywords=intent,
    )
    assert result == "metro"


def test_live_scraper_stages_rows_and_records_warning_when_pymupdf_missing(
    db_session: Session,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setitem(sys.modules, "pymupdf", None)
    pdf_support_available.cache_clear()
    try:
        cfg = LiveScraperConfig(
            category_urls=(LISTING_URL,),
            min_delay_seconds=0.0,
            extract_pdf_text=True,
        )
        source = LiveScraperNoticeSource(config=cfg, http_client=_build_mock_client())
        with caplog.at_level("WARNING"):
            stats = run_pipeline(db_session, source=source, dry_run=False, trigger="cli")

        assert stats.fetched == 2
        assert stats.saved == 2
        assert any("pymupdf" in rec.message.lower() for rec in caplog.records)

        run_row = db_session.scalar(select(ScrapeRun))
        assert run_row is not None
        assert run_row.errors_json is not None
        assert "pymupdf" in run_row.errors_json.lower()
    finally:
        pdf_support_available.cache_clear()
