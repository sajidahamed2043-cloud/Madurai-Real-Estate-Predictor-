"""Centralized pytest DB isolation: copy dev.db to a temp SQLite DB and guard real dev.db."""

from __future__ import annotations

import os
import shutil
import tempfile
from pathlib import Path

from sqlalchemy import event
from sqlalchemy.engine import Engine

REPO_ROOT = Path(__file__).resolve().parents[1]
REAL_DEV_DB = (REPO_ROOT / "dev.db").resolve()
TEST_SOURCE_DB = Path(os.environ.get("MLI_TEST_DB_SOURCE", REAL_DEV_DB)).resolve()
if os.environ.get("MLI_TEST_DB_SOURCE") and TEST_SOURCE_DB == REAL_DEV_DB:
    raise RuntimeError("Test source must be a separate copy.")

# Create session temp copy BEFORE any app module reads DATABASE_URL / binds engine.
_TEMP_DIR = tempfile.TemporaryDirectory(prefix="mli_pytest_db_")
_TEMP_DB_PATH = (Path(_TEMP_DIR.name) / "test_dev_copy.db").resolve()

if TEST_SOURCE_DB.exists():
    shutil.copy2(TEST_SOURCE_DB, _TEMP_DB_PATH)
    from scripts.city_scope_migration import migrate
    migrate(_TEMP_DB_PATH, "upgrade")

os.environ["DATABASE_URL"] = f"sqlite:///{_TEMP_DB_PATH.as_posix()}"


@event.listens_for(Engine, "connect")
def _forbid_real_dev_db(dbapi_connection, connection_record) -> None:  # type: ignore[no-untyped-def]
    """Fail immediately if any SQLAlchemy Engine opens the real repo dev.db during pytest."""
    try:
        rows = dbapi_connection.execute("PRAGMA database_list").fetchall()
    except Exception:
        return
    for _seq, _name, file_path in rows:
        if file_path:
            resolved = Path(file_path).resolve()
            if resolved == REAL_DEV_DB:
                raise AssertionError(
                    f"TEST ISOLATION VIOLATION: pytest attempted to open real {REAL_DEV_DB}. "
                    "Use the isolated temp DATABASE_URL or a tmp_path SQLite DB."
                )


def pytest_sessionfinish(session, exitstatus) -> None:  # type: ignore[no-untyped-def]
    """Best-effort cleanup of session temporary DB directory."""
    try:
        _TEMP_DIR.cleanup()
    except Exception:
        pass
