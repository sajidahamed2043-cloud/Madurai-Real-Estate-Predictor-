"""Unit and API tests for guideline values, CSV import, dedup/--replace, and three-way comparison."""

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


# ---------------------------------------------------------------------------
# 1. Unit conversion (each rate_unit via config constants) & validation
# ---------------------------------------------------------------------------


@pytest.mark.parametrize("rate_unit", ["per_sqft", "per_sqm", "per_cent", "per_acre"])
def test_unit_conversion_each_rate_unit_uses_config_constants(rate_unit: str) -> None:
    factors = load_unit_factors()
    factor = factors[rate_unit]
    # Rate equal to 1250 * factor should normalise to exactly 1250.0 INR/sqft
    normalised = normalize_rate_to_sqft(1250.0 * factor, rate_unit)
    assert normalised == pytest.approx(1250.0, abs=1e-3)


@pytest.mark.parametrize("bad_rate", [0, 0.0, -500.0, float("nan"), float("inf"), True, "1000"])
def test_non_positive_and_invalid_rates_rejected(bad_rate) -> None:
    with pytest.raises(InvalidRateError):
        normalize_rate_to_sqft(bad_rate, "per_sqft")


def test_unknown_rate_unit_rejected() -> None:
    with pytest.raises(InvalidUnitError):
        normalize_rate_to_sqft(1000.0, "per_ground")


# ---------------------------------------------------------------------------
# 2. Median (1, 2, 3, 4 rows), ratios, sample exclusion, strict vs fallback land_type
# ---------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("rates", "expected_median", "expected_low_support"),
    [
        ([2000.0], 2000.0, True),
        ([1000.0, 3000.0], 2000.0, False),
        ([1000.0, 5000.0, 2500.0], 2500.0, False),
        ([1000.0, 2000.0, 4000.0, 9000.0], 3000.0, False),
    ],
)
def test_summary_median_for_1_2_3_and_4_rows(
    rates: list[float], expected_median: float, expected_low_support: bool
) -> None:
    rows = [_make_row(r) for r in rates]
    res = summarize_guideline_comparison(
        rows,
        land_type="residential",
        asking_price_per_sqft=expected_median * 2.0,
        predicted_price_per_sqft=expected_median * 2.5,
    )
    assert res["available"] is True
    assert res["median"] == pytest.approx(expected_median)
    assert res["min"] == pytest.approx(min(rates))
    assert res["max"] == pytest.approx(max(rates))
    assert res["count"] == len(rates)
    assert res["low_support"] is expected_low_support
    assert res["fallback_land_type_used"] is False
    assert res["ratios"]["asking_vs_guideline"] == pytest.approx(2.0)
    assert res["ratios"]["estimate_vs_guideline"] == pytest.approx(2.5)
    assert res["ratios"]["asking_vs_estimate"] == pytest.approx(0.8)


def test_summary_sample_only_and_empty_return_unavailable_with_nulls() -> None:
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
        land_type="residential",
        asking_price_per_sqft=9000.0,
        predicted_price_per_sqft=8000.0,
    )
    assert sample_only["available"] is False
    assert sample_only["median"] is None
    assert sample_only["count"] is None


def test_strict_land_type_matching_vs_fallback_flag() -> None:
    # Locality has 2 residential rows, 0 commercial rows
    rows = [
        _make_row(2400.0, land_type="residential"),
        _make_row(2800.0, land_type="residential"),
    ]

    # Default (strict): requesting commercial -> available=False with exact note
    strict = summarize_guideline_comparison(
        rows,
        land_type="commercial",
        asking_price_per_sqft=7800.0,
        predicted_price_per_sqft=8400.0,
    )
    assert strict["available"] is False
    assert strict["fallback_land_type_used"] is False
    assert strict["median"] is None
    assert strict["count"] is None
    assert strict["note"] == "No guideline rows for this land type in this locality."

    # With fallback_land_type=True: uses all real rows and sets fallback_land_type_used=True
    fb = summarize_guideline_comparison(
        rows,
        land_type="commercial",
        asking_price_per_sqft=7800.0,
        predicted_price_per_sqft=8400.0,
        fallback_land_type=True,
    )
    assert fb["available"] is True
    assert fb["fallback_land_type_used"] is True
    assert fb["median"] == pytest.approx(2600.0)
    assert fb["count"] == 2
    assert fb["ratios"]["asking_vs_guideline"] == pytest.approx(3.0)


# ---------------------------------------------------------------------------
# 3. API & CSV import tests (isolated throwaway SQLite DB, never touches dev.db)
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


def test_admin_key_enforced_on_both_post_routes_and_public_get(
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
    csv_bytes = (
        "locality,street_name,land_type,rate_value,rate_unit,source_url,source_note,as_of_date\n"
        "Anna Nagar,Cross St,residential,2500,per_sqft,,SRO lookup,2024-07-01\n"
    ).encode("utf-8")

    # Single POST: missing/wrong key -> 401
    assert client.post("/api/v1/guideline-values", json=payload).status_code == 401
    assert (
        client.post(
            "/api/v1/guideline-values", json=payload, headers={"X-Admin-Key": "wrong"}
        ).status_code
        == 401
    )

    # Import POST: missing/wrong key -> 401
    assert (
        client.post(
            "/api/v1/guideline-values/import",
            files={"file": ("g.csv", csv_bytes, "text/csv")},
        ).status_code
        == 401
    )
    assert (
        client.post(
            "/api/v1/guideline-values/import",
            files={"file": ("g.csv", csv_bytes, "text/csv")},
            headers={"X-Admin-Key": "wrong"},
        ).status_code
        == 401
    )

    # Valid key succeeds on both
    headers = {"X-Admin-Key": "secret-guideline-key"}
    ok_single = client.post("/api/v1/guideline-values", json=payload, headers=headers)
    assert ok_single.status_code == 201
    assert ok_single.json()["rate_per_sqft"] == pytest.approx(2400.0)

    # Exact duplicate on single POST -> 409 Conflict
    dup_single = client.post("/api/v1/guideline-values", json=payload, headers=headers)
    assert dup_single.status_code == 409

    ok_import = client.post(
        "/api/v1/guideline-values/import",
        files={"file": ("g.csv", csv_bytes, "text/csv")},
        headers=headers,
    )
    assert ok_import.status_code == 200
    assert ok_import.json()["inserted"] == 1


def test_csv_import_dry_run_unmatched_and_bad_rates_rejected(guideline_env) -> None:
    client, SessionLocal = guideline_env
    csv_body = (
        "locality,street_name,land_type,rate_value,rate_unit,source_url,source_note,as_of_date\n"
        "Anna Nagar,80ft Road,residential,2400,per_sqft,https://tnreginet.gov.in/,SRO lookup,2024-07-01\n"
        "Anna Nagar,2nd Cross,residential,21527.8,per_sqm,https://tnreginet.gov.in/,SRO lookup,2024-07-01\n"
        "TotallyUnknownVillageXYZ,Main St,residential,1500,per_sqft,,Unknown test,2024-07-01\n"
        "Simmakkal,West Masi,commercial,-100,per_sqft,,Bad negative rate,2024-07-01\n"
    )

    # Dry-run writes nothing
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
    assert any(i["status"] == "unmatched" and "TotallyUnknownVillageXYZ" in i["locality_raw"] for i in dry_data["issues"])

    with SessionLocal() as db:
        assert db.scalars(select(GuidelineValue)).all() == []

    # Manual entry with unknown locality -> 404; non-positive rate -> 400
    assert (
        client.post(
            "/api/v1/guideline-values",
            json={
                "locality_id": 999,
                "street_name": "Nowhere",
                "rate_value": 1000.0,
                "rate_unit": "per_sqft",
                "source_note": "test",
                "as_of_date": "2024-07-01",
            },
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/guideline-values",
            json={
                "locality_id": 6,
                "street_name": "Zero St",
                "rate_value": 0.0,
                "rate_unit": "per_sqft",
                "source_note": "test",
                "as_of_date": "2024-07-01",
            },
        ).status_code
        == 400
    )


def test_csv_import_duplicate_skip_and_replace_behaviour_api_and_service(guideline_env) -> None:
    client, SessionLocal = guideline_env
    csv_v1 = (
        "locality,street_name,land_type,rate_value,rate_unit,source_url,source_note,as_of_date\n"
        "Anna Nagar,80ft Road,residential,2400,per_sqft,https://tnreginet.gov.in/,Initial SRO,2024-07-01\n"
        "Anna Nagar,80ft Road,residential,2400,per_sqft,https://tnreginet.gov.in/,In-file dup,2024-07-01\n"
    )
    # First import: 1 inserted, 1 in-file duplicate skipped
    r1 = client.post(
        "/api/v1/guideline-values/import",
        files={"file": ("v1.csv", csv_v1.encode("utf-8"), "text/csv")},
    )
    assert r1.status_code == 200
    assert r1.json()["inserted"] == 1
    assert r1.json()["duplicates_skipped"] == 1
    assert r1.json()["replaced"] == 0

    # Re-import with updated rate & replace=false -> skipped, old rate preserved
    csv_v2 = (
        "locality,street_name,land_type,rate_value,rate_unit,source_url,source_note,as_of_date\n"
        "Anna Nagar,80ft Road,residential,3100,per_sqft,https://tnreginet.gov.in/v2,Updated SRO,2024-07-01\n"
    )
    r2 = client.post(
        "/api/v1/guideline-values/import?replace=false",
        files={"file": ("v2.csv", csv_v2.encode("utf-8"), "text/csv")},
    )
    assert r2.status_code == 200
    assert r2.json()["inserted"] == 0
    assert r2.json()["duplicates_skipped"] == 1
    assert r2.json()["replaced"] == 0
    with SessionLocal() as db:
        rows = list(db.scalars(select(GuidelineValue)).all())
        assert len(rows) == 1
        assert rows[0].rate_per_sqft == pytest.approx(2400.0)
        assert rows[0].source_note == "Initial SRO"

    # Re-import with replace=true -> updates existing row in place
    r3 = client.post(
        "/api/v1/guideline-values/import?replace=true",
        files={"file": ("v2.csv", csv_v2.encode("utf-8"), "text/csv")},
    )
    assert r3.status_code == 200
    assert r3.json()["inserted"] == 0
    assert r3.json()["duplicates_skipped"] == 0
    assert r3.json()["replaced"] == 1
    with SessionLocal() as db:
        rows = list(db.scalars(select(GuidelineValue)).all())
        assert len(rows) == 1
        assert rows[0].rate_per_sqft == pytest.approx(3100.0)
        assert rows[0].source_note == "Updated SRO"
        assert rows[0].source_url == "https://tnreginet.gov.in/v2"

    # Service-level dry_run with replace=true does not mutate DB
    csv_v3 = (
        "locality,street_name,land_type,rate_value,rate_unit,source_url,source_note,as_of_date\n"
        "Anna Nagar,80ft Road,residential,9999,per_sqft,,Dry replace,2024-07-01\n"
    )
    with SessionLocal() as db:
        s_dry = import_guideline_csv_text(db, csv_v3, dry_run=True, replace=True)
        assert s_dry.replaced == 1
        assert s_dry.inserted == 0
        row_after = db.scalar(select(GuidelineValue))
        assert row_after is not None and row_after.rate_per_sqft == pytest.approx(3100.0)


def test_fair_price_endpoint_strict_land_type_and_sample_exclusion(guideline_env) -> None:
    client, SessionLocal = guideline_env

    with SessionLocal() as db:
        # Simmakkal: sample-only -> available=False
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
        # Anna Nagar: 2 real residential rows, 0 commercial rows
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

    # Simmakkal (sample-only) -> available=False
    ctx1 = client.get("/api/v1/localities/1/context").json()
    res1 = client.post(
        "/api/v1/valuation/fair-price",
        json={
            **ctx1["model_features"],
            "land_type": "residential",
            "area_sqft": ctx1["typical_area_sqft"],
            "road_width_ft": ctx1["typical_road_width_ft"],
            "asking_price_per_sqft": 9000.0,
        },
    )
    assert res1.status_code == 200
    assert res1.json()["guideline"]["available"] is False
    assert res1.json()["guideline"]["median"] is None

    # Anna Nagar residential -> available=True
    ctx6 = client.get("/api/v1/localities/6/context").json()
    res6_res = client.post(
        "/api/v1/valuation/fair-price",
        json={
            **ctx6["model_features"],
            "land_type": "residential",
            "area_sqft": ctx6["typical_area_sqft"],
            "road_width_ft": ctx6["typical_road_width_ft"],
            "asking_price_per_sqft": 7800.0,
        },
    )
    assert res6_res.status_code == 200
    g_res = res6_res.json()["guideline"]
    assert g_res["available"] is True
    assert g_res["fallback_land_type_used"] is False
    assert g_res["median"] == pytest.approx(2600.0)
    assert g_res["ratios"]["asking_vs_guideline"] == pytest.approx(3.0)

    # Anna Nagar commercial (strict default on Fair Price endpoint) -> available=False
    res6_com = client.post(
        "/api/v1/valuation/fair-price",
        json={
            **ctx6["model_features"],
            "land_type": "commercial",
            "area_sqft": ctx6["typical_area_sqft"],
            "road_width_ft": ctx6["typical_road_width_ft"],
            "asking_price_per_sqft": 12000.0,
        },
    )
    assert res6_com.status_code == 200
    g_com = res6_com.json()["guideline"]
    assert g_com["available"] is False
    assert g_com["fallback_land_type_used"] is False
    assert g_com["median"] is None
    assert g_com["note"] == "No guideline rows for this land type in this locality."


def test_null_land_type_duplicate_skipped_via_cli_and_api(
    guideline_env, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    """Importing the same row twice with empty/NULL land_type reports 'duplicates skipped: 1' and leaves 1 row."""
    client, SessionLocal = guideline_env
    csv_null_lt = (
        "locality,street_name,land_type,rate_value,rate_unit,source_url,source_note,as_of_date\n"
        "Anna Nagar,Null LandType Road,,2500,per_sqft,https://tnreginet.gov.in/,SRO lookup,2024-07-01\n"
    )

    # 1. API path: import twice -> second call skips 1 duplicate, DB has exactly 1 row
    api_1 = client.post(
        "/api/v1/guideline-values/import",
        files={"file": ("null_lt.csv", csv_null_lt.encode("utf-8"), "text/csv")},
    )
    assert api_1.status_code == 200
    assert api_1.json()["inserted"] == 1
    assert api_1.json()["duplicates_skipped"] == 0

    api_2 = client.post(
        "/api/v1/guideline-values/import",
        files={"file": ("null_lt.csv", csv_null_lt.encode("utf-8"), "text/csv")},
    )
    assert api_2.status_code == 200
    assert api_2.json()["inserted"] == 0
    assert api_2.json()["duplicates_skipped"] == 1

    with SessionLocal() as db:
        rows = list(db.scalars(select(GuidelineValue)).all())
        assert len(rows) == 1
        assert rows[0].land_type is None

    # 2. CLI path against the same DB: importing the same file again prints 'duplicates skipped: 1' and keeps 1 row
    from app.db import session as db_session_mod
    from backend.guideline.import_csv import main as import_cli_main

    monkeypatch.setattr(db_session_mod, "SessionLocal", SessionLocal)
    csv_file = tmp_path / "null_lt_cli.csv"
    csv_file.write_text(csv_null_lt, encoding="utf-8")

    rc = import_cli_main([str(csv_file)])
    assert rc == 0
    out = capsys.readouterr().out
    assert "duplicates skipped: 1" in out

    with SessionLocal() as db:
        rows = list(db.scalars(select(GuidelineValue)).all())
        assert len(rows) == 1
        assert rows[0].land_type is None
