"""Unit & API contract tests for POST /api/v1/valuation/sensitivity."""

from __future__ import annotations

import sys
import time
from decimal import Decimal, ROUND_HALF_UP
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import create_app  # noqa: E402
from backend.sensitivity import build_sensitivity_grid, classify_curve_shape  # noqa: E402


@pytest.fixture(scope="module")
def api_client():
    with TestClient(create_app()) as client:
        yield client


def _simmakkal_payload(client: TestClient) -> dict:
    ctx = client.get("/api/v1/localities/1/context").json()
    return {
        **ctx["model_features"],
        "land_type": "residential",
        "area_sqft": 1500.0,
        "road_width_ft": 30.0,
    }


def test_grid_construction_discrete_road_width_and_log_area(api_client: TestClient) -> None:
    df = api_client.app.state.parcels_df

    rw_grid = build_sensitivity_grid(df, "road_width", 30.0)
    assert rw_grid["grid_kind"] == "discrete"
    assert rw_grid["unit"] == "ft"
    assert rw_grid["user_value_in_range"] is True
    assert rw_grid["grid_points"] == [15.0, 20.0, 24.0, 30.0, 40.0, 60.0, 80.0, 100.0]

    area_grid = build_sensitivity_grid(df, "area", 1500.0)
    assert area_grid["grid_kind"] == "continuous_log"
    assert area_grid["unit"] == "sq ft"
    assert area_grid["user_value_in_range"] is True
    assert 1500.0 in area_grid["grid_points"]
    assert min(area_grid["grid_points"]) >= area_grid["training_range"]["min"]
    assert max(area_grid["grid_points"]) <= area_grid["training_range"]["max"]


def test_out_of_range_user_value_does_not_extrapolate_grid(api_client: TestClient) -> None:
    parcel = _simmakkal_payload(api_client)
    res = api_client.post(
        "/api/v1/valuation/sensitivity",
        json={**parcel, "road_width_ft": 250.0, "vary": "road_width"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["user_point"]["in_range"] is False
    assert body["user_point"]["x"] == 250.0
    assert all(p["x"] <= body["training_range"]["max"] for p in body["points"])
    assert any("outside the range" in n.lower() for n in body["notes"])


def test_classify_curve_shape_detects_non_monotone_honestly() -> None:
    # Basic directions & flat
    assert classify_curve_shape([100, 120, 120, 140]) == "monotone_increasing"
    assert classify_curve_shape([140, 130, 110]) == "monotone_decreasing"
    assert classify_curve_shape([100, 130, 115, 140]) == "non_monotone"
    assert classify_curve_shape([1000, 1000, 1000]) == "flat"
    assert classify_curve_shape([1000]) == "flat"
    # Slow drift: 12 steps of +0.4% each -> monotone_increasing (NOT flat)
    slow_drift = [10000.0 * (1.0 + 0.004 * i) for i in range(13)]
    assert classify_curve_shape(slow_drift) == "monotone_increasing"
    # Rise followed by two consecutive -0.3% steps (0.6% cumulative drawdown > 0.5%) -> non_monotone
    assert classify_curve_shape([9500, 10000, 9970, 9940, 10100]) == "non_monotone"
    # Single -0.3% blip in a rising curve (<= 0.5% tolerance) -> monotone_increasing
    assert classify_curve_shape([9000, 9500, 9470, 10000]) == "monotone_increasing"
    # Zig-zag with net change within tolerance -> non_monotone
    assert classify_curve_shape([10000, 10120, 9950, 10010]) == "non_monotone"
    # Tiny noise where total span (max - min) < 0.5% of max -> flat
    assert classify_curve_shape([10000, 10020, 9990, 10010]) == "flat"


def test_default_simmakkal_curve_shapes(api_client: TestClient) -> None:
    parcel = _simmakkal_payload(api_client)
    rw = api_client.post("/api/v1/valuation/sensitivity", json={**parcel, "vary": "road_width"}).json()
    ar = api_client.post("/api/v1/valuation/sensitivity", json={**parcel, "vary": "area"}).json()
    assert rw["curve_shape"] == "monotone_increasing"
    assert ar["curve_shape"] == "non_monotone"


def test_user_point_matches_fair_price_and_totals_reconcile(api_client: TestClient) -> None:
    parcel = _simmakkal_payload(api_client)
    fp = api_client.post("/api/v1/valuation/fair-price", json=parcel).json()
    expected_rate = int(
        Decimal(str(fp["predicted_price_per_sqft"])).quantize(
            Decimal("1"), rounding=ROUND_HALF_UP
        )
    )

    for vary in ("road_width", "area"):
        t0 = time.perf_counter()
        res = api_client.post("/api/v1/valuation/sensitivity", json={**parcel, "vary": vary})
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        assert res.status_code == 200
        assert elapsed_ms < 500.0, f"Sensitivity ({vary}) took {elapsed_ms:.1f} ms (>500 ms)"

        body = res.json()
        assert body["user_point"]["price_per_sqft"] == expected_rate
        assert body["user_point"]["total_value"] == expected_rate * 1500
        assert body["curve_shape_tolerance_pct"] == 0.5
        assert "interval_80_low" not in body
        assert "interval_90_low" not in body

        for pt in body["points"]:
            expected_area = pt["x"] if vary == "area" else 1500.0
            expected_total = int(
                (Decimal(pt["price_per_sqft"]) * Decimal(str(expected_area))).quantize(
                    Decimal("1"), rounding=ROUND_HALF_UP
                )
            )
            assert pt["total_value"] == expected_total

        prov = body["provenance"]
        assert prov["origin"] == "synthetic"
        assert prov["source_kind"] == "model_output"
        assert prov["training_data_origin"] == "synthetic"
        assert prov["verified"] is False


def test_sensitivity_validation_rejects_invalid_inputs_with_422(api_client: TestClient) -> None:
    parcel = _simmakkal_payload(api_client)
    bad_cases = [
        {**parcel, "vary": "zone_type"},
        {**parcel, "vary": "road_width", "road_width_ft": 0},
        {**parcel, "vary": "area", "area_sqft": -100},
        {**parcel, "vary": "area", "unexpected_key": 1},
    ]
    for payload in bad_cases:
        res = api_client.post("/api/v1/valuation/sensitivity", json=payload)
        assert res.status_code == 422
