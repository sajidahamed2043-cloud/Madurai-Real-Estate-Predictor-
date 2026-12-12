"""CLI for offline paste-assisted entry of real infrastructure notices (default: dry-run).

Reads hand-copied notice text files (blocks separated by ``---``, ``# key=value`` headers),
sanitizes PII/contact/officer lines, filters for infrastructure relevance, extracts
project type, stage, and locality (centroid-level, no geocoding), writes
``notices_ready.csv`` and ``notices_review_needed.csv`` to ``data/external/exported/``,
and stages PENDING notices only when ``--commit`` is explicitly passed.

Never performs network access and never auto-approves notices.

Usage:
    python scripts/ingest_notice_paste.py <input1.txt> [input2.txt ...] [--out-dir data/external/exported] [--commit]
"""

from __future__ import annotations

import argparse
import sys
from collections import Counter
from pathlib import Path
from typing import Optional

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from backend.infrastructure.paste_ingest import (  # noqa: E402
    BlockedHostCommitError,
    DEFAULT_CONFIG_PATH,
    DEFAULT_OUT_DIR,
    NoticePasteResult,
    commit_ready_notices,
    load_existing_notice_keys_readonly,
    load_notice_paste_config,
    parse_notice_paste_text,
    write_notice_paste_outputs,
)
from backend.infrastructure.review_service import NoticeError  # noqa: E402


def _open_session_for_path(db_path: Optional[Path]) -> tuple[Session, Path]:
    if db_path is not None:
        resolved = Path(db_path).resolve()
        engine = create_engine(f"sqlite:///{resolved.as_posix()}")
        SessionMaker = sessionmaker(bind=engine)
        return SessionMaker(), resolved

    from app.db.session import SessionLocal

    return SessionLocal(), (PROJECT_ROOT / "dev.db").resolve()


def main(
    argv: Optional[list[str]] = None,
    *,
    session: Optional[Session] = None,
) -> int:
    parser = argparse.ArgumentParser(
        description=(
            "Parse hand-copied official infrastructure notices into notices_ready.csv "
            "(default: dry-run; pass --commit to stage PENDING notices after DB backup)."
        )
    )
    parser.add_argument(
        "input_files",
        nargs="+",
        type=Path,
        help="One or more pasted .txt files (notices separated by ---).",
    )
    parser.add_argument(
        "--out-dir",
        type=Path,
        default=DEFAULT_OUT_DIR,
        help="Output directory for notices_ready.csv and notices_review_needed.csv.",
    )
    parser.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help="Path to config.yaml.",
    )
    parser.add_argument(
        "--db-path",
        type=Path,
        default=None,
        help="Optional explicit SQLite DB path (defaults to dev.db when needed).",
    )
    parser.add_argument(
        "--commit",
        action="store_true",
        help="Stage ready rows as PENDING notices (is_sample=false) after backing up the DB.",
    )
    args = parser.parse_args(argv)

    for path in args.input_files:
        if not path.is_file():
            print(f"[ERROR] Input file not found: {path}", file=sys.stderr)
            return 1

    cfg = load_notice_paste_config(args.config)

    # Read existing keys strictly read-only if a DB file or injected session exists
    existing_keys: set[tuple[str, str]] = set()
    if session is not None:
        existing_keys = load_existing_notice_keys_readonly(session)
    else:
        candidate_db = (
            Path(args.db_path).resolve()
            if args.db_path is not None
            else (PROJECT_ROOT / "dev.db").resolve()
        )
        if candidate_db.is_file():
            ro_sess, _ = _open_session_for_path(candidate_db)
            try:
                existing_keys = load_existing_notice_keys_readonly(ro_sess)
            finally:
                ro_sess.close()

    combined = NoticePasteResult()
    seen_keys: set[tuple[str, str]] = set()
    next_index = 1

    for path in args.input_files:
        text = path.read_text(encoding="utf-8-sig")
        part = parse_notice_paste_text(
            text,
            config=cfg,
            existing_keys=existing_keys,
            seen_keys=seen_keys,
            start_index=next_index,
        )
        combined.ready_rows.extend(part.ready_rows)
        combined.review_rows.extend(part.review_rows)
        combined.dropped_irrelevant += part.dropped_irrelevant
        combined.duplicates_dropped += part.duplicates_dropped
        combined.non_official_flagged += part.non_official_flagged
        for h in part.blocked_hosts_seen:
            if h not in combined.blocked_hosts_seen:
                combined.blocked_hosts_seen.append(h)
        next_index += (
            len(part.ready_rows)
            + len(part.review_rows)
            + part.dropped_irrelevant
            + part.duplicates_dropped
        )

    ready_path, review_path = write_notice_paste_outputs(combined, args.out_dir)

    mode = "COMMIT" if args.commit else "DRY-RUN"
    print(
        f"[NOTICE PASTE ({mode})] ready={len(combined.ready_rows)} "
        f"review_needed={len(combined.review_rows)} "
        f"dropped_irrelevant={combined.dropped_irrelevant} "
        f"duplicates_dropped={combined.duplicates_dropped} "
        f"non_official_flagged={combined.non_official_flagged}"
    )
    print(f"  Ready CSV:  {ready_path}")
    print(f"  Review CSV: {review_path}")

    if combined.non_official_flagged:
        print(
            f"  Flagged non_official_source: {combined.non_official_flagged} ready notice(s) "
            "(inspect source_url before approving)."
        )

    if combined.review_rows:
        reason_counts = Counter(r.reason for r in combined.review_rows)
        print("  Review reasons breakdown:")
        for reason, count in reason_counts.most_common():
            print(f"    - {reason}: {count}")

    print(
        "  Reminder: Always back up dev.db before staging with --commit "
        "(an automatic timestamped .bak copy is created on --commit)."
    )

    if not args.commit:
        print("  Dry-run complete: no database rows were written.")
        return 0

    if session is not None:
        backup_target = Path(args.db_path).resolve() if args.db_path is not None else None
        try:
            staged_ids, backup_path = commit_ready_notices(
                session,
                combined,
                config=cfg,
                db_path_for_backup=backup_target,
            )
        except (BlockedHostCommitError, NoticeError) as exc:
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1
    else:
        db_sess, target_db_path = _open_session_for_path(args.db_path)
        try:
            staged_ids, backup_path = commit_ready_notices(
                db_sess,
                combined,
                config=cfg,
                db_path_for_backup=target_db_path,
            )
        except (BlockedHostCommitError, NoticeError) as exc:
            db_sess.rollback()
            print(f"[ERROR] {exc}", file=sys.stderr)
            return 1
        finally:
            db_sess.close()

    if backup_path is not None:
        print(f"  Created DB backup: {backup_path}")
    print(
        f"  Staged {len(staged_ids)} PENDING notice(s) (is_sample=false, never auto-approved): "
        f"ids={staged_ids}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
