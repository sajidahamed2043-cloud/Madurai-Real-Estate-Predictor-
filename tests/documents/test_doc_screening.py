"""Unit and API tests for rule-based patta/chitta consistency screening (backend.doc_screening)."""

from __future__ import annotations

import logging
import sys
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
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
from backend.doc_screening import (  # noqa: E402
    SCREENING_DISCLAIMER,
    STATUS_CANNOT_VERIFY,
    STATUS_MATCHED,
    STATUS_NEEDS_ATTENTION,
    load_doc_screening_config,
    screen_document,
)

FORBIDDEN_WORDS = ("fraud", "fake", "illegal", "clear title", "safe")


def _confirmed_doc(**overrides) -> dict:
    base = {
        "locality_name": "Tallakulam",
        "survey_number": "123/4A",
        "extracted_area_value": 2400.0,
        "extracted_area_unit": "sqft",
        "land_classification": "residential",
        "redacted_ocr_text": "Village: Tallakulam\nS.No: 123/4A\nArea: 2400 sqft\nType: Residential",
        "review_status": "confirmed",
    }
    base.update(overrides)
    return base


def _entered(**overrides) -> dict:
    base = {
        "locality_name": "Tallakulam",
        "land_type": "residential",
        "area_sqft": 2400.0,
    }
    base.update(overrides)
    return base


def _check_by_id(result: dict, check_id: str) -> dict:
    for c in result["checks"]:
        if c["id"] == check_id:
            return c
    raise AssertionError(f"Check '{check_id}' not found in {result['checks']}")


def _assert_no_forbidden_words(result: dict) -> None:
    texts = [result["disclaimer"]] + [c["detail"] for c in result["checks"]]
    for text in texts:
        low = text.lower()
        for word in FORBIDDEN_WORDS:
            assert word not in low, f"Forbidden word '{word}' found in: {text!r}"


@pytest.mark.parametrize(
    ("doc_over", "ent_over", "expected_status"),
    [
        # Exact match
        ({"locality_name": "Tallakulam"}, {"locality_name": "Tallakulam"}, STATUS_MATCHED),
        # Close fuzzy match (>= 80% threshold)
        ({"locality_name": "Tallakulam"}, {"locality_name": "Tallakulam "}, STATUS_MATCHED),
        ({"locality_name": "Tallakulam"}, {"locality_name": "Thallakulam"}, STATUS_MATCHED),
        # Below fuzzy threshold -> Needs attention
        ({"locality_name": "Simmakkal"}, {"locality_name": "Tallakulam"}, STATUS_NEEDS_ATTENTION),
        # Missing in doc (and not in OCR) -> Cannot verify
        ({"locality_name": None, "redacted_ocr_text": "S.No 12/1"}, {"locality_name": "Tallakulam"}, STATUS_CANNOT_VERIFY),
        # Missing in entered -> Cannot verify
        ({"locality_name": "Tallakulam"}, {"locality_name": ""}, STATUS_CANNOT_VERIFY),
    ],
)
def test_locality_check_three_outcomes(doc_over: dict, ent_over: dict, expected_status: str) -> None:
    res = screen_document(_confirmed_doc(**doc_over), _entered(**ent_over))
    chk = _check_by_id(res, "locality_match")
    assert chk["status"] == expected_status
    _assert_no_forbidden_words(res)


@pytest.mark.parametrize(
    ("doc_val", "doc_unit", "ent_sqft", "expected_status"),
    [
        # Exact match in sqft
        (2400.0, "sqft", 2400.0, STATUS_MATCHED),
        # Unit conversions: ground, cent, acre, sqm
        (1.0, "ground", 2400.0, STATUS_MATCHED),
        (5.5, "cent", 2395.8, STATUS_MATCHED),
        (0.1, "acre", 4356.0, STATUS_MATCHED),
        (100.0, "sqm", 1076.39, STATUS_MATCHED),
        # Tolerance boundary: exactly 10.0% -> Matched; 10.1% -> Needs attention
        (2700.0, "sqft", 3000.0, STATUS_MATCHED),
        (2697.0, "sqft", 3000.0, STATUS_NEEDS_ATTENTION),
        (2400.0, "sqft", 3000.0, STATUS_NEEDS_ATTENTION),
        # Missing / unsupported unit -> Cannot verify
        (None, "sqft", 2400.0, STATUS_CANNOT_VERIFY),
        (2400.0, None, 2400.0, STATUS_CANNOT_VERIFY),
        (2.0, "hectare", 2400.0, STATUS_CANNOT_VERIFY),
        (2400.0, "sqft", 0.0, STATUS_CANNOT_VERIFY),
    ],
)
def test_area_check_unit_conversion_and_tolerance(
    doc_val, doc_unit, ent_sqft, expected_status: str
) -> None:
    res = screen_document(
        _confirmed_doc(extracted_area_value=doc_val, extracted_area_unit=doc_unit),
        _entered(area_sqft=ent_sqft),
    )
    chk = _check_by_id(res, "area_consistency")
    assert chk["status"] == expected_status
    _assert_no_forbidden_words(res)


@pytest.mark.parametrize(
    ("doc_class", "ent_lt", "expected_status"),
    [
        ("residential", "residential", STATUS_MATCHED),
        ("house site", "residential", STATUS_MATCHED),
        ("manai", "residential", STATUS_MATCHED),
        ("natham", "residential", STATUS_MATCHED),
        ("nanjai", "agricultural", STATUS_MATCHED),
        ("punjai", "agricultural", STATUS_MATCHED),
        ("dry", "agricultural", STATUS_MATCHED),
        ("wet", "agricultural", STATUS_MATCHED),
        ("shop", "commercial", STATUS_MATCHED),
        # Conflicting
        ("nanjai", "residential", STATUS_NEEDS_ATTENTION),
        ("commercial", "residential", STATUS_NEEDS_ATTENTION),
        ("house site", "commercial", STATUS_NEEDS_ATTENTION),
        # Missing or unmapped -> Cannot verify
        (None, "residential", STATUS_CANNOT_VERIFY),
        ("unknown", "residential", STATUS_CANNOT_VERIFY),
        ("industrial", "commercial", STATUS_CANNOT_VERIFY),
        ("poramboke", "agricultural", STATUS_CANNOT_VERIFY),
    ],
)
def test_land_classification_check_three_outcomes(
    doc_class, ent_lt: str, expected_status: str
) -> None:
    res = screen_document(
        _confirmed_doc(land_classification=doc_class),
        _entered(land_type=ent_lt),
    )
    chk = _check_by_id(res, "land_classification")
    assert chk["status"] == expected_status
    _assert_no_forbidden_words(res)


@pytest.mark.parametrize(
    ("survey_num", "expected_status"),
    [
        ("123/4A", STATUS_MATCHED),
        ("45", STATUS_MATCHED),
        ("12/3/4B", STATUS_MATCHED),
        ("ABC-??", STATUS_NEEDS_ATTENTION),
        ("123 / 4A!", STATUS_NEEDS_ATTENTION),
        (None, STATUS_CANNOT_VERIFY),
        ("", STATUS_CANNOT_VERIFY),
    ],
)
def test_survey_number_format_three_outcomes(survey_num, expected_status: str) -> None:
    res = screen_document(_confirmed_doc(survey_number=survey_num), _entered())
    chk = _check_by_id(res, "survey_number_format")
    assert chk["status"] == expected_status
    _assert_no_forbidden_words(res)


@pytest.mark.parametrize(
    ("doc_over", "expected_status"),
    [
        ({}, STATUS_MATCHED),
        ({"survey_number": None}, STATUS_NEEDS_ATTENTION),
        (
            {
                "locality_name": None,
                "survey_number": None,
                "extracted_area_value": None,
                "extracted_area_unit": None,
                "land_classification": None,
            },
            STATUS_CANNOT_VERIFY,
        ),
    ],
)
def test_required_fields_completeness_three_outcomes(doc_over: dict, expected_status: str) -> None:
    res = screen_document(_confirmed_doc(**doc_over), _entered())
    chk = _check_by_id(res, "required_fields")
    assert chk["status"] == expected_status
    _assert_no_forbidden_words(res)


@pytest.mark.parametrize("review_status", ["pending", "rejected", ""])
def test_unconfirmed_document_returns_all_cannot_verify(review_status: str) -> None:
    res = screen_document(_confirmed_doc(review_status=review_status), _entered())
    assert len(res["checks"]) == 5
    assert all(c["status"] == STATUS_CANNOT_VERIFY for c in res["checks"])
    assert all("confirm" in c["detail"].lower() for c in res["checks"])
    assert res["summary"] == {
        "matched": 0,
        "needs_attention": 0,
        "cannot_verify": 5,
        "total": 5,
    }
    _assert_no_forbidden_words(res)


def test_config_loaded_with_expected_keys() -> None:
    cfg = load_doc_screening_config()
    assert cfg.fuzzy_locality_threshold == 80.0
    assert cfg.short_locality_max_chars == 6
    assert cfg.short_locality_fuzzy_threshold == 95.0
    assert cfg.area_tolerance_pct == 10.0
    assert cfg.unit_to_sqft_factors["cent"] == 435.6
    assert cfg.land_classification_map["nanjai"] == "agricultural"
    assert cfg.land_classification_map["manai"] == "residential"


def test_locality_ocr_fallback_short_name_and_redaction_safety() -> None:
    # (a) Short locality name ("Sellur", 6 chars) must NOT match unrelated OCR text ("seller")
    res_unrelated = screen_document(
        _confirmed_doc(
            locality_name=None,
            redacted_ocr_text="Receipt from seller of cement and tiles\nS.No: 12/3",
        ),
        _entered(locality_name="Sellur"),
    )
    assert _check_by_id(res_unrelated, "locality_match")["status"] == STATUS_CANNOT_VERIFY

    # (b) Fail-closed privacy: screening no longer reads stored redacted_ocr_text fallback,
    # so missing structured locality stays Cannot verify even if OCR text mentions it.
    res_whole = screen_document(
        _confirmed_doc(
            locality_name=None,
            redacted_ocr_text="Village: Sellur\nS.No: 12/3",
        ),
        _entered(locality_name="Sellur"),
    )
    assert _check_by_id(res_whole, "locality_match")["status"] == STATUS_CANNOT_VERIFY

    # (c) Owner text is never used in locality match (only redacted_ocr_text is inspected)
    res_owner = screen_document(
        _confirmed_doc(
            locality_name=None,
            redacted_ocr_text="[OWNER LINE REDACTED]\nS.No: 12/3",
            owner_name="Sellur Ramasamy",
            raw_ocr_text="Owner: Sellur Ramasamy\nS.No: 12/3",
        ),
        _entered(locality_name="Sellur"),
    )
    assert _check_by_id(res_owner, "locality_match")["status"] == STATUS_CANNOT_VERIFY
    assert "ramasamy" not in str(res_owner).lower()


@pytest.fixture
def screen_api_env():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    TestingSessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

    with TestingSessionLocal() as db:
        loc_t = Locality(name="Tallakulam", latitude=9.9365, longitude=78.1345, zone_type="developed")
        loc_s = Locality(name="Simmakkal", latitude=9.9260, longitude=78.1215, zone_type="core")
        db.add_all([loc_t, loc_s])
        db.commit()
        db.refresh(loc_t)
        db.refresh(loc_s)

        doc_confirmed = PattaChittaDocument(
            locality_id=loc_t.id,
            survey_number="123/4A",
            extracted_area_value=1.0,
            extracted_area_unit="ground",
            land_classification="residential",
            redacted_ocr_text="[OWNER LINE REDACTED]\nVillage: Tallakulam\nS.No: 123/4A\nArea: 1 ground",
            extraction_confidence=0.95,
            review_status="confirmed",
        )
        doc_pending = PattaChittaDocument(
            locality_id=loc_t.id,
            survey_number="99/2B",
            extracted_area_value=2400.0,
            extracted_area_unit="sqft",
            land_classification="residential",
            redacted_ocr_text="Village: Tallakulam",
            extraction_confidence=0.80,
            review_status="pending",
        )
        db.add_all([doc_confirmed, doc_pending])
        db.commit()
        ids = {
            "tallakulam_id": loc_t.id,
            "simmakkal_id": loc_s.id,
            "confirmed_id": doc_confirmed.id,
            "pending_id": doc_pending.id,
        }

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
        yield client, ids


def test_screen_endpoint_happy_path_and_no_owner_in_response_or_logs(
    screen_api_env, caplog: pytest.LogCaptureFixture
) -> None:
    client, ids = screen_api_env
    with caplog.at_level(logging.DEBUG):
        res = client.post(
            f"/api/v1/documents/{ids['confirmed_id']}/screen",
            json={
                "locality_id": ids["tallakulam_id"],
                "land_type": "residential",
                "area_sqft": 2400.0,
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["document_id"] == ids["confirmed_id"]
    assert body["review_status"] == "confirmed"
    assert body["disclaimer"] == SCREENING_DISCLAIMER
    assert body["summary"] == {
        "matched": 5,
        "needs_attention": 0,
        "cannot_verify": 0,
        "total": 5,
    }
    _assert_no_forbidden_words(body)
    # Never expose or log owner data
    serialized = str(body).lower()
    assert "owner" not in serialized
    assert "pattadar" not in serialized
    assert "owner" not in caplog.text.lower()
    assert "pattadar" not in caplog.text.lower()


def test_screen_endpoint_unconfirmed_doc_and_error_codes(screen_api_env) -> None:
    client, ids = screen_api_env

    # Pending doc -> all Cannot verify
    pending_res = client.post(
        f"/api/v1/documents/{ids['pending_id']}/screen",
        json={
            "locality_id": ids["tallakulam_id"],
            "land_type": "residential",
            "area_sqft": 2400.0,
        },
    )
    assert pending_res.status_code == 200
    assert pending_res.json()["summary"]["cannot_verify"] == 5

    # Unknown document -> 404
    not_found = client.post(
        "/api/v1/documents/999999/screen",
        json={
            "locality_id": ids["tallakulam_id"],
            "land_type": "residential",
            "area_sqft": 2400.0,
        },
    )
    assert not_found.status_code == 404

    # Unknown locality -> 422
    bad_loc = client.post(
        f"/api/v1/documents/{ids['confirmed_id']}/screen",
        json={
            "locality_id": 999999,
            "land_type": "residential",
            "area_sqft": 2400.0,
        },
    )
    assert bad_loc.status_code == 422

    # Non-positive area -> 422
    bad_area = client.post(
        f"/api/v1/documents/{ids['confirmed_id']}/screen",
        json={
            "locality_id": ids["tallakulam_id"],
            "land_type": "residential",
            "area_sqft": -100.0,
        },
    )
    assert bad_area.status_code == 422
