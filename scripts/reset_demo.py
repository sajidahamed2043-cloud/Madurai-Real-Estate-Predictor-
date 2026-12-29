"""Idempotent demo database reset script (backs up dev.db first, never loads guideline/eval CSVs).

Steps:
  1. Backs up ``dev.db`` (if present) to ``dev.db.bak.<YYYYMMDD_HHMMSS>``.
  2. Runs ``alembic upgrade head`` in ``backend/``.
  3. Seeds Madurai's 18 localities (idempotent).
  4. Seeds candidate synthetic infrastructure projects (idempotent).
  5. Never loads ``guideline_values`` or any hand-collected evaluation CSV.

Usage:
    python scripts/reset_demo.py [--db-path dev.db]
"""

from __future__ import annotations

import argparse
import datetime
import os
import shutil
import subprocess
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))


def reset_demo_db(db_path: Path = PROJECT_ROOT / "dev.db") -> dict[str, str]:
    summary: dict[str, str] = {}

    # 1. Timestamped backup
    if db_path.is_file():
        ts = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_path = db_path.with_name(f"{db_path.name}.bak.{ts}")
        shutil.copy2(db_path, backup_path)
        summary["backup"] = str(backup_path)
        print(f"[1/4] Backed up {db_path.name} -> {backup_path.name}")
    else:
        summary["backup"] = "none (new DB will be created)"
        print(f"[1/4] No existing {db_path.name}; a fresh SQLite DB will be initialized.")

    # 2. Alembic migrations
    print("[2/4] Running alembic upgrade head...")
    child_env = os.environ.copy()
    child_env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(PROJECT_ROOT), child_env.get("PYTHONPATH")]))
    subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_DIR),
        env=child_env,
        check=True,
    )
    # The city-scope migration is separate from Alembic and must precede seeding.
    from scripts.city_scope_migration import migrate
    migrate(db_path, "upgrade")
    summary["migrations"] = "alembic upgrade head succeeded"

    # 3. Seed localities (idempotent)
    from ml.data_generation.seed_localities import seed_localities

    print("[3/4] Seeding 18 Madurai localities (idempotent)...")
    seed_localities()
    summary["localities"] = "seeded (idempotent)"

    # 4. Seed synthetic infrastructure projects (idempotent)
    from ml.data_generation.seed_projects import seed_infrastructure_projects

    print("[4/4] Seeding synthetic candidate infrastructure projects (idempotent)...")
    seed_infrastructure_projects()
    summary["projects"] = "seeded (idempotent)"

    print("[DONE] Demo DB ready. Guideline values and evaluation CSVs were NOT modified.")
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description="Back up dev.db and run idempotent demo reset.")
    parser.add_argument("--db-path", type=Path, default=PROJECT_ROOT / "dev.db")
    args = parser.parse_args()
    reset_demo_db(args.db_path)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
