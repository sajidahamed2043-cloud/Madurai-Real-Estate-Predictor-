"""Unit and API tests for guideline values, CSV import, and three-way comparison."""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (ROOT_DIR, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app import main as app_main  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.guideline.import_csv import import_guideline_csv_text  # noqa: E402
from backend.guideline.models import GuidelineValue  # noqa: E402
from backend.guideline.service import (  # noqa: E402
    InvalidRateError,
    InvalidUnitError,
    UnknownLocalityError,
    create_guideline_value,
    load_unit_factors,
    normalize_rate_to_sqft,
    summarize_guideline_comparison,
)


# ---------------------------------------------------------------------------
# Unit tests: conversion, median, ratios, sample exclusion, nulls, low_support
# ---------------------------------------------------------------------------


def test_unit_conversion_from_config_and_rejects_bad_inputs() -> None:
    factors = load_unit_factors()
    assert factors["per_sqft"] == pytest.approx(1.0)
    assert factors["per_sqm"] == pytest.approx(10.7639)
    assert factors["per_cent"] == pytest.approx(435.6)
    assert factors["per_acre"] == pytest.approx(43560.0)

    assert normalize_rate_to_sqft(1500.0, "per_sqft") == pytest.approx(1500.0)
    assert normalize_rate_to_sqft(10763.9, "per_sqm") == pytest.approx(1000.0, abs=1e-2)
    assert normalize_rate_to_sqft(435600.0, "per_cent") == pytest.approx(1000.0, abs=1e-2)
    assert normalize_rate_to_sqft(43560000.0, "per_acre") == pytest.approx(1000.0, abs=1e-2)

    for bad_rate in (0, 0.0, -500.0, float("nan"), float("inf"), True, "1000"):
        with pytest.raises(InvalidRateError):
            normalize_rate_to_sqft(bad_rate, "per_sqft")

    with pytest.raises(InvalidUnitError):
        normalize_rate_to_sqft(1000.0, "per_ground")


def _make_row(
    rate_per_sqft: float,
    *,
    is_sample: bool = False,
    land_type: str | None = "residential",
    as_of_date: datetime.date = datetime.date(2024, 7, 1),
    source_url: str | None = "https://tnreginet.gov.in/",
) -> GuidelineValue:
    return GuidelineValue(
        locality_id=1,
        street_name="Test Street",
        land_type=land_type,
        rate_value=rate_per_sqft,
        rate_unit="per_sqft",
        rate_per_sqft=rate_per_sqft,
        source_url=source_url,
        source_note="TNREGINET test",
        as_of_date=as_of_date,
        is_sample=is_sample,
    )


def test_summary_sample_only_and_empty_returns_unavailable_with_nulls() -> None:
    empty_res = summarize_guideline_comparison(
        [], asking_price_per_sqft=9000.0, predicted_price_per_sqft=8000.0
    )
    assert empty_res["available"] is False
    assert empty_res["median"] is None
    assert empty_res["min"] is None
    assert empty_res["max"] is None
    assert empty_res["count"] is None
    assert empty_res["as_of_date"] is None
    assert empty_res["ratios"]["asking_vs_guideline"] is None
    assert empty_res["ratios"]["estimate_vs_guideline"] is None
    assert empty_res["ratios"]["asking_vs_estimate"] == pytest.approx(1.12, abs=0.01)

    sample_only = summarize_guideline_comparison(
        [_make_row(2000.0, is_sample=True), _make_row(3000.0, is_sample=True)],
        asking_price_per_sqft=9000.0,
        predicted_price_per_sqft=8000.0,
    )
    assert sample_only["available"] is False
    assert sample_only["median"] is None
    assert sample_only["count"] is None


def test_summary_median_for_1_2_odd_even_rows_and_low_support_and_ratios() -> None:
    # 1 row -> available=True, low_support=True
    s1 = summarize_guideline_comparison(
        [_make_row(2000.0)],
        asking_price_per_sqft=4000.0,
        predicted_price_per_sqft=5000.0,
    )
    assert s1["available"] is True
    assert s1["low_support"] is True
    assert s1["median"] == 2000.0
    assert s1["min"] == 2000.0
    assert s1["max"] == 2000.0
    assert s1["count"] == 1
    assert s1["ratios"]["asking_vs_guideline"] == 2.0
    assert s1["ratios"]["estimate_vs_guideline"] == 2.5
    assert s1["ratios"]["asking_vs_estimate"] == 0.8

    # 2 rows -> even median (mean of two), low_support=False
    s2 = summarize_guideline_comparison([_make_row(1000.0), _make_row(3000.0)])
    assert s2["low_support"] is False
    assert s2["median"] == 2000.0
    assert s2["min"] == 1000.0
    assert s2["max"] == 3000.0

    # 3 rows (odd) -> middle value, latest as_of_date
    s3 = summarize_guideline_comparison(
        [
            _make_row(1000.0, as_of_date=datetime.date(2023, 4, 1)),
            _make_row(5000.0, as_of_date=datetime.date(2024, 7, 1)),
            _make_row(2500.0, as_of_date=datetime.date(2024, 1, 1)),
        ]
    )
    assert s3["median"] == 2500.0
    assert s3["count"] == 3
    assert s3["as_of_date"] == "2024-07-01"

    # 4 rows (even) -> average of middle two
    s4 = summarize_guideline_comparison(
        [_make_row(1000.0), _make_row(2000.0), _make_row(4000.0), _make_row(9000.0)]
    )
    assert s4["median"] == 3000.0
    assert s4["count"] == 4


# ---------------------------------------------------------------------------
# API & CSV import tests (isolated throwaway SQLite DB, never touches dev.db)
# ---------------------------------------------------------------------------


@pytest.fixture()
def guideline_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    db_file = tmp_path / "guideline_test.db"
    engine = create_engine(f"sqlite:///{db_file}", connect_args={"check_same_thread": False})
    Base.metadata.create_all(bind=engine)
    GuidelineValue.__table__.create(bind=engine, checkfirst=True)
    SessionLocal = sessionmaker(bind=engine, autocommit=False, autoflush=False)

    with SessionLocal() as db:
        db.add_all(
            [
                Locality(
                    id=1,
                    name="Simmakkal",
                    zone_type="core",
                    latitude=9.926,
                    longitude=78.117,
                ),
                Locality(
                    id=6,
                    name="Anna Nagar",
                    zone_type="developed",
                    latitude=9.924,
                    longitude=78.148,
                ),
            ]
        )
        db.commit()

    def _override_get_db():
        with SessionLocal() as session:
            yield session

    monkeypatch.delenv("ADMIN_API_KEY", raising=False)
    app_main.app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app_main.app) as client:
            yield client, SessionLocal
    finally:
        app_main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_admin_key_enforcement_on_guideline_mutations_and_public_get(
    guideline_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = guideline_env
    monkeypatch.setenv("ADMIN_API_KEY", "secret-guideline-key")

    # Public GET works without key
    assert client.get("/api/v1/guideline-values").status_code == 200

    payload = {
        "locality_id": 6,
        "street_name": "80ft Main Road",
        "land_type": "residential",
        "rate_value": 2400.0,
        "rate_unit": "per_sqft",
        "source_url": "https://tnreginet.gov.in/",
        "source_note": "TNREGINET SRO Madurai North",
        "as_of_date": "2024-07-01",
    }

    # Missing/wrong key -> 401
    assert client.post("/api/v1/guideline-values", json=payload).status_code == 401
    assert (
        client.post(
            "/api/v1/guideline-values", json=payload, headers={"X-Admin-Key": "wrong"}
        ).status_code
        == 401
    )

    # Valid key -> 201
    ok = client.post(
        "/api/v1/guideline-values",
        json=payload,
        headers={"X-Admin-Key": "secret-guideline-key"},
    )
    assert ok.status_code == 201
    assert ok.json()["rate_per_sqft"] == pytest.approx(2400.0)


def test_csv_import_dry_run_unmatched_and_bad_rates_rejected(guideline_env) -> None:
    client, SessionLocal = guideline_env
    csv_body = (
        "locality,street_name,land_type,rate_value,rate_unit,source_url,source_note,as_of_date\n"
        "Anna Nagar,80ft Road,residential,2400,per_sqft,https://tnreginet.gov.in/,SRO lookup,2024-07-01\n"
        "Anna Nagar,2nd Cross,residential,21527.8,per_sqm,https://tnreginet.gov.in/,SRO lookup,2024-07-01\n"
        "TotallyUnknownVillageXYZ,Main St,residential,1500,per_sqft,,Unknown test,2024-07-01\n"
        "Simmakkal,West Masi,commercial,-100,per_sqft,,Bad negative rate,2024-07-01\n"
    )

    # Dry-run: matches 2, unmatched 1, rejected 1, inserted 0
    dry = client.post(
        "/api/v1/guideline-values/import?dry_run=true",
        files={"file": ("test.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert dry.status_code == 200
    dry_data = dry.json()
    assert dry_data["dry_run"] is True
    assert dry_data["matched"] == 2
    assert dry_data["inserted"] == 0
    assert dry_data["unmatched"] == 1
    assert dry_data["rejected"] == 1

    with SessionLocal() as db:
        assert db.scalars(select(GuidelineValue)).all() == []

    # Real import: inserts 2 rows
    real = client.post(
        "/api/v1/guideline-values/import",
        files={"file": ("test.csv", csv_body.encode("utf-8"), "text/csv")},
    )
    assert real.status_code == 200
    assert real.json()["inserted"] == 2
    assert real.json()["unmatched"] == 1
    assert real.json()["rejected"] == 1

    # Manual entry with unknown locality -> 404; non-positive rate -> 400
    bad_loc = client.post(
        "/api/v1/guideline-values",
        json={
            "locality_id": 999,
            "street_name": "Nowhere",
            "rate_value": 1000.0,
            "rate_unit": "per_sqft",
            "source_note": "test",
            "as_of_date": "2024-07-01",
        },
    )
    assert bad_loc.status_code == 404

    bad_rate = client.post(
        "/api/v1/guideline-values",
        json={
            "locality_id": 6,
            "street_name": "Zero St",
            "rate_value": 0.0,
            "rate_unit": "per_sqft",
            "source_note": "test",
            "as_of_date": "2024-07-01",
        },
    )
    assert bad_rate.status_code == 400


def test_fair_price_includes_three_way_guideline_block_real_vs_sample_only(guideline_env) -> None:
    client, SessionLocal = guideline_env

    # Simmakkal (id=1): sample-only rows -> available=False
    with SessionLocal() as db:
        create_guideline_value(
            db,
            locality_id=1,
            street_name="Sample Street",
            land_type="residential",
            rate_value=3000.0,
            rate_unit="per_sqft",
            source_note="Sample row",
            as_of_date="2024-07-01",
            is_sample=True,
        )
        # Anna Nagar (id=6): 2 real rows -> available=True, low_support=False
        create_guideline_value(
            db,
            locality_id=6,
            street_name="80ft Road",
            land_type="residential",
            rate_value=2400.0,
            rate_unit="per_sqft",
            source_url="https://tnreginet.gov.in/",
            source_note="SRO lookup",
            as_of_date="2024-07-01",
            is_sample=False,
        )
        create_guideline_value(
            db,
            locality_id=6,
            street_name="2nd Main Street",
            land_type="residential",
            rate_value=2800.0,
            rate_unit="per_sqft",
            source_url="https://tnreginet.gov.in/",
            source_note="SRO lookup",
            as_of_date="2024-07-01",
            is_sample=False,
        )

    # Check Simmakkal -> guideline.available is False, all numbers None
    ctx1 = client.get("/api/v1/localities/1/context").json()
    p1 = {
        **ctx1["model_features"],
        "land_type": ctx1["default_land_type"],
        "area_sqft": ctx1["typical_area_sqft"],
        "road_width_ft": ctx1["typical_road_width_ft"],
        "asking_price_per_sqft": 9000.0,
    }
    res1 = client.post("/api/v1/valuation/fair-price", json=p1)
    assert res1.status_code == 200
    g1 = res1.json()["guideline"]
    assert g1["available"] is False
    assert g1["median"] is None
    assert g1["count"] is None
    assert g1["ratios"]["asking_vs_guideline"] is None

    # Check Anna Nagar -> guideline.available is True, median=2600, min=2400, max=2800, count=2
    ctx6 = client.get("/api/v1/localities/6/context").json()
    p6 = {
        **ctx6["model_features"],
        "land_type": ctx6["default_land_type"],
        "area_sqft": ctx6["typical_area_sqft"],
        "road_width_ft": ctx6["typical_road_width_ft"],
        "asking_price_per_sqft": 7800.0,
    }
    res6 = client.post("/api/v1/valuation/fair-price", json=p6)
    assert res6.status_code == 200
    g6 = res6.json()["guideline"]
    assert g6["available"] is True
    assert g6["low_support"] is False
    assert g6["has_source_url"] is True
    assert g6["median"] == pytest.approx(2600.0)
    assert g6["min"] == pytest.approx(2400.0)
    assert g6["max"] == pytest.approx(2800.0)
    assert g6["count"] == 2
    assert g6["ratios"]["asking_vs_guideline"] == pytest.approx(3.0)
