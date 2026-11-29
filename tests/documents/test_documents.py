"""Tests for backend/documents (field extraction, comparison, review workflow, DB, and OCR)."""

from __future__ import annotations

import shutil
import sys
from pathlib import Path

import pytest
from PIL import Image, ImageDraw, ImageFont
from sqlalchemy import create_engine
from sqlalchemy.orm import Session

PROJECT_ROOT = Path(__file__).resolve().parents[2]
BACKEND_DIR = PROJECT_ROOT / "backend"
for path in (PROJECT_ROOT, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from app.db.base import Base  # noqa: E402
from backend.documents.cli import confirm_submission, run_cli, submit_document  # noqa: E402
from backend.documents.compare import compare_fields  # noqa: E402
from backend.documents.fields import (  # noqa: E402
    extract_area,
    extract_classification,
    extract_locality,
    extract_survey_number,
)
from backend.documents.models import DocumentSubmission  # noqa: E402
from backend.documents.ocr import extract_text, load_tesseract_cmd  # noqa: E402
from backend.documents.review import apply_user_corrections, build_review_payload  # noqa: E402


@pytest.fixture
def db_session() -> Session:
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(bind=engine)
    with Session(engine) as session:
        yield session


# --- 1. Pure-text field extraction tests (NO real images) ---


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Patta Extract - S.No: 123/4A, Madurai North Taluk", "123/4A"),
        ("Survey No. 45/2B1 registered in Tallakulam", "45/2B1"),
        ("Sy.No - 88/1C extent 2400 sq.ft", "88/1C"),
        ("Survey Number 502 residential plot", "502"),
        ("No survey reference in this paragraph", None),
    ],
)
def test_extract_survey_number(text: str, expected: str | None) -> None:
    assert extract_survey_number(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Total Extent: 2,400 sq.ft residential plot", (2400.0, "sqft")),
        ("Plot area is 1800 sqft near main road", (1800.0, "sqft")),
        ("Measured area: 223.5 sq m as per chitta", (223.5, "sqm")),
        ("Extent: 5.5 cents in Tallakulam village", (5.5, "cent")),
        ("Land extent 1.25 acres wet land", (1.25, "acre")),
        ("Site measures 2 grounds in Anna Nagar", (2.0, "ground")),
        ("No area mentioned here", None),
    ],
)
def test_extract_area_preserves_original_unit(
    text: str, expected: tuple[float, str] | None
) -> None:
    assert extract_area(text) == expected


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Classification: Residential house site", "residential"),
        ("Land type: Commercial retail complex", "commercial"),
        ("Chitta entry: Agricultural wet land (Nanjai)", "agricultural"),
        ("Plot zone: Industrial warehouse facility", "industrial"),
        ("Land classification: Unclassified parcel", "unknown"),
        ("General notice with no land class", None),
    ],
)
def test_extract_classification(text: str, expected: str | None) -> None:
    assert extract_classification(text) == expected


def test_extract_locality_alias_and_earliest_mention() -> None:
    assert extract_locality("Village: thallakulam, Taluk: Madurai North") == "Tallakulam"
    assert extract_locality("Patta for plot in KK Nagar Phase 2") == "K.K. Nagar"

    tallakulam_first = "Plot in Tallakulam adjoining Goripalayam road."
    goripalayam_first = "Plot in Goripalayam adjoining Tallakulam road."
    assert extract_locality(tallakulam_first) == "Tallakulam"
    assert extract_locality(goripalayam_first) == "Goripalayam"


# --- 2. Comparison tests ---


def test_compare_fields_all_statuses() -> None:
    extracted = {
        "locality": "Tallakulam",
        "survey_number": "123/4A",
        "area": (2400.0, "sqft"),
        "classification": None,
    }
    user_entries = {
        "locality": "tallakulam",          # match (case-insensitive)
        "survey_number": "123/4B",         # mismatch
        "area": (223.0, "sqm"),            # unit_mismatch
        "classification": "residential",   # missing_in_document
    }
    checks = {c.field: c.status for c in compare_fields(extracted, user_entries)}
    assert checks == {
        "locality": "match",
        "survey_number": "mismatch",
        "area": "unit_mismatch",
        "classification": "missing_in_document",
    }

    # Check missing_in_user
    checks2 = {
        c.field: c.status
        for c in compare_fields(
            {"locality": "Anna Nagar", "survey_number": "10/1", "area": (1200.0, "sqft"), "classification": "residential"},
            {"locality": None, "survey_number": "10/1", "area": None, "classification": ""},
        )
    }
    assert checks2 == {
        "locality": "missing_in_user",
        "survey_number": "match",
        "area": "missing_in_user",
        "classification": "missing_in_user",
    }


# --- 3. Review & document-verified workflow tests ---


def test_review_auto_extracted_is_not_verified() -> None:
    extracted = {
        "locality": "Tallakulam",
        "survey_number": "123/4A",
        "area": [2400.0, "sqft"],
        "classification": "residential",
    }
    payload = build_review_payload(extracted)
    assert payload["document_verified"] is False
    for field in ("locality", "survey_number", "area", "classification"):
        assert payload["fields"][field]["confirmed"] is False
        assert payload["fields"][field]["document_verified"] is False


def test_review_partial_confirmation_is_not_fully_verified() -> None:
    extracted = {
        "locality": "Tallakulam",
        "survey_number": "123/4A",
        "area": [2400.0, "sqft"],
        "classification": "residential",
    }
    payload = build_review_payload(extracted)

    # Confirm only 2 of 4 fields
    partial = apply_user_corrections(
        payload,
        corrections={"survey_number": "123/4B"},
        confirmed_fields=["locality"],
    )
    assert partial["fields"]["locality"]["document_verified"] is True
    assert partial["fields"]["survey_number"]["document_verified"] is True
    assert partial["fields"]["survey_number"]["final"] == "123/4B"
    assert partial["fields"]["area"]["document_verified"] is False
    assert partial["fields"]["classification"]["document_verified"] is False
    assert partial["document_verified"] is False

    # Confirm remaining fields -> now document_verified is True
    complete = apply_user_corrections(partial, confirmed_fields=["area", "classification"])
    assert complete["document_verified"] is True
    assert complete["final_fields"]["survey_number"] == "123/4B"


# --- 4. DB persistence tests ---


def test_db_submit_without_confirm_stays_unverified_and_confirm_verifies(
    db_session: Session,
) -> None:
    sample_ocr = (
        "TAMIL NADU PATTA EXTRACT\n"
        "Village: Tallakulam\n"
        "Survey No: 123/4A\n"
        "Extent: 2400 sq.ft\n"
        "Classification: Residential\n"
    )
    submission, checks = submit_document(
        db_session,
        image_path="sample_patta.png",
        user_entries={
            "locality": "Tallakulam",
            "survey_number": "123/4A",
            "area": "2400 sqft",
            "classification": "residential",
        },
        ocr_text_override=sample_ocr,
    )
    assert submission.id is not None
    assert submission.document_verified is False
    assert all(c["status"] == "match" for c in checks)

    # Without confirm, stays False in DB
    reloaded = db_session.get(DocumentSubmission, submission.id)
    assert reloaded is not None and reloaded.document_verified is False

    # Confirm all -> document_verified becomes True
    confirmed = confirm_submission(db_session, submission.id, accept_all=True)
    assert confirmed.document_verified is True

    # CLI show succeeds
    assert run_cli(["show", str(submission.id)], session=db_session) == 0


# --- 5. OCR wrapper test (tiny generated image; skipped if Tesseract not on PATH) ---


def test_ocr_wrapper_rejects_missing_and_non_image(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError):
        extract_text(tmp_path / "does_not_exist.png")

    txt_file = tmp_path / "not_an_image.txt"
    txt_file.write_text("hello", encoding="utf-8")
    with pytest.raises(ValueError, match="Unsupported document file"):
        extract_text(txt_file)


@pytest.mark.skipif(
    shutil.which("tesseract") is None and load_tesseract_cmd() is None,
    reason="Tesseract OCR binary not available",
)
def test_ocr_extracts_text_from_generated_image(tmp_path: Path) -> None:
    img_path = tmp_path / "tiny_patta.png"
    img = Image.new("RGB", (600, 140), color="white")
    draw = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=24)
    draw.text((20, 20), "Survey No 123/4A", fill="black", font=font)
    draw.text((20, 65), "Tallakulam 2400 sqft", fill="black", font=font)
    img.save(img_path)

    text = extract_text(img_path, lang="eng")
    assert "123/4A" in text
    assert extract_survey_number(text) == "123/4A"
    assert extract_locality(text) == "Tallakulam"
    assert extract_area(text) == (2400.0, "sqft")
