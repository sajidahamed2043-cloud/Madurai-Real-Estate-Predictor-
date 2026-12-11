"""Pytest wrapper for scripts/smoke_test.py (runs on a throwaway copy of dev.db)."""

from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from scripts.smoke_test import run_smoke_test  # noqa: E402


def test_all_public_endpoints_smoke_pass() -> None:
    results = run_smoke_test()
    assert len(results) == 13
    failed = [r for r in results if not r.passed]
    assert not failed, f"Smoke test failures: {failed}"
