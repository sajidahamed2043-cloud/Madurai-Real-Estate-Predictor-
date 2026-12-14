"""Tests for scripts/repair_notice_dates.py on isolated throwaway SQLite DBs."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for _p in (ROOT_DIR, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.db.base import Base  # noqa: E402
from backend.infrastructure.models import NoticeRecord, ReviewStatus  # noqa: E402
from scripts import repair_notice_dates as mod  # noqa: E402


def _create_throwaway_db(db_path: Path, rows: list[NoticeRecord]) -> sessionmaker:
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    NoticeRecord.__table__.create(bind=engine, checkfirst=True)
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with SessionLocal() as db:
        db.add_all(rows)
        db.commit()
    return SessionLocal


def _metro_row(
    *,
    title: str = "Madurai Metro Rail Phase 1 (Thirumangalam to Othakadai): Centre returns project report",
    source_url: str = "https://newstodaynet.com/2026/07/27/metro/",
    extracted_at: datetime.datetime = datetime.datetime(2026, 7, 27, 0, 0, 0),
    published_date: datetime.date | None = None,
) -> NoticeRecord:
    return NoticeRecord(
        title=title,
        project_type="metro",
        status="on_hold",
        source_name="News Today (pasted manually)",
        source_url=source_url,
        raw_text="Sanitized test text for Madurai Metro Phase 1 notice.",
        confidence=0.9,
        review_status=ReviewStatus.APPROVED.value,
        extracted_at=extracted_at,
        published_date=published_date,
        is_sample=False,
    )


def test_dry_run_changes_nothing_then_apply_repairs_once_and_second_apply_is_noop(
    tmp_path: Path,
) -> None:
    db_path = tmp_path / "throwaway.db"
    other_ts = datetime.datetime(2026, 10, 5, 12, 30, 0)
    SessionLocal = _create_throwaway_db(
        db_path,
        [
            _metro_row(),
            NoticeRecord(
                title="Unrelated Flyover Tender at Goripalayam",
                project_type="flyover",
                status="tendered",
                source_name="madurai.nic.in",
                source_url="https://madurai.nic.in/notices/flyover-1",
                raw_text="Unrelated notice that must remain untouched.",
                confidence=0.9,
                review_status=ReviewStatus.PENDING.value,
                extracted_at=other_ts,
                published_date=None,
                is_sample=False,
            ),
        ],
    )

    # 1. Dry-run: exit 0, zero DB writes, zero backups
    rc_dry = mod.main(["--db-path", str(db_path)])
    assert rc_dry == 0
    assert list(tmp_path.glob("throwaway.db.bak.*")) == []
    with SessionLocal() as db:
        metro = db.scalar(select(NoticeRecord).where(NoticeRecord.title.like("Madurai Metro%")))
        assert metro is not None
        assert metro.published_date is None
        assert metro.extracted_at == datetime.datetime(2026, 7, 27, 0, 0, 0)

    # 2. First --apply: creates backup, repairs ONLY the Metro row (fallback 2026-12-13 06:00:00 UTC)
    rc_apply = mod.main(["--db-path", str(db_path), "--apply"])
    assert rc_apply == 0
    backups = list(tmp_path.glob("throwaway.db.bak.*"))
    assert len(backups) == 1

    with SessionLocal() as db:
        all_rows = db.scalars(select(NoticeRecord).order_by(NoticeRecord.id)).all()
        assert len(all_rows) == 2
        metro, other = all_rows
        assert metro.published_date == datetime.date(2026, 7, 27)
        assert metro.extracted_at == datetime.datetime(2026, 12, 13, 6, 0, 0)
        # Non-matching row untouched
        assert other.published_date is None
        assert other.extracted_at == other_ts

    # 3. Second --apply: idempotent no-op (no additional backup, row unchanged)
    summary2 = mod.repair_notice_dates(db_path, apply=True)
    assert summary2.matched_count == 0
    assert summary2.updated is False
    assert summary2.backup_path is None


def test_refuses_when_more_than_one_row_matches(tmp_path: Path) -> None:
    db_path = tmp_path / "ambiguous.db"
    SessionLocal = _create_throwaway_db(
        db_path,
        [
            _metro_row(source_url="https://newstodaynet.com/2026/07/27/metro-a/"),
            _metro_row(source_url="https://newstodaynet.com/2026/07/27/metro-b/"),
        ],
    )

    rc = mod.main(["--db-path", str(db_path), "--apply"])
    assert rc != 0
    assert list(tmp_path.glob("ambiguous.db.bak.*")) == []
    with SessionLocal() as db:
        rows = db.scalars(select(NoticeRecord)).all()
        assert all(r.published_date is None for r in rows)
        assert all(r.extracted_at == datetime.datetime(2026, 7, 27, 0, 0, 0) for r in rows)
