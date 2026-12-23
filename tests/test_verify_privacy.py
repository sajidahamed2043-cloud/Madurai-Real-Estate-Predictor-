"""Privacy regression tests: owner names and OCR text are never persisted, returned, or logged."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from app.models.patta_chitta_document import PattaChittaDocument  # noqa: E402
from backend.documents.ocr import redact_owner_lines  # noqa: E402


INVENTED_OWNERS = [
    "SAMPLE_OWNER_PAREN_101",
    "SAMPLE_OWNER_BRACKET_102",
    "SAMPLE_OWNER_PIPE_103",
    "SAMPLE_OWNER_BRACE_104",
    "SAMPLE_OWNER_QUOTE_105",
    "SAMPLE_OWNER_NEXTLINE_106",
    "SAMPLE_OWNER_TABLE_107",
    "SAMPLE_OWNER_MISREAD_108",
]

SAMPLE_PATTA_OCR = (
    "District: Madurai\n"
    "Village: Simmakkal\n"
    "(Owner Name: SAMPLE_OWNER_PAREN_101\n"
    "[Owner Name: SAMPLE_OWNER_BRACKET_102\n"
    "| Owner Name: SAMPLE_OWNER_PIPE_103\n"
    "{Owner Name: SAMPLE_OWNER_BRACE_104\n"
    '"Owner Name: SAMPLE_OWNER_QUOTE_105\n'
    "Owner Name:\n"
    "SAMPLE_OWNER_NEXTLINE_106\n"
    "| 1 | Owner Name | SAMPLE_OWNER_TABLE_107 |\n"
    "0wner Name: SAMPLE_OWNER_MISREAD_108\n"
    "Survey No: 123/4A\n"
    "Extent: 3.5 cents\n"
    "Land Classification: Residential\n"
)


def test_redact_owner_lines_strips_all_adversarial_variants() -> None:
    """Defense-in-depth helper strips leading punctuation, next-line, table row, and misread labels."""
    redacted = redact_owner_lines(SAMPLE_PATTA_OCR)
    for owner in INVENTED_OWNERS:
        assert owner not in redacted, f"redact_owner_lines leaked {owner!r}"
    assert "Simmakkal" in redacted
    assert "123/4A" in redacted


def test_invented_owner_name_never_persisted_returned_or_logged(tmp_path: Path, caplog) -> None:
    """Upload API stores NO OCR text and leaks NO owner strings in DB, API, or logs."""
    db_path = tmp_path / "verify_privacy.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    with TestingSessionLocal() as db:
        db.add(
            Locality(
                id=1,
                name="Simmakkal",
                zone_type="core",
                latitude=9.9252,
                longitude=78.1198,
            )
        )
        db.commit()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with caplog.at_level(logging.DEBUG):
            with patch(
                "app.api.routers.documents.extract_text_from_upload",
                return_value=SAMPLE_PATTA_OCR,
            ):
                with TestClient(app) as client:
                    resp = client.post(
                        "/api/v1/documents/upload",
                        files={"file": ("sample_patta.png", b"\x89PNG\r\n\x1a\nSAMPLE", "image/png")},
                    )
        assert resp.status_code == 201, resp.text
        body = resp.json()
        assert body["redacted_ocr_text"] == ""
        body_text = resp.text

        with TestingSessionLocal() as db:
            rows = db.scalars(select(PattaChittaDocument)).all()
            assert len(rows) == 1
            row = rows[0]
            assert row.redacted_ocr_text == ""
            row_blob = " ".join(str(v) for v in vars(row).values())

        for owner in INVENTED_OWNERS:
            assert owner not in body_text, f"API response leaked {owner!r}"
            assert owner not in row_blob, f"DB row leaked {owner!r}"
            assert owner not in caplog.text, f"Logs leaked {owner!r}"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()
