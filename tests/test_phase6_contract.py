"""Backend contract tests ensuring live responses carry every key Phase 6 frontend adapters read."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import create_app  # noqa: E402


def test_compare_response_contains_all_frontend_adapter_keys() -> None:
    with TestClient(create_app()) as client:
        res = client.post(
            "/api/v1/valuation/compare",
            json={
                "plot_a": {"locality_id": 1, "land_type": "residential", "area_sqft": 1500, "road_width_ft": 30},
                "plot_b": {"locality_id": 6, "land_type": "residential", "area_sqft": 1500, "road_width_ft": 30},
            },
        )
    assert res.status_code == 200
    body = res.json()
    for top_key in ("plot_a", "plot_b", "comparison", "provenance"):
        assert top_key in body
    for plot_key in ("locality_name", "land_type", "area_sqft", "road_width_ft", "predicted_price_per_sqft", "interval_80_low", "interval_80_high", "guideline"):
        assert plot_key in body["plot_a"]
        assert plot_key in body["plot_b"]
    assert "top_drivers" in body["comparison"]
    assert len(body["comparison"]["top_drivers"]) > 0
    for dk in ("group_id", "label", "delta_inr_per_sqft", "direction"):
        assert dk in body["comparison"]["top_drivers"][0]


def test_scenarios_response_contains_all_frontend_adapter_keys() -> None:
    with TestClient(create_app()) as client:
        res = client.post(
            "/api/v1/simulation/scenarios",
            json={"locality_id": 1, "area_sqft": 1500, "exclude_snapshot_projects": False},
        )
    assert res.status_code == 200
    body = res.json()
    for top_key in ("locality_name", "available", "baseline_price_per_sqft", "area_sqft", "scenarios", "assumptions_used", "provenance"):
        assert top_key in body
    for scen_key in ("low", "base", "high"):
        scen = body["scenarios"][scen_key]
        for k in ("combined_uplift_pct", "projected_price_per_sqft", "cap_applied", "cap_pct", "zero_effect_count", "contributions"):
            assert k in scen
    assert len(body["scenarios"]["base"]["contributions"]) > 0
    for ck in ("name", "project_type", "status", "distance_km", "provenance_kind", "in_model_snapshot"):
        assert ck in body["scenarios"]["base"]["contributions"][0]


def test_budget_finder_response_contains_all_frontend_adapter_keys() -> None:
    with TestClient(create_app()) as client:
        res = client.post(
            "/api/v1/valuation/budget-finder",
            json={"budget_inr": 8_500_000, "area_sqft": 1500, "land_type": "residential"},
        )
    assert res.status_code == 200
    body = res.json()
    for top_key in ("budget_inr", "area_sqft", "land_type", "charges_configured", "rates_verified", "rates_as_of", "counts", "localities", "provenance"):
        assert top_key in body
    for ck in ("within", "stretch", "over", "insufficient_data"):
        assert ck in body["counts"]
    assert len(body["localities"]) == 18
    for lk in ("locality_id", "locality_name", "parcel_count", "status", "median_per_sqft", "median_price_value", "median_govt_charges", "median_total_cost", "p25_total_cost", "p75_total_cost", "guideline_missing"):
        assert lk in body["localities"][0]
