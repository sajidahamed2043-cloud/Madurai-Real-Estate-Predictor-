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


def test_confirmed_area_overrides_ocr_value_in_get_and_screening(tmp_path: Path) -> None:
    """OCR reads 35 cent; user confirms 3.5 cent; GET and /screen both use 3.5 cent (1524.6 sq ft)."""
    db_path = tmp_path / "verify_area.db"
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
        ocr_dropped_decimal = (
            "District: Madurai\n"
            "Village: Simmakkal\n"
            "Survey No: 123/4A\n"
            "Extent: 35 cents\n"
            "Land Classification: Residential\n"
        )
        with patch(
            "app.api.routers.documents.extract_text_from_upload",
            return_value=ocr_dropped_decimal,
        ):
            with TestClient(app) as client:
                up = client.post(
                    "/api/v1/documents/upload",
                    files={"file": ("sample_35.png", b"\x89PNG\r\n\x1a\nSAMPLE", "image/png")},
                )
                assert up.status_code == 201, up.text
                doc_id = up.json()["id"]
                assert up.json()["extracted_area_value"] == 35.0
                assert up.json()["extracted_area_unit"] == "cent"

                area_only = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={"action": "confirm", "confirmed_area_value": 3.5,
                          "confirmed_area_unit": "cent"},
                )
                assert area_only.status_code == 422
                rev = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={
                        "action": "confirm",
                        "confirmed_area_value": 3.5,
                        "confirmed_area_unit": "cent",
                        "confirmed_survey_number": "123/4A",
                        "confirmed_locality_id": 1,
                        "confirmed_land_classification": "residential",
                    },
                )
                assert rev.status_code == 200, rev.text
                assert rev.json()["review_status"] == "confirmed"
                assert rev.json()["extracted_area_value"] == 3.5
                assert rev.json()["extracted_area_unit"] == "cent"

                got = client.get(f"/api/v1/documents/{doc_id}")
                assert got.status_code == 200, got.text
                assert got.json()["extracted_area_value"] == 3.5
                assert got.json()["extracted_area_unit"] == "cent"

                scr = client.post(
                    f"/api/v1/documents/{doc_id}/screen",
                    json={
                        "locality_id": 1,
                        "land_type": "residential",
                        "area_sqft": 1524.6,
                    },
                )
                assert scr.status_code == 200, scr.text
                area_check = next(c for c in scr.json()["checks"] if c["id"] == "area_consistency")
                assert area_check["status"] == "Matched", area_check
                assert "1,524.6 sq ft" in area_check["detail"]
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_review_confirm_requires_confirmed_area_and_unit_but_reject_does_not(tmp_path: Path) -> None:
    """confirm without confirmed_area_value or confirmed_area_unit returns 422; reject needs neither."""
    db_path = tmp_path / "verify_review_422.db"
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
        ocr_text = "District: Madurai\nVillage: Simmakkal\nSurvey No: 12/3\nExtent: 35 cents\nResidential\n"
        with patch("app.api.routers.documents.extract_text_from_upload", return_value=ocr_text):
            with TestClient(app) as client:
                up = client.post(
                    "/api/v1/documents/upload",
                    files={"file": ("sample_422.png", b"\x89PNG\r\n\x1a\nSAMPLE", "image/png")},
                )
                assert up.status_code == 201, up.text
                doc_id = up.json()["id"]

                # Missing confirmed_area_value -> 422
                r_no_val = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={"action": "confirm", "confirmed_area_unit": "cent"},
                )
                assert r_no_val.status_code == 422, r_no_val.text
                assert "confirmed_area_value" in r_no_val.json()["detail"]

                # Missing confirmed_area_unit -> 422
                r_no_unit = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={"action": "confirm", "confirmed_area_value": 3.5},
                )
                assert r_no_unit.status_code == 422, r_no_unit.text
                assert "confirmed_area_unit" in r_no_unit.json()["detail"]

                # Reject requires neither -> 200
                r_reject = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={"action": "reject"},
                )
                assert r_reject.status_code == 200, r_reject.text
                assert r_reject.json()["review_status"] == "rejected"
    finally:
        app.dependency_overrides.clear()
        engine.dispose()


def test_review_confirm_corrects_all_four_fields_and_rejects_invalid_values(tmp_path: Path) -> None:
    """OCR reads 123/44; user confirms 123/4A, locality 2, commercial; invalid inputs return 422."""
    db_path = tmp_path / "verify_all_fields.db"
    engine = create_engine(f"sqlite:///{db_path.as_posix()}", connect_args={"check_same_thread": False})
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    Base.metadata.create_all(bind=engine)

    with TestingSessionLocal() as db:
        db.add_all([
            Locality(id=1, name="Simmakkal", zone_type="core", latitude=9.9252, longitude=78.1198),
            Locality(id=2, name="Anna Nagar", zone_type="urban", latitude=9.9200, longitude=78.1400),
        ])
        db.commit()

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        ocr_text = "District: Madurai\nVillage: Simmakkal\nSurvey No: 123/44\nExtent: 35 cents\nResidential\n"
        with patch("app.api.routers.documents.extract_text_from_upload", return_value=ocr_text):
            with TestClient(app) as client:
                up = client.post(
                    "/api/v1/documents/upload",
                    files={"file": ("sample_fields.png", b"\x89PNG\r\n\x1a\nSAMPLE", "image/png")},
                )
                assert up.status_code == 201, up.text
                doc_id = up.json()["id"]
                assert up.json()["upload_timestamp"].endswith(("Z", "+00:00"))

                # Invalid survey number -> 422
                bad_survey = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={
                        "action": "confirm",
                        "confirmed_area_value": 3.5,
                        "confirmed_area_unit": "cent",
                        "confirmed_survey_number": "KUMARAN NAME",
                        "confirmed_locality_id": 1,
                        "confirmed_land_classification": "residential",
                    },
                )
                assert bad_survey.status_code == 422, bad_survey.text

                # Unknown locality -> 422
                bad_loc = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={
                        "action": "confirm",
                        "confirmed_area_value": 3.5,
                        "confirmed_area_unit": "cent",
                        "confirmed_locality_id": 9999,
                        "confirmed_survey_number": "123/4A",
                        "confirmed_land_classification": "residential",
                    },
                )
                assert bad_loc.status_code == 422, bad_loc.text

                # Invalid classification -> 422
                bad_cls = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={
                        "action": "confirm",
                        "confirmed_area_value": 3.5,
                        "confirmed_area_unit": "cent",
                        "confirmed_land_classification": "palace",
                        "confirmed_survey_number": "123/4A",
                        "confirmed_locality_id": 1,
                    },
                )
                assert bad_cls.status_code == 422, bad_cls.text

                # Valid correction of all four fields -> 200
                ok = client.post(
                    f"/api/v1/documents/{doc_id}/review",
                    json={
                        "action": "confirm",
                        "confirmed_area_value": 3.5,
                        "confirmed_area_unit": "cent",
                        "confirmed_survey_number": "123/4A",
                        "confirmed_locality_id": 2,
                        "confirmed_land_classification": "commercial",
                    },
                )
                assert ok.status_code == 200, ok.text
                body = ok.json()
                assert body["survey_number"] == "123/4A"
                assert body["locality_id"] == 2
                assert body["locality_name"] == "Anna Nagar"
                assert body["land_classification"] == "commercial"
                assert body["extracted_area_value"] == 3.5

                got = client.get(f"/api/v1/documents/{doc_id}").json()
                assert got["survey_number"] == "123/4A"
                assert got["locality_name"] == "Anna Nagar"
                assert got["land_classification"] == "commercial"

                scr = client.post(
                    f"/api/v1/documents/{doc_id}/screen",
                    json={
                        "locality_id": 2,
                        "land_type": "commercial",
                        "area_sqft": 1524.6,
                    },
                ).json()
                by_id = {c["id"]: c for c in scr["checks"]}
                assert by_id["locality_match"]["status"] == "Matched"
                assert by_id["land_classification"]["status"] == "Matched"
                assert by_id["area_consistency"]["status"] == "Matched"
                assert "123/4A" in by_id["survey_number_format"]["detail"]
    finally:
        app.dependency_overrides.clear()
        engine.dispose()



