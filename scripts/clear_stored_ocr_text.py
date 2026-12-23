"""Dry-run-by-default script to blank stored redacted_ocr_text in existing DB rows.

Usage:
    python scripts/clear_stored_ocr_text.py                  # dry run on dev.db
    python scripts/clear_stored_ocr_text.py --commit         # backs up DB, then blanks rows
    python scripts/clear_stored_ocr_text.py --db path/to.db  # target another SQLite DB
"""

from __future__ import annotations

import argparse
import datetime
import shutil
import sqlite3
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DB = ROOT_DIR / "dev.db"
TARGET_TABLES = ("patta_chitta_documents", "document_submissions")


def count_nonempty(conn: sqlite3.Connection, table: str) -> int:
    exists = conn.execute(
        "SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (table,)
    ).fetchone()
    if not exists:
        return 0
    return int(
        conn.execute(
            f'SELECT COUNT(*) FROM "{table}" '
            f'WHERE redacted_ocr_text IS NOT NULL AND TRIM(redacted_ocr_text) != ""'
        ).fetchone()[0]
    )


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", type=Path, default=DEFAULT_DB, help="SQLite DB path")
    parser.add_argument("--commit", action="store_true", help="Write changes after backing up")
    args = parser.parse_args()

    db_path = args.db.resolve()
    if not db_path.exists():
        raise FileNotFoundError(f"Database not found: {db_path}")

    mode = "COMMIT" if args.commit else "DRY-RUN"
    print(f"[{mode}] Target database: {db_path}")

    if args.commit:
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup = db_path.with_name(f"{db_path.name}.{ts}.bak")
        shutil.copy2(db_path, backup)
        print(f"Backup created: {backup}")
        conn = sqlite3.connect(str(db_path))
    else:
        conn = sqlite3.connect(f"file:{db_path.as_posix()}?mode=ro", uri=True)

    try:
        total = 0
        for table in TARGET_TABLES:
            n = count_nonempty(conn, table)
            total += n
            print(f"  {table}: {n} row(s) with non-empty redacted_ocr_text")
            if args.commit and n > 0:
                conn.execute(
                    f'UPDATE "{table}" SET redacted_ocr_text = "" '
                    f'WHERE redacted_ocr_text IS NOT NULL AND TRIM(redacted_ocr_text) != ""'
                )
        if args.commit:
            conn.commit()
            print(f"Cleared {total} row(s).")
        else:
            print(f"Dry run complete. Would clear {total} row(s). Re-run with --commit to apply.")
    finally:
        conn.close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
