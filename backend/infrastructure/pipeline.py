"""Module 3 infrastructure notice ingestion pipeline and approved-project query.

The pipeline writes ONLY to the staging table ``infrastructure_notices`` (``NoticeRecord``).
Approved notices are promoted to ``infrastructure_projects`` exclusively via ``review_cli.py approve``.
"""

from __future__ import annotations

import datetime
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
from .models import NoticeRecord, ReviewStatus
from .sources.base import NoticeSource
from .sources.fixture_source import FixtureNoticeSource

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
    """Create the ``infrastructure_notices`` staging table if it does not exist."""
    NoticeRecord.__table__.create(bind=session.get_bind(), checkfirst=True)


def run_pipeline(
    session: Session,
    source: Optional[NoticeSource] = None,
    config: Optional[InfrastructureIntelligenceConfig] = None,
) -> PipelineStats:
    """Fetch notices, extract attributes, skip duplicates, and stage ``NoticeRecord`` rows.

    The pipeline NEVER writes to ``infrastructure_projects`` and NEVER auto-approves.
    Every staged row starts with ``review_status = 'pending'``.
    """
    cfg = config or load_config()
    notice_source = source or FixtureNoticeSource(cfg.fixtures_dir)
    extractor = NoticeExtractor.from_aliases_file(cfg.locality_aliases_path)

    ensure_tables(session)

    localities_by_name: dict[str, int] = {
        loc.name: loc.id for loc in session.scalars(select(Locality)).all()
    }

    notices = notice_source.fetch()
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
        seen_keys.add(dedup_key)
        saved += 1

    session.commit()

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


def main() -> int:
    """CLI entry point: run the infrastructure notice ingestion pipeline against the configured DB."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-8s | %(name)s | %(message)s",
    )
    from app.db.session import SessionLocal

    with SessionLocal() as session:
        stats = run_pipeline(session)

    print(
        f"Pipeline run complete: fetched={stats.fetched}, extracted={stats.extracted}, "
        f"flagged_low_confidence={stats.flagged_low_confidence}, "
        f"skipped_duplicates={stats.skipped_duplicates}, saved={stats.saved}, "
        f"sample_notices={stats.sample_notices}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
