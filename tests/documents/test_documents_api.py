"""Tests for patta/chitta HTTP API, owner-line redaction, fuzzy locality matching, and PDF uploads."""

from __future__ import annotations

import io
import sys
from pathlib import Path
from unittest.mock import patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image
from rapidfuzz import fuzz
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for path in (PROJECT_ROOT, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.api.routers import documents as documents_router  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from app.models.patta_chitta_document import PattaChittaDocument  # noqa: E402
from backend.documents.cli import submit_document  # noqa: E402
from backend.documents.fields import extract_all_fields  # noqa: E402
from backend.documents.ocr import redact_owner_lines  # noqa: E402
from backend.documents.pipeline import (  # noqa: E402
    match_locality_fuzzy,
    pdf_support_available,
    render_pdf_first_page_to_png,
)


@pytest.fixture
def api_env():
    """Isolated in-memory SQLite DB + FastAPI TestClient for /api/v1/documents endpoints."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSessionLocal() as seed_db:
        seed_db.add_all(
            [
                Locality(
                    name="Tallakulam",
                    latitude=9.9365,
                    longitude=78.1345,
                    zone_type="developed",
                ),
                Locality(
                    name="Simmakkal",
                    latitude=9.9260,
                    longitude=78.1215,
                    zone_type="core",
                ),
                Locality(
                    name="Goripalayam",
                    latitude=9.9315,
                    longitude=78.1310,
                    zone_type="core",
                ),
            ]
        )
        seed_db.commit()

    app = FastAPI()
    app.include_router(documents_router.router, prefix="/api/v1")

    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db

    with TestClient(app) as client:
        yield client, TestingSessionLocal


def _make_png_bytes() -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (320, 120), color="white").save(buf, format="PNG")
    return buf.getvalue()


def _make_pdf_bytes(text: str = "Patta Extract - S.No: 123/4A") -> bytes:
    pymupdf = pytest.importorskip("pymupdf", exc_type=ImportError)
    doc = pymupdf.open()
    page = doc.new_page(width=400, height=200)
    page.insert_text((36, 72), text, fontsize=12)
    pdf_bytes = doc.tobytes()
    doc.close()
    return pdf_bytes


# --- 1. Owner-line redaction tests ---


def test_redact_owner_lines_strips_owner_patterns_and_preserves_parcel_fields() -> None:
    sample_ocr = (
        "TAMIL NADU PATTA / CHITTA EXTRACT\n"
        "Pattadar: Murugan S/o Raman\n"
        "Owner Name: Lakshmi Narayanan\n"
        "Name of owner: S. Velmurugan\n"
        "Name: A. Kumar\n"
        "பெயர்: முருகன்\n"
        "Village Name: Tallakulam\n"
        "Survey No: 123/4A\n"
        "Extent: 2400 sq.ft\n"
        "Classification: Residential house site\n"
    )

    # Field extraction on UNREDACTED text must succeed cleanly
    extracted = extract_all_fields(sample_ocr)
    assert extracted["survey_number"] == "123/4A"
    assert extracted["area"] == (2400.0, "sqft")
    assert extracted["classification"] == "residential"
    assert extracted["locality"] == "Tallakulam"

    # Redacted text must strip every owner/pattadar/name line while keeping parcel data
    redacted = redact_owner_lines(sample_ocr)
    for forbidden in ("Murugan", "Lakshmi", "Velmurugan", "Kumar", "முருகன்", "Pattadar"):
        assert forbidden not in redacted
    assert "Village Name: Tallakulam" in redacted
    assert "Survey No: 123/4A" in redacted
    assert "Extent: 2400 sq.ft" in redacted
    assert "Classification: Residential house site" in redacted


def test_cli_submit_persists_redacted_ocr_text_without_affecting_extraction(tmp_path: Path) -> None:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    img_path = tmp_path / "patta.png"
    img_path.write_bytes(_make_png_bytes())

    sample_ocr = (
        "Pattadar: Secret Owner Name\n"
        "Village: Tallakulam\n"
        "S.No: 77/2B\n"
        "Extent: 5.5 cents\n"
        "Land Classification: Agricultural wet land (Nanjai)\n"
    )

    with Session(engine) as session:
        submission, _ = submit_document(
            session,
            img_path,
            {"locality": "Tallakulam", "survey_number": "77/2B"},
            ocr_text_override=sample_ocr,
        )
        assert "Secret Owner Name" not in submission.ocr_text
        assert "Pattadar" not in submission.ocr_text
        assert "S.No: 77/2B" in submission.ocr_text
        assert '"survey_number": "77/2B"' in submission.extracted_json
        assert '"classification": "agricultural"' in submission.extracted_json


# --- 2. Fuzzy locality matching tests ---


def test_fuzzy_locality_exact_alias_success() -> None:
    res = match_locality_fuzzy("Village: Thallakulam, S.No: 12/3")
    assert res.locality_name == "Tallakulam"
    assert res.method == "exact"
    assert res.score == 100.0


def test_fuzzy_locality_typo_match_success() -> None:
    res = match_locality_fuzzy("Village: Talakulam\nS.No: 45/1A")
    assert res.locality_name == "Tallakulam"
    assert res.method == "fuzzy"
    assert res.score >= 80.0


def test_fuzzy_locality_no_match_returns_none() -> None:
    res = match_locality_fuzzy("Village: UnknownRemoteHamletXYZ\nS.No: 9/1")
    assert res.locality_name is None
    assert res.method == "none"


def test_fuzzy_locality_threshold_boundary() -> None:
    text = "Village: Simakal"
    baseline = match_locality_fuzzy(text, threshold=0.0)
    assert baseline.locality_name == "Simmakkal"
    assert baseline.method == "fuzzy"
    boundary_score = baseline.score

    at_threshold = match_locality_fuzzy(text, threshold=boundary_score)
    assert at_threshold.locality_name == "Simmakkal"
    assert at_threshold.method == "fuzzy"
    assert at_threshold.score == boundary_score

    above_threshold = match_locality_fuzzy(text, threshold=round(boundary_score + 0.01, 2))
    assert above_threshold.locality_name is None
    assert above_threshold.method == "none"


# --- 3. PDF upload end-to-end & API tests ---


def test_pdf_upload_end_to_end_redaction_and_get(api_env, tmp_path: Path) -> None:
    client, SessionLocal = api_env
    pdf_bytes = _make_pdf_bytes("Patta Extract - Tallakulam - S.No: 123/4A")

    # Verify PDF first-page rendering produces a valid readable PNG
    rendered = render_pdf_first_page_to_png(pdf_bytes, tmp_path / "out.png")
    assert rendered.is_file()
    with Image.open(rendered) as img:
        assert img.width > 0 and img.height > 0

    ocr_output = (
        "Pattadar Name: K. Sundaram\n"
        "Owner: R. Meenakshi\n"
        "Village: Talakulam\n"
        "Survey No: 123/4A\n"
        "Extent: 2400 sq.ft\n"
        "Classification: Residential house site\n"
    )

    with patch("backend.documents.ocr.pytesseract.image_to_string", return_value=ocr_output):
        resp = client.post(
            "/api/v1/documents/upload",
            files={"file": ("patta_sample.pdf", pdf_bytes, "application/pdf")},
            data={
                "user_locality": "Simmakkal",
                "user_survey_number": "999/9Z",
            },
        )

    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["review_status"] == "pending"
    assert body["survey_number"] == "123/4A"
    assert body["extracted_area_value"] == 2400.0
    assert body["extracted_area_unit"] == "sqft"
    assert body["land_classification"] == "residential"
    assert body["locality_name"] == "Tallakulam"
    assert body["locality_id"] is not None
    assert body["extraction_confidence"] > 0.8

    # Redaction verified in API response and persisted DB row
    assert "Sundaram" not in body["redacted_ocr_text"]
    assert "Meenakshi" not in body["redacted_ocr_text"]
    assert "Survey No: 123/4A" in body["redacted_ocr_text"]

    # Non-blocking validation warnings surfaced for mismatched user inputs
    assert len(body["validation_warnings"]) == 2
    assert any("locality" in w for w in body["validation_warnings"])
    assert any("survey_number" in w for w in body["validation_warnings"])

    with SessionLocal() as db:
        row = db.get(PattaChittaDocument, body["id"])
        assert row is not None
        assert "Sundaram" not in row.redacted_ocr_text
        assert row.locality_id == body["locality_id"]

    # GET /api/v1/documents/{id}
    get_resp = client.get(f"/api/v1/documents/{body['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == body["id"]
    assert get_resp.json()["redacted_ocr_text"] == body["redacted_ocr_text"]


def test_garbled_ocr_low_confidence_and_null_locality(api_env) -> None:
    client, _ = api_env
    garbled = "Owner: Hidden Person\n### @@@ xyz 9912 garbled noise ###"

    with patch("backend.documents.ocr.pytesseract.image_to_string", return_value=garbled):
        resp = client.post(
            "/api/v1/documents/upload",
            files={"file": ("scan.png", _make_png_bytes(), "image/png")},
        )

    assert resp.status_code == 201
    body = resp.json()
    assert body["locality_id"] is None
    assert body["survey_number"] is None
    assert body["extraction_confidence"] == 0.0
    assert body["review_status"] == "pending"
    assert "Hidden Person" not in body["redacted_ocr_text"]


def test_upload_rejects_unsupported_and_corrupt_files(api_env) -> None:
    client, _ = api_env

    bad_ext = client.post(
        "/api/v1/documents/upload",
        files={"file": ("notes.txt", b"hello", "text/plain")},
    )
    assert bad_ext.status_code == 400

    corrupt_pdf = client.post(
        "/api/v1/documents/upload",
        files={"file": ("broken.pdf", b"not-a-real-pdf", "application/pdf")},
    )
    if pdf_support_available():
        assert corrupt_pdf.status_code == 400
    else:
        assert corrupt_pdf.status_code == 503
        assert "PDF support is unavailable" in corrupt_pdf.json()["detail"]


def test_missing_pymupdf_allows_image_upload_and_returns_503_for_pdf(
    api_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = api_env
    monkeypatch.setitem(sys.modules, "pymupdf", None)
    pdf_support_available.cache_clear()
    try:
        assert pdf_support_available() is False

        # App module remains importable
        import app.main  # noqa: F401

        # Image upload still succeeds (201)
        ocr_text = "Village: Tallakulam\nS.No: 44/1A\nExtent: 1800 sqft\nResidential"
        with patch("backend.documents.ocr.pytesseract.image_to_string", return_value=ocr_text):
            img_resp = client.post(
                "/api/v1/documents/upload",
                files={"file": ("clean.png", _make_png_bytes(), "image/png")},
            )
        assert img_resp.status_code == 201
        assert img_resp.json()["survey_number"] == "44/1A"

        # PDF upload returns 503 with clear message
        pdf_resp = client.post(
            "/api/v1/documents/upload",
            files={"file": ("sample.pdf", b"%PDF-1.4 fake", "application/pdf")},
        )
        assert pdf_resp.status_code == 503
        assert (
            "PDF support is unavailable on this machine, please upload a PNG or JPG."
            in pdf_resp.json()["detail"]
        )
    finally:
        pdf_support_available.cache_clear()


# --- 4. Review confirm/reject transition tests ---


def test_review_confirm_and_reject_transitions(api_env) -> None:
    client, _ = api_env
    ocr_text = "Village: Simmakkal\nS.No: 10/1\nExtent: 1200 sqft\nResidential"

    with patch("backend.documents.ocr.pytesseract.image_to_string", return_value=ocr_text):
        r1 = client.post(
            "/api/v1/documents/upload",
            files={"file": ("doc1.png", _make_png_bytes(), "image/png")},
        )
        r2 = client.post(
            "/api/v1/documents/upload",
            files={"file": ("doc2.png", _make_png_bytes(), "image/png")},
        )

    doc1_id = r1.json()["id"]
    doc2_id = r2.json()["id"]

    # Confirm pending -> confirmed
    confirm_resp = client.post(
        f"/api/v1/documents/{doc1_id}/review",
        json={"action": "confirm"},
    )
    assert confirm_resp.status_code == 200
    assert confirm_resp.json()["review_status"] == "confirmed"

    # Re-reviewing confirmed document -> 409 Conflict
    second_resp = client.post(
        f"/api/v1/documents/{doc1_id}/review",
        json={"action": "reject"},
    )
    assert second_resp.status_code == 409

    # Reject pending -> rejected
    reject_resp = client.post(
        f"/api/v1/documents/{doc2_id}/review",
        json={"action": "reject"},
    )
    assert reject_resp.status_code == 200
    assert reject_resp.json()["review_status"] == "rejected"

    # Re-reviewing rejected document -> 409 Conflict
    third_resp = client.post(
        f"/api/v1/documents/{doc2_id}/review",
        json={"action": "confirm"},
    )
    assert third_resp.status_code == 409

    # Unknown document -> 404
    assert client.get("/api/v1/documents/999999").status_code == 404
    assert (
        client.post("/api/v1/documents/999999/review", json={"action": "confirm"}).status_code
        == 404
    )


# --- 5. Schema & API privacy invariant: no owner-name field anywhere ---


def test_no_owner_name_column_or_response_field_exists(api_env) -> None:
    forbidden_substrings = ("owner", "pattadar", "holder", "raw_ocr")

    # 1. SQLAlchemy ORM model columns
    col_names = [col.name.lower() for col in PattaChittaDocument.__table__.columns]
    for col in col_names:
        for bad in forbidden_substrings:
            assert bad not in col, f"Forbidden column name detected: {col}"

    # 2. All three API endpoint responses
    client, _ = api_env
    ocr_text = (
        "Pattadar: Private Individual\n"
        "Village: Goripalayam\n"
        "S.No: 88/3C\n"
        "Extent: 1.5 acres\n"
        "Classification: Agricultural dry land (Punjai)\n"
    )
    with patch("backend.documents.ocr.pytesseract.image_to_string", return_value=ocr_text):
        upload_resp = client.post(
            "/api/v1/documents/upload",
            files={"file": ("patta.png", _make_png_bytes(), "image/png")},
        )
    doc_id = upload_resp.json()["id"]
    get_resp = client.get(f"/api/v1/documents/{doc_id}")
    review_resp = client.post(
        f"/api/v1/documents/{doc_id}/review",
        json={"action": "confirm"},
    )

    for resp in (upload_resp, get_resp, review_resp):
        assert resp.status_code in (200, 201)
        payload = resp.json()
        for key in payload.keys():
            for bad in forbidden_substrings:
                assert bad not in key.lower(), f"Forbidden response key detected: {key}"
        assert "Private Individual" not in payload["redacted_ocr_text"]
