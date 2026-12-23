"""Privacy regression test proving an invented owner name never appears in DB, API response, or logs."""

from __future__ import annotations

import logging
import sys
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from app.models.patta_chitta_document import PattaChittaDocument  # noqa: E402

INVENTED_OWNER = "SAMPLE_OWNER_THIRU_KUMARAN_999"
SAMPLE_OCR_TEXT = (
    "SAMPLE PATTA CHITTA EXTRACT - NOT REAL\n"
    f"Owner Name: {INVENTED_OWNER}\n"
    "Village: Simmakkal\n"
    "Survey No: 145/2B\n"
    "Extent: 3.5 cents\n"
    "Classification: Residential\n"
)


def test_invented_owner_name_never_persisted_returned_or_logged(tmp_path: Path, caplog) -> None:
    db_path = tmp_path / "temp_verify_privacy.db"
    engine = create_engine(f"sqlite:///{db_path}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)

    with SessionLocal() as seed_db:
        seed_db.add(Locality(id=1, name="Simmakkal", zone_type="core", latitude=9.926, longitude=78.1215))
        seed_db.commit()

    def override_get_db():
        db = SessionLocal()
        try:
            yield db
        finally:
            db.close()

    app = create_app()
    app.dependency_overrides[get_db] = override_get_db

    with caplog.at_level(logging.DEBUG):
        with TestClient(app) as client:
            with patch(
                "app.api.routers.documents.extract_text_from_upload",
                return_value=SAMPLE_OCR_TEXT,
            ):
                res = client.post(
                    "/api/v1/documents/upload",
                    files={"file": ("sample_patta.png", b"\x89PNG\r\n\x1a\nFAKE", "image/png")},
                    data={"user_locality": "Simmakkal"},
                )

    assert res.status_code == 201
    body = res.json()
    assert INVENTED_OWNER not in str(body)
    assert body["survey_number"] == "145/2B"
    assert body["locality_name"] == "Simmakkal"
    assert INVENTED_OWNER not in caplog.text

    with SessionLocal() as check_db:
        rows = check_db.query(PattaChittaDocument).all()
        assert len(rows) == 1
        row_dump = " ".join(
            str(getattr(rows[0], col.name) or "")
            for col in PattaChittaDocument.__table__.columns
        )
        assert INVENTED_OWNER not in row_dump

    engine.dispose()
