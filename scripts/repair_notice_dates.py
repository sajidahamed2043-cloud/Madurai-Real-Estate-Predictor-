"""One-off idempotent repair script for notice #9's published_date and extracted_at.

Earlier paste --commit runs stored the article's published_date (2026-07-27 00:00:00 UTC)
inside ``NoticeRecord.extracted_at`` because ``published_date`` did not exist yet.
This script repairs ONLY the single Madurai Metro Phase 1 notice matching:
  - title starts with "Madurai Metro Rail Phase 1 (Thirumangalam to Othakadai)"
  - published_date IS NULL
  - extracted_at == 2026-07-27 00:00:00

Default mode is DRY-RUN (no writes). Pass ``--apply`` to back up ``dev.db`` to a
timestamped ``dev.db.bak.<YYYYMMDD_HHMMSS>`` and update that single row in place.
Never deletes rows and refuses to run if more than one row matches.

Usage:
    python scripts/repair_notice_dates.py [--db-path dev.db] [--apply]
"""

from __future__ import annotations

import argparse
import datetime
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from backend.infrastructure.models import NoticeRecord  # noqa: E402

TARGET_TITLE_PREFIX = "Madurai Metro Rail Phase 1 (Thirumangalam to Othakadai)"
TARGET_OLD_EXTRACTED_AT = datetime.datetime(2026, 7, 27, 0, 0, 0)
TARGET_PUBLISHED_DATE = datetime.date(2026, 7, 27)
FALLBACK_STAGED_AT_UTC = datetime.datetime(2026, 12, 13, 6, 0, 0)
PRE_COMMIT_BACKUP_NAME = "dev.db.bak.20261213_113256"


@dataclass(frozen=True)
class RepairSummary:
    matched_count: int
    updated: bool
    notice_id: Optional[int]
    before_extracted_at: Optional[datetime.datetime]
    before_published_date: Optional[datetime.date]
    after_extracted_at: Optional[datetime.datetime]
    after_published_date: Optional[datetime.date]
    staged_at_source: str
    backup_path: Optional[Path] = None


def resolve_staged_timestamp_utc(db_path: Path) -> tuple[datetime.datetime, str]:
    """Derive the true UTC staging timestamp from the pre-commit backup if present, else fallback."""
    pre_commit_bak = db_path.parent / PRE_COMMIT_BACKUP_NAME
    if pre_commit_bak.is_file():
        # Filename timestamp 20261213_113256 is local IST (UTC+05:30) == 2026-12-13 06:02:56 UTC,
        # matching the OS file CreationTimeUtc of the backup created by ingest_notice_paste.py --commit.
        staged_utc = datetime.datetime(2026, 12, 13, 6, 2, 56)
        return (
            staged_utc,
            f"pre-commit backup {PRE_COMMIT_BACKUP_NAME} (11:32:56 IST = 06:02:56 UTC)",
        )
    return (
        FALLBACK_STAGED_AT_UTC,
        "default fallback (2026-12-13 06:00:00 UTC, ~11:30 IST on 13 Dec 2026)",
    )


def find_matching_notices(session: Session) -> list[NoticeRecord]:
    """Return all NoticeRecord rows matching the exact one-off repair criteria."""
    stmt = (
        select(NoticeRecord)
        .where(
            NoticeRecord.title.like(f"{TARGET_TITLE_PREFIX}%"),
            NoticeRecord.published_date.is_(None),
            NoticeRecord.extracted_at == TARGET_OLD_EXTRACTED_AT,
        )
        .order_by(NoticeRecord.id)
    )
    return list(session.scalars(stmt).all())


def repair_notice_dates(
    db_path: Path = PROJECT_ROOT / "dev.db",
    *,
    apply: bool = False,
    staged_at_utc_override: Optional[datetime.datetime] = None,
) -> RepairSummary:
    """Inspect or repair the single matching Madurai Metro notice row."""
    resolved_db = Path(db_path).resolve()
    if not resolved_db.is_file():
        raise FileNotFoundError(f"Database file not found: {resolved_db}")

    if staged_at_utc_override is not None:
        target_staged_utc = staged_at_utc_override
        staged_source = "explicit --staged-at-utc override"
    else:
        target_staged_utc, staged_source = resolve_staged_timestamp_utc(resolved_db)

    engine = create_engine(
        f"sqlite:///{resolved_db.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    try:
        with SessionLocal() as db:
            matches = find_matching_notices(db)

            if len(matches) > 1:
                ids = [m.id for m in matches]
                raise RuntimeError(
                    f"Refusing to run: expected at most 1 matching notice, found {len(matches)} (ids={ids})."
                )

            if len(matches) == 0:
                return RepairSummary(
                    matched_count=0,
                    updated=False,
                    notice_id=None,
                    before_extracted_at=None,
                    before_published_date=None,
                    after_extracted_at=None,
                    after_published_date=None,
                    staged_at_source=staged_source,
                    backup_path=None,
                )

            row = matches[0]
            before_ext = row.extracted_at
            before_pub = row.published_date

            if not apply:
                return RepairSummary(
                    matched_count=1,
                    updated=False,
                    notice_id=int(row.id),
                    before_extracted_at=before_ext,
                    before_published_date=before_pub,
                    after_extracted_at=target_staged_utc,
                    after_published_date=TARGET_PUBLISHED_DATE,
                    staged_at_source=staged_source,
                    backup_path=None,
                )

            # Create timestamped backup before making any write
            ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
            backup_path = resolved_db.with_name(f"{resolved_db.name}.bak.{ts}")
            shutil.copy2(resolved_db, backup_path)

            row.published_date = TARGET_PUBLISHED_DATE
            row.extracted_at = target_staged_utc
            db.commit()
            db.refresh(row)

            return RepairSummary(
                matched_count=1,
                updated=True,
                notice_id=int(row.id),
                before_extracted_at=before_ext,
                before_published_date=before_pub,
                after_extracted_at=row.extracted_at,
                after_published_date=row.published_date,
                staged_at_source=staged_source,
                backup_path=backup_path,
            )
    finally:
        engine.dispose()


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "One-off idempotent date repair for the pasted Madurai Metro notice "
            "(default: dry-run; pass --apply to back up and update)."
        )
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=PROJECT_ROOT / "dev.db",
        help="Path to SQLite database (default: dev.db).",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="Back up the DB and apply the repair to the single matching notice.",
    )
    args = parser.parse_args(argv)

    try:
        summary = repair_notice_dates(args.db_path, apply=bool(args.apply))
    except (FileNotFoundError, RuntimeError) as exc:
        print(f"[ERROR] {exc}", file=sys.stderr)
        return 1

    mode = "APPLY" if args.apply else "DRY-RUN"
    if summary.matched_count == 0:
        print(f"[REPAIR NOTICE DATES ({mode})] 0 matching rows found; nothing to change (no-op).")
        return 0

    print(f"[REPAIR NOTICE DATES ({mode})] Matched notice #{summary.notice_id}")
    print(f"  Timestamp source: {summary.staged_at_source}")
    print(
        f"  Before: extracted_at={summary.before_extracted_at} | published_date={summary.before_published_date}"
    )
    print(
        f"  After:  extracted_at={summary.after_extracted_at} | published_date={summary.after_published_date}"
    )
    if summary.backup_path is not None:
        print(f"  Backup created: {summary.backup_path}")
    if not args.apply:
        print("  Dry-run complete: no database writes performed.")
    else:
        print("  Repair applied successfully (1 row updated).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
