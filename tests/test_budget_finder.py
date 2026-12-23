"""Unit & API contract tests for POST /api/v1/valuation/budget-finder (Phase 6b)."""

from __future__ import annotations

import datetime
import sys
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import numpy as np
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
from backend.budget_finder import BudgetFinderResponse, compute_budget_finder  # noqa: E402
from backend.guideline.models import GuidelineValue  # noqa: E402
from backend.guideline.service import ensure_guideline_table  # noqa: E402


@pytest.fixture(scope="module")
def app_and_client():
    app = create_app()
    with TestClient(app) as client:
        yield app, client


def test_budget_finder_hand_computed_quantiles_and_charges_match_endpoint(app_and_client) -> None:
    app, client = app_and_client
    df: pd.DataFrame = app.state.parcels_df
    sub = df[(df["locality_id"] == 1) & (df["land_type"] == "residential")]["price_per_sqft"].to_numpy(dtype=np.float64)

    def _rupee(v: float) -> int:
        return int(Decimal(str(v)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))

    expected_p25 = _rupee(float(np.percentile(sub, 25)))
    expected_med = _rupee(float(np.percentile(sub, 50)))
    expected_p75 = _rupee(float(np.percentile(sub, 75)))

    res = client.post(
        "/api/v1/valuation/budget-finder",
        json={"budget_inr": 10_000_000, "area_sqft": 1500, "land_type": "residential"},
    )
    assert res.status_code == 200
    body = res.json()
    parsed = BudgetFinderResponse(**body)  # strict extra="forbid"
    assert parsed.charges_configured is True
    assert parsed.provenance.training_data_origin == "synthetic"
    assert len(parsed.localities) == 18

    sim = next(it for it in parsed.localities if it.locality_id == 1)
    assert sim.p25_per_sqft == expected_p25
    assert sim.median_per_sqft == expected_med
    assert sim.p75_per_sqft == expected_p75

    # Must match POST /api/v1/valuation/acquisition-cost exactly
    ac = client.post(
        "/api/v1/valuation/acquisition-cost",
        json={"price_per_sqft": expected_med, "area_sqft": 1500},
    ).json()
    assert sim.median_price_value == ac["price_value"]
    assert sim.median_govt_charges == ac["total_govt_charges"]
    assert sim.median_total_cost == ac["total_acquisition_cost"]


def test_budget_finder_exact_boundary_is_within_and_stretch(app_and_client) -> None:
    _, client = app_and_client
    base = client.post(
        "/api/v1/valuation/budget-finder",
        json={"budget_inr": 10_000_000, "area_sqft": 1500, "land_type": "residential"},
    ).json()
    sim = next(it for it in base["localities"] if it["locality_id"] == 1)

    eq_med = client.post(
        "/api/v1/valuation/budget-finder",
        json={"budget_inr": sim["median_total_cost"], "area_sqft": 1500, "land_type": "residential"},
    ).json()
    assert next(it for it in eq_med["localities"] if it["locality_id"] == 1)["status"] == "within"

    eq_p25 = client.post(
        "/api/v1/valuation/budget-finder",
        json={"budget_inr": sim["p25_total_cost"], "area_sqft": 1500, "land_type": "residential"},
    ).json()
    if sim["p25_total_cost"] < sim["median_total_cost"]:
        assert next(it for it in eq_p25["localities"] if it["locality_id"] == 1)["status"] == "stretch"

    below_p25 = client.post(
        "/api/v1/valuation/budget-finder",
        json={"budget_inr": sim["p25_total_cost"] - 1, "area_sqft": 1500, "land_type": "residential"},
    ).json()
    assert next(it for it in below_p25["localities"] if it["locality_id"] == 1)["status"] == "over"


def test_budget_finder_agricultural_insufficient_data(app_and_client) -> None:
    _, client = app_and_client
    body = client.post(
        "/api/v1/valuation/budget-finder",
        json={"budget_inr": 5_000_000, "area_sqft": 1500, "land_type": "agricultural"},
    ).json()
    assert body["counts"]["insufficient_data"] == 11
    for it in body["localities"]:
        if it["status"] == "insufficient_data":
            assert it["parcel_count"] < 20
            assert it["median_per_sqft"] is None
            assert it["median_total_cost"] is None


def test_budget_finder_guideline_temp_db_and_absent_config(app_and_client, tmp_path: Path) -> None:
    app, _ = app_and_client
    db_path = tmp_path / "temp_budget.db"
    engine = create_engine(f"sqlite:///{db_path}")
    Base.metadata.create_all(engine)
    SessionLocal = sessionmaker(bind=engine)

    with SessionLocal() as db:
        ensure_guideline_table(db)
        db.add(Locality(id=1, name="Simmakkal", zone_type="core", latitude=9.926, longitude=78.1215))
        db.commit()

        # Absent acquisition config -> price-only
        no_cfg = compute_budget_finder(
            budget_inr=10_000_000,
            area_sqft=1500,
            land_type="residential",
            parcels_df=app.state.parcels_df,
            db=db,
            cost_cfg=None,
            load_config=False,
        )
        assert no_cfg.charges_configured is False
        sim0 = next(it for it in no_cfg.localities if it.locality_id == 1)
        assert sim0.median_govt_charges == 0
        assert sim0.median_total_cost == sim0.median_price_value
        assert sim0.guideline_missing is True

        # Insert high guideline row into temp DB -> raises duty charges above price-only
        db.add(
            GuidelineValue(
                locality_id=1,
                street_name="Temp Street",
                land_type="residential",
                rate_value=20000.0,
                rate_unit="per_sqft",
                rate_per_sqft=20000.0,
                as_of_date=datetime.date(2026, 10, 1),
                source_url="https://tnreginet.gov.in",
                source_note="Temp test row",
                is_sample=False,
            )
        )
        db.commit()

        with_gv = compute_budget_finder(
            budget_inr=10_000_000,
            area_sqft=1500,
            land_type="residential",
            parcels_df=app.state.parcels_df,
            db=db,
            load_config=True,
        )
        sim1 = next(it for it in with_gv.localities if it.locality_id == 1)
        assert sim1.guideline_missing is False
        assert sim1.guideline_value_per_sqft == 20000.0
        # 7% + 2% = 9% on 20000 * 1500 = 30,000,000 -> 2,700,000 govt charges
        assert sim1.median_govt_charges == 2_700_000
    engine.dispose()


def test_budget_finder_rejects_invalid_payloads_with_422(app_and_client) -> None:
    _, client = app_and_client
    bad_cases = [
        {"budget_inr": 0, "area_sqft": 1500, "land_type": "residential"},
        {"budget_inr": 5_000_000, "area_sqft": -10, "land_type": "residential"},
        {"budget_inr": 5_000_000, "area_sqft": 1500, "land_type": "industrial"},
        {"budget_inr": 5_000_000, "area_sqft": 1500},
        {"budget_inr": 5_000_000, "area_sqft": 1500, "land_type": "residential", "extra": 1},
    ]
    for payload in bad_cases:
        res = client.post("/api/v1/valuation/budget-finder", json=payload)
        assert res.status_code == 422
