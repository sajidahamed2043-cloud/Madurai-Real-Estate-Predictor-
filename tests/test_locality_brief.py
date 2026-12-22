"""Unit & API contract tests for GET /api/v1/localities/{id}/brief (Phase 5b)."""

from __future__ import annotations

import datetime
import sys
import time
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.main import create_app  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from backend.brief import (  # noqa: E402
    BRIEF_INFRA_NOTE,
    BRIEF_TREND_UNAVAILABLE_REASON,
    LocalityBriefResponse,
    build_locality_brief,
    clear_brief_driver_cache,
    compute_locality_drivers,
)
from backend.guideline.models import GuidelineValue  # noqa: E402
from backend.guideline.service import ensure_guideline_table  # noqa: E402


@pytest.fixture(scope="module")
def app_and_client():
    app = create_app()
    with TestClient(app) as client:
        yield app, client


def test_brief_strict_schema_and_404(app_and_client) -> None:
    _, client = app_and_client
    res = client.get("/api/v1/localities/1/brief")
    assert res.status_code == 200
    body = res.json()
    parsed = LocalityBriefResponse(**body)  # strict extra="forbid"
    assert parsed.locality.id == 1
    assert parsed.locality.name == "Simmakkal"
    assert set(body.keys()) == {
        "locality",
        "price",
        "drivers",
        "infrastructure",
        "guideline",
        "landmarks",
        "trend",
        "data_gaps",
    }
    assert body["trend"] == {"available": False, "reason": BRIEF_TREND_UNAVAILABLE_REASON}
    assert body["infrastructure"]["note"] == BRIEF_INFRA_NOTE
    assert body["price"]["provenance"]["training_data_origin"] == "synthetic"
    assert body["drivers"]["provenance"]["training_data_origin"] == "synthetic"
    assert "owner" not in str(body).lower()

    missing = client.get("/api/v1/localities/9999/brief")
    assert missing.status_code == 404


def test_brief_rank_and_city_median_match_hand_computation(app_and_client) -> None:
    app, client = app_and_client
    df: pd.DataFrame = app.state.parcels_df
    means = df.groupby("locality_id")["price_per_sqft"].mean().sort_values(ascending=False)
    city_median = float(means.median())

    for lid in (1, 18):
        res = client.get(f"/api/v1/localities/{lid}/brief")
        assert res.status_code == 200
        price = res.json()["price"]
        expected_rank = int(list(means.index).index(lid)) + 1
        expected_pct = float(
            Decimal(str(((float(means.loc[lid]) - city_median) / city_median) * 100.0)).quantize(
                Decimal("0.1"), rounding=ROUND_HALF_UP
            )
        )
        assert price["rank"] == {"position": expected_rank, "of": 18}
        assert price["vs_city_median_pct"] == expected_pct


def test_brief_drivers_deterministic_additivity_and_latency(app_and_client) -> None:
    app, client = app_and_client
    clear_brief_driver_cache()

    # Raw additivity check over ALL groups (not just top 5)
    t0 = time.perf_counter()
    raw1 = compute_locality_drivers(
        locality_id=1,
        parcels_df=app.state.parcels_df,
        model=app.state.model,
        preprocessor=app.state.preprocessor,
        explainer=app.state.explainer,
        model_variant=str(app.state.model_variant),
        use_cache=True,
    )
    cold_ms = (time.perf_counter() - t0) * 1000.0

    t1 = time.perf_counter()
    raw2 = compute_locality_drivers(
        locality_id=1,
        parcels_df=app.state.parcels_df,
        model=app.state.model,
        preprocessor=app.state.preprocessor,
        explainer=app.state.explainer,
        model_variant=str(app.state.model_variant),
        use_cache=True,
    )
    warm_ms = (time.perf_counter() - t1) * 1000.0

    print(f"Locality brief driver latency: cold={cold_ms:.1f} ms, warm={warm_ms:.1f} ms")
    assert raw1["items"] == raw2["items"]
    assert raw1["base_value_per_sqft"] == raw2["base_value_per_sqft"]
    assert cold_ms < 5000.0, f"Cold driver computation too slow: {cold_ms:.1f} ms"
    assert warm_ms < 1000.0, f"Warm cached driver lookup too slow: {warm_ms:.1f} ms"

    # base_value + sum(ALL group contributions) == mean prediction within rounding slack
    n_groups = len(raw1["all_group_totals_raw"])
    rounded_sum = sum(
        int(Decimal(str(v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        for v in raw1["all_group_totals_raw"].values()
    )
    reconstructed = raw1["base_value_per_sqft"] + rounded_sum
    assert abs(reconstructed - raw1["mean_prediction_raw"]) <= n_groups

    # Endpoint determinism across two calls
    r1 = client.get("/api/v1/localities/18/brief").json()
    r2 = client.get("/api/v1/localities/18/brief").json()
    assert r1["drivers"] == r2["drivers"]


def test_brief_guideline_absent_vs_present_temp_db(app_and_client, tmp_path: Path) -> None:
    app, _ = app_and_client
    db_path = tmp_path / "temp_brief_test.db"
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)

    with SessionLocal() as db:
        ensure_guideline_table(db)
        db.add(Locality(id=1, name="Simmakkal", zone_type="core", latitude=9.926, longitude=78.1215))
        db.commit()

        absent = build_locality_brief(
            locality_id=1,
            parcels_df=app.state.parcels_df,
            model=app.state.model,
            preprocessor=app.state.preprocessor,
            explainer=app.state.explainer,
            model_variant=str(app.state.model_variant),
            projects_payload=[],
            db=db,
        )
        assert absent.guideline.available is False
        assert absent.guideline.value_per_sqft is None
        assert "No guideline value on file" in absent.data_gaps
        assert "No linked infrastructure projects on file" in absent.data_gaps

        db.add(
            GuidelineValue(
                locality_id=1,
                street_name="Test Street",
                land_type="residential",
                rate_value=4500.0,
                rate_unit="per_sqft",
                rate_per_sqft=4500.0,
                as_of_date=datetime.date(2026, 10, 1),
                source_url="https://tnreginet.gov.in",
                source_note="Temp test row",
                is_sample=False,
            )
        )
        db.commit()

        present = build_locality_brief(
            locality_id=1,
            parcels_df=app.state.parcels_df,
            model=app.state.model,
            preprocessor=app.state.preprocessor,
            explainer=app.state.explainer,
            model_variant=str(app.state.model_variant),
            projects_payload=[],
            db=db,
        )
        assert present.guideline.available is True
        assert present.guideline.value_per_sqft == 4500.0
        assert "No guideline value on file" not in present.data_gaps
        assert "Prices are synthetic training-parcel averages" in present.data_gaps
        assert "No dated price history" in present.data_gaps
    engine.dispose()


def test_brief_data_gaps_only_true_statements(app_and_client) -> None:
    _, client = app_and_client
    for lid in (1, 6, 18):
        body = client.get(f"/api/v1/localities/{lid}/brief").json()
        gaps = set(body["data_gaps"])
        if body["price"]["provenance"]["origin"] == "synthetic":
            assert "Prices are synthetic training-parcel averages" in gaps
        else:
            assert "Prices are synthetic training-parcel averages" not in gaps
        if body["guideline"]["available"]:
            assert "No guideline value on file" not in gaps
        else:
            assert "No guideline value on file" in gaps
        if body["trend"]["available"]:
            assert "No dated price history" not in gaps
        else:
            assert "No dated price history" in gaps
        if body["landmarks"]:
            assert "Landmarks are reference points, not verified places" in gaps
        else:
            assert "Landmarks are reference points, not verified places" not in gaps
        if body["infrastructure"]["projects"]:
            assert "No linked infrastructure projects on file" not in gaps
        else:
            assert "No linked infrastructure projects on file" in gaps
        assert "No hand-noted asking prices" in gaps
