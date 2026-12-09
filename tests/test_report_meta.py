"""Tests for GET /api/v1/report/meta and report config disclaimers/limitations."""

from __future__ import annotations

import datetime
import json
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for path in (ROOT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import app.main as app_main  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.guideline.models import GuidelineValue  # noqa: E402
from backend.report import build_report_meta, load_report_config  # noqa: E402
from ml.training.config import NO_LOCALITY_OUTPUT_DIR  # noqa: E402

FORBIDDEN_OVERCLAIMS = (
    "guaranteed",
    "certified",
    "legally valid",
    "safe to buy",
    "no fraud",
    "verified title",
)


def _assert_no_overclaims(payload: dict) -> None:
    strings: list[str] = []
    for v in payload.values():
        if isinstance(v, str):
            strings.append(v)
        elif isinstance(v, list):
            strings.extend(str(item) for item in v)
    for text in strings:
        low = text.lower()
        for phrase in FORBIDDEN_OVERCLAIMS:
            assert phrase not in low, f"Forbidden over-claim '{phrase}' found in: {text!r}"


def test_report_meta_endpoint_matches_calibration_and_config() -> None:
    cal = json.loads((NO_LOCALITY_OUTPUT_DIR / "calibration.json").read_text(encoding="utf-8"))
    cfg = load_report_config()

    with TestClient(app_main.app) as client:
        res = client.get("/api/v1/report/meta")
        assert res.status_code == 200
        body = res.json()

    assert body["is_synthetic_training_data"] is True
    assert "synthetic" in body["trained_on"].lower()
    assert body["model_variant"] == "no_locality"
    assert body["conformal_method"] == cal["method"]
    assert body["n_calibration"] == cal["n_calibration"]
    assert body["project_snapshot_as_of_date"] == "2026-10-01"
    assert body["reliability_thresholds_version"] == cfg.reliability_thresholds_version
    assert body["disclaimers"] == list(cfg.disclaimers)
    assert body["limitations"] == list(cfg.limitations)
    assert "generated_at" not in body
    assert len(body["disclaimers"]) >= 4
    assert len(body["limitations"]) >= 5
    _assert_no_overclaims(body)


def test_guideline_as_of_range_null_when_only_sample_or_empty_and_set_when_real_rows() -> None:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(bind=engine)
    SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
    cal = json.loads((NO_LOCALITY_OUTPUT_DIR / "calibration.json").read_text(encoding="utf-8"))

    with SessionLocal() as db:
        loc = Locality(name="Simmakkal", latitude=9.926, longitude=78.121, zone_type="core")
        db.add(loc)
        db.commit()
        db.refresh(loc)

        # Empty guideline table -> null
        meta_empty = build_report_meta(
            model_variant="no_locality",
            model_dir=NO_LOCALITY_OUTPUT_DIR,
            calibration=cal,
            db=db,
        )
        assert meta_empty["guideline_as_of_range"] is None

        # Only sample row -> still null
        db.add(
            GuidelineValue(
                locality_id=loc.id,
                street_name="Sample St",
                land_type="commercial",
                rate_value=5000.0,
                rate_unit="per_sqft",
                rate_per_sqft=5000.0,
                source_url=None,
                source_note="sample",
                as_of_date=datetime.date(2026, 1, 1),
                is_sample=True,
            )
        )
        db.commit()
        meta_sample = build_report_meta(
            model_variant="no_locality",
            model_dir=NO_LOCALITY_OUTPUT_DIR,
            calibration=cal,
            db=db,
        )
        assert meta_sample["guideline_as_of_range"] is None

        # Add two real rows -> returns exact min/max range
        db.add_all(
            [
                GuidelineValue(
                    locality_id=loc.id,
                    street_name="Real St 1",
                    land_type="commercial",
                    rate_value=6000.0,
                    rate_unit="per_sqft",
                    rate_per_sqft=6000.0,
                    source_url="https://tnreginet.gov.in",
                    source_note="TNREGINET",
                    as_of_date=datetime.date(2026, 4, 1),
                    is_sample=False,
                ),
                GuidelineValue(
                    locality_id=loc.id,
                    street_name="Real St 2",
                    land_type="residential",
                    rate_value=4500.0,
                    rate_unit="per_sqft",
                    rate_per_sqft=4500.0,
                    source_url="https://tnreginet.gov.in",
                    source_note="TNREGINET",
                    as_of_date=datetime.date(2026, 9, 15),
                    is_sample=False,
                ),
            ]
        )
        db.commit()
        meta_real = build_report_meta(
            model_variant="no_locality",
            model_dir=NO_LOCALITY_OUTPUT_DIR,
            calibration=cal,
            db=db,
        )
        assert meta_real["guideline_as_of_range"] == {
            "min": "2026-04-01",
            "max": "2026-09-15",
        }
        _assert_no_overclaims(meta_real)
