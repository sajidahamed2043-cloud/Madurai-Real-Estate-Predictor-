"""Module 3 infrastructure notice ingestion pipeline and approved-project query.

The pipeline writes ONLY to the staging table ``infrastructure_notices`` (``NoticeRecord``).
Approved notices are promoted to ``infrastructure_projects`` exclusively via ``review_cli.py approve``.
"""

from __future__ import annotations

import argparse
import datetime
import json
import logging
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from sqlalchemy import and_, select
from sqlalchemy.orm import Session

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.models.infrastructure_project import InfrastructureProject  # noqa: E402
from app.models.locality import Locality  # noqa: E402

from .config import InfrastructureIntelligenceConfig, load_config
from .extractor import NoticeExtractor
from .models import NoticeRecord, ReviewStatus, ScrapeRun
from .sources.base import NoticeSource
from .sources.fixture_source import FixtureNoticeSource
from .sources.live_scraper import LiveScraperNoticeSource

logger = logging.getLogger("madurai_land_intelligence.infrastructure.pipeline")


@dataclass(frozen=True)
class PipelineStats:
    """Summary counts emitted by a single pipeline run."""

    fetched: int = 0
    extracted: int = 0
    flagged_low_confidence: int = 0
    skipped_duplicates: int = 0
    saved: int = 0
    sample_notices: int = 0


def ensure_tables(session: Session) -> None:
    """Create the ``infrastructure_notices`` and ``scrape_runs`` tables if they do not exist."""
    bind = session.get_bind()
    NoticeRecord.__table__.create(bind=bind, checkfirst=True)
    ScrapeRun.__table__.create(bind=bind, checkfirst=True)


def _record_live_scrape_run(
    session: Session,
    *,
    source: LiveScraperNoticeSource,
    started_at: datetime.datetime,
    finished_at: datetime.datetime,
    dry_run: bool,
    rows_staged: int,
    skipped_duplicates: int,
    trigger: str,
    errors: list[str],
) -> ScrapeRun:
    """Persist a ``ScrapeRun`` audit row for a live scrape (including dry runs and failures)."""
    ScrapeRun.__table__.create(bind=session.get_bind(), checkfirst=True)
    ls = source.last_stats
    all_errors = list(errors)
    for warn in getattr(source, "last_warnings", []):
        if warn not in all_errors:
            all_errors.append(warn)
    if ls.urls_failed > 0 and not errors:
        all_errors.append(f"{ls.urls_failed} portal URL(s) failed to fetch.")
    if ls.urls_blocked_by_robots > 0:
        all_errors.append(f"{ls.urls_blocked_by_robots} portal URL(s) blocked by robots.txt.")

    run_row = ScrapeRun(
        started_at=started_at,
        finished_at=finished_at,
        source_name=source.config.source_name,
        category_urls_json=json.dumps(list(source.portal_urls)),
        dry_run=bool(dry_run),
        urls_requested=int(ls.urls_requested),
        urls_blocked_by_robots=int(ls.urls_blocked_by_robots),
        urls_failed=int(ls.urls_failed),
        rows_fetched=int(ls.rows_fetched),
        rows_kept=int(ls.rows_kept),
        rows_skipped_irrelevant=int(ls.rows_skipped_irrelevant),
        rows_skipped_no_url=int(ls.rows_skipped_no_url),
        rows_staged=int(rows_staged),
        skipped_duplicates=int(skipped_duplicates),
        errors_json=json.dumps(all_errors) if all_errors else None,
        trigger=trigger,
    )
    session.add(run_row)
    session.commit()
    session.refresh(run_row)
    return run_row


def run_pipeline(
    session: Session,
    source: Optional[NoticeSource] = None,
    config: Optional[InfrastructureIntelligenceConfig] = None,
    *,
    dry_run: bool = False,
    trigger: str = "cli",
) -> PipelineStats:
    """Fetch notices, extract attributes, skip duplicates, and stage ``NoticeRecord`` rows.

    The pipeline NEVER writes to ``infrastructure_projects`` and NEVER auto-approves.
    Every staged row starts with ``review_status = 'pending'``.
    When ``dry_run=True``, no ``NoticeRecord`` rows are written to the database, though
    live runs still record an audit row in ``scrape_runs``.
    """
    cfg = config or load_config()
    notice_source = source or FixtureNoticeSource(cfg.fixtures_dir)
    extractor = NoticeExtractor.from_aliases_file(cfg.locality_aliases_path)
    is_live = isinstance(notice_source, LiveScraperNoticeSource)
    started_at = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)

    if not dry_run:
        ensure_tables(session)

    localities_by_name: dict[str, int] = {}
    try:
        localities_by_name = {
            loc.name: loc.id for loc in session.scalars(select(Locality)).all()
        }
    except Exception:
        if not dry_run:
            raise

    run_errors: list[str] = []
    try:
        notices = notice_source.fetch()
    except Exception as exc:
        if is_live:
            run_errors.append(f"{type(exc).__name__}: {exc}")
            finished_at = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
            _record_live_scrape_run(
                session,
                source=notice_source,
                started_at=started_at,
                finished_at=finished_at,
                dry_run=dry_run,
                rows_staged=0,
                skipped_duplicates=0,
                trigger=trigger,
                errors=run_errors,
            )
        raise

    fetched = len(notices)
    extracted_count = 0
    flagged_low_confidence = 0
    skipped_duplicates = 0
    saved = 0
    sample_notices = 0
    seen_keys: set[tuple[Optional[str], str]] = set()

    for notice in notices:
        dedup_key = (notice.source_url, notice.title)
        if dedup_key in seen_keys:
            skipped_duplicates += 1
            continue

        existing = None
        if not dry_run:
            existing = session.scalar(
                select(NoticeRecord.id).where(
                    and_(
                        NoticeRecord.source_url == notice.source_url,
                        NoticeRecord.title == notice.title,
                    )
                )
            )
        if existing is not None:
            skipped_duplicates += 1
            seen_keys.add(dedup_key)
            continue

        combined_text = f"{notice.title}\n{notice.raw_text}"
        result = extractor.extract(combined_text)
        extracted_count += 1

        if result.confidence < cfg.confidence_threshold:
            flagged_low_confidence += 1

        locality_id = (
            localities_by_name.get(result.locality_name)
            if result.locality_name is not None
            else None
        )

        is_sample = bool(notice.is_sample)
        if is_sample:
            sample_notices += 1

        seen_keys.add(dedup_key)
        if dry_run:
            continue

        record = NoticeRecord(
            title=notice.title,
            project_type=result.project_type.value if result.project_type is not None else None,
            status=result.status.value if result.status is not None else None,
            locality_id=locality_id,
            source_name=notice.source_name,
            source_url=notice.source_url,
            raw_text=notice.raw_text,
            confidence=result.confidence,
            review_status=ReviewStatus.PENDING.value,
            extracted_at=datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
            is_sample=is_sample,
        )
        session.add(record)
        saved += 1

    if not dry_run:
        session.commit()

    if is_live:
        finished_at = datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None)
        _record_live_scrape_run(
            session,
            source=notice_source,
            started_at=started_at,
            finished_at=finished_at,
            dry_run=dry_run,
            rows_staged=saved,
            skipped_duplicates=skipped_duplicates,
            trigger=trigger,
            errors=run_errors,
        )

    stats = PipelineStats(
        fetched=fetched,
        extracted=extracted_count,
        flagged_low_confidence=flagged_low_confidence,
        skipped_duplicates=skipped_duplicates,
        saved=saved,
        sample_notices=sample_notices,
    )
    logger.info(
        "Infrastructure pipeline finished | fetched=%d extracted=%d flagged_low_confidence=%d "
        "skipped_duplicates=%d saved=%d sample_notices=%d",
        stats.fetched,
        stats.extracted,
        stats.flagged_low_confidence,
        stats.skipped_duplicates,
        stats.saved,
        stats.sample_notices,
    )
    return stats


def get_approved_projects(
    session: Session,
    locality_id: Optional[int] = None,
) -> list[InfrastructureProject]:
    """Return human-approved (non-synthetic) rows from ``infrastructure_projects``."""
    stmt = select(InfrastructureProject).where(InfrastructureProject.is_synthetic.is_(False))
    if locality_id is not None:
        stmt = stmt.where(InfrastructureProject.locality_id == locality_id)
    stmt = stmt.order_by(InfrastructureProject.id)
    return list(session.scalars(stmt).all())


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="backend.infrastructure.pipeline",
        description="Run the Madurai infrastructure notice ingestion pipeline.",
    )
    parser.add_argument(
        "--source",
        choices=["fixture", "live"],
        default="fixture",
        help="Notice source to ingest: 'fixture' (default) or 'live' (madurai.nic.in).",
    )
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument(
        "--dry-run",
        action="store_true",
        help="Preview scraped notices and keep/skip decisions without writing to the database.",
    )
    mode.add_argument(
        "--stage",
        action="store_true",
        help="Explicitly persist staged notices into infrastructure_notices (required for --source live).",
    )
    return parser


def run_cli(
    argv: Optional[list[str]] = None,
    *,
    session: Optional[Session] = None,
    source_override: Optional[NoticeSource] = None,
) -> int:
    """CLI runner supporting ``--source fixture|live``, ``--dry-run`` (default for live), and ``--stage``."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
    parser = build_parser()
    args = parser.parse_args(argv)

    # For --source live, default to dry-run unless --stage is explicitly supplied.
    if args.source == "live":
        dry_run = not args.stage
        notice_source: Optional[NoticeSource] = source_override or LiveScraperNoticeSource()
    else:
        dry_run = bool(args.dry_run)
        notice_source = source_override

    def _execute(db: Session) -> int:
        stats = run_pipeline(db, source=notice_source, dry_run=dry_run)
        if isinstance(notice_source, LiveScraperNoticeSource) and notice_source.last_decisions:
            print("\nLive scraper row decisions:")
            for idx, dec in enumerate(notice_source.last_decisions, start=1):
                verdict = f"KEEP (kw={dec.matched_keyword})" if dec.relevant else "SKIP (irrelevant)"
                print(f"  {idx:>2}. [{verdict}] {dec.title}")
                print(f"      url={dec.source_url}")
            ls = notice_source.last_stats
            print(
                f"\nLive scrape summary: rows_fetched={ls.rows_fetched}, "
                f"kept={ls.rows_kept}, skipped_irrelevant={ls.rows_skipped_irrelevant}, "
                f"skipped_no_url={ls.rows_skipped_no_url}, blocked_robots={ls.urls_blocked_by_robots}, "
                f"failed_urls={ls.urls_failed}"
            )

        mode_label = "DRY-RUN (no DB writes)" if dry_run else "STAGED"
        print(
            f"Pipeline run complete [{mode_label}]: fetched={stats.fetched}, "
            f"extracted={stats.extracted}, flagged_low_confidence={stats.flagged_low_confidence}, "
            f"skipped_duplicates={stats.skipped_duplicates}, saved={stats.saved}, "
            f"sample_notices={stats.sample_notices}"
        )
        return 0

    if session is not None:
        return _execute(session)

    from app.db.session import SessionLocal

    with SessionLocal() as db:
        return _execute(db)


def main() -> int:
    """CLI entry point: run the infrastructure notice ingestion pipeline against the configured DB."""
    return run_cli()


if __name__ == "__main__":
    raise SystemExit(main())
