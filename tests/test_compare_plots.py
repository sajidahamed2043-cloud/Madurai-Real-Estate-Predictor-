"""Unit and API regression tests for two-plot comparison (backend.compare)."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for path in (ROOT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import app.main as app_main  # noqa: E402
from backend.compare import (  # noqa: E402
    build_comparison_block,
    group_shap_deltas,
    load_compare_config,
    ranges_overlap,
)

FORBIDDEN_WORDS = (
    "better",
    "worse",
    "buy",
    "sell",
    "invest",
    "worth",
    "bargain",
    "overpriced",
    "recommend",
)


def _assert_neutral_summary(comparison: dict) -> None:
    texts = list(comparison["summary"]) + [comparison["disclaimer"]]
    for text in texts:
        low = text.lower()
        for word in FORBIDDEN_WORDS:
            assert word not in low, f"Forbidden word '{word}' found in: {text!r}"


@pytest.mark.parametrize(
    ("a_lo", "a_hi", "b_lo", "b_hi", "expected"),
    [
        (100.0, 200.0, 200.0, 300.0, True),   # touching
        (100.0, 300.0, 150.0, 200.0, True),   # nested
        (100.0, 220.0, 180.0, 300.0, True),   # partial overlap
        (100.0, 199.9, 200.0, 300.0, False),  # disjoint
        (300.0, 400.0, 100.0, 200.0, False),  # disjoint reversed
    ],
)
def test_ranges_overlap_logic(
    a_lo: float, a_hi: float, b_lo: float, b_hi: float, expected: bool
) -> None:
    assert ranges_overlap(a_lo, a_hi, b_lo, b_hi) is expected


def test_group_shap_deltas_sums_and_orders_top_5() -> None:
    shap_a = {
        "latitude": 1200.0,
        "dist_city_centre_km": 800.0,
        "area_sqft": -200.0,
        "road_width_ft": 350.0,
        "land_type": 500.0,
        "zone_type": 200.0,
        "nearest_project_distance_km": 150.0,
        "unmapped_custom_feat": 25.0,
    }
    shap_b = {
        "latitude": 400.0,
        "dist_city_centre_km": 300.0,
        "area_sqft": -100.0,
        "road_width_ft": 100.0,
        "land_type": 100.0,
        "zone_type": 200.0,
        "nearest_project_distance_km": 50.0,
        "unmapped_custom_feat": 0.0,
    }
    # Unthresholded grouped deltas sum to exact total SHAP delta (A - B)
    all_groups = group_shap_deltas(shap_a, shap_b, apply_min_threshold=False)
    assert len(all_groups) == 5
    abs_deltas = [abs(d["delta_inr_per_sqft"]) for d in all_groups]
    assert abs_deltas == sorted(abs_deltas, reverse=True)
    expected_total = sum(shap_a.values()) - sum(shap_b.values())
    assert sum(d["delta_inr_per_sqft"] for d in all_groups) == pytest.approx(expected_total, abs=0.05)

    # Default thresholded drivers drop groups with |delta| < min_driver_abs_rs (100.0)
    filtered = group_shap_deltas(shap_a, shap_b, apply_min_threshold=True)
    assert all(abs(d["delta_inr_per_sqft"]) >= 100.0 for d in filtered)
    assert "other" not in [d["group_id"] for d in filtered]


def test_min_driver_threshold_boundaries_and_empty_note() -> None:
    # Below (99.9) dropped, at (100.0) kept, above (100.1) kept
    shap_a = {
        "latitude": 100.1,
        "area_sqft": 100.0,
        "land_type": 99.9,
        "nearest_project_distance_km": -100.0,
    }
    shap_b = {k: 0.0 for k in shap_a}
    drivers = group_shap_deltas(shap_a, shap_b, apply_min_threshold=True)
    ids = [d["group_id"] for d in drivers]
    assert "location_and_landmarks" in ids
    assert "area_and_road" in ids
    assert "infrastructure_projects" in ids
    assert "land_type_and_zone" not in ids

    # All deltas below threshold -> empty list + empty_drivers_note
    small_a = {"latitude": 40.0, "area_sqft": -25.0}
    small_b = {"latitude": 0.0, "area_sqft": 0.0}
    plot = {
        "predicted_price_per_sqft": 8500.0,
        "estimated_total_price": 12750000.0,
        "interval_80_low": 7140.0,
        "interval_80_high": 9860.0,
        "interval_90_low": 6715.0,
        "interval_90_high": 10285.0,
        "reliability": {"level": "High"},
    }
    comp = build_comparison_block(plot, plot, small_a, small_b)
    assert comp["top_drivers"] == []
    assert comp["drivers_note"] == "No single feature group stands out; the plots are very similar."
    assert "interactions between features" in comp["drivers_footnote"].lower()
    _assert_neutral_summary(comp)


def test_identical_plots_give_zero_diff_and_overlapping_ranges() -> None:
    plot = {
        "predicted_price_per_sqft": 10000.0,
        "estimated_total_price": 15000000.0,
        "interval_80_low": 8400.0,
        "interval_80_high": 11600.0,
        "interval_90_low": 7900.0,
        "interval_90_high": 12100.0,
        "reliability": {"level": "High"},
    }
    shap_vec = {"latitude": 500.0, "area_sqft": 100.0}
    comp = build_comparison_block(plot, plot, shap_vec, shap_vec)
    assert comp["price_per_sqft_diff"] == 0.0
    assert comp["price_per_sqft_diff_pct"] == 0.0
    assert comp["total_price_diff"] == 0.0
    assert comp["overlap_80"] is True
    assert comp["overlap_90"] is True
    assert comp["disclaimer"] == "Comparison of model estimates, not advice."
    _assert_neutral_summary(comp)


@pytest.fixture(scope="module")
def api_client():
    with TestClient(app_main.app) as client:
        yield client


def test_compare_endpoint_shap_sum_parity_and_single_plot_regression(
    api_client: TestClient,
) -> None:
    locs = {
        l["locality_name"]: l["locality_id"]
        for l in api_client.get("/api/v1/localities").json()["localities"]
    }
    res = api_client.post(
        "/api/v1/valuation/compare",
        json={
            "plot_a": {
                "locality_id": locs["Simmakkal"],
                "land_type": "commercial",
                "area_sqft": 1500.0,
                "road_width_ft": 40.0,
                "asking_price": 12000.0,
            },
            "plot_b": {
                "locality_id": locs["Othakadai"],
                "land_type": "commercial",
                "area_sqft": 1500.0,
                "road_width_ft": 40.0,
            },
        },
    )
    assert res.status_code == 200
    body = res.json()
    comp = body["comparison"]
    _assert_neutral_summary(comp)
    assert comp["disclaimer"] == load_compare_config().disclaimer
    assert len(comp["top_drivers"]) >= 1
    assert all(abs(d["delta_inr_per_sqft"]) >= load_compare_config().min_driver_abs_rs for d in comp["top_drivers"])

    # Same-locality different-area case shows no location_and_landmarks driver (|delta| < 100)
    same_loc_res = api_client.post(
        "/api/v1/valuation/compare",
        json={
            "plot_a": {
                "locality_id": locs["Tallakulam"],
                "land_type": "residential",
                "area_sqft": 1200.0,
            },
            "plot_b": {
                "locality_id": locs["Tallakulam"],
                "land_type": "residential",
                "area_sqft": 2400.0,
            },
        },
    )
    assert same_loc_res.status_code == 200
    same_comp = same_loc_res.json()["comparison"]
    assert "location_and_landmarks" not in [d["group_id"] for d in same_comp["top_drivers"]]
    if not same_comp["top_drivers"]:
        assert same_comp["drivers_note"] == "No single feature group stands out; the plots are very similar."

    # Regression: Plot A matches single-plot /valuation/fair-price exactly
    ctx_a = api_client.get(f"/api/v1/localities/{locs['Simmakkal']}/context").json()
    single_a = api_client.post(
        "/api/v1/valuation/fair-price",
        json={
            **ctx_a["model_features"],
            "land_type": "commercial",
            "area_sqft": 1500.0,
            "road_width_ft": 40.0,
            "asking_price_per_sqft": 12000.0,
        },
    ).json()
    assert body["plot_a"]["predicted_price_per_sqft"] == pytest.approx(
        single_a["predicted_price_per_sqft"], abs=1e-6
    )
    assert body["plot_a"]["verdict"] == single_a["verdict"]
    assert body["plot_a"]["reliability"]["level"] == single_a["reliability"]["level"]


def test_compare_endpoint_low_reliability_pin_source_and_per_plot_errors(
    api_client: TestClient,
) -> None:
    locs = {
        l["locality_name"]: l["locality_id"]
        for l in api_client.get("/api/v1/localities").json()["localities"]
    }
    # Plot A has Low reliability (Simmakkal + agricultural) -> still returns 200 cleanly
    low_res = api_client.post(
        "/api/v1/valuation/compare",
        json={
            "plot_a": {
                "locality_id": locs["Simmakkal"],
                "land_type": "agricultural",
                "area_sqft": 1500.0,
            },
            "plot_b": {
                "lat": 9.9365,
                "lng": 78.1345,
                "land_type": "residential",
                "area_sqft": 1500.0,
            },
        },
    )
    assert low_res.status_code == 200
    body = low_res.json()
    assert body["plot_a"]["reliability"]["level"] == "Low"
    assert body["plot_b"]["pin"] is not None
    _assert_neutral_summary(body["comparison"])

    # Per-plot typed error identifies plot_b when plot_b has unknown locality
    err_b = api_client.post(
        "/api/v1/valuation/compare",
        json={
            "plot_a": {"locality_id": locs["Simmakkal"], "land_type": "commercial", "area_sqft": 1200.0},
            "plot_b": {"locality_id": 9999, "land_type": "commercial", "area_sqft": 1200.0},
        },
    )
    assert err_b.status_code == 422
    assert err_b.json()["detail"]["plot"] == "plot_b"
    assert err_b.json()["detail"]["code"] == "unknown_locality"

    # Per-plot typed error identifies plot_a when plot_a has missing location
    err_a = api_client.post(
        "/api/v1/valuation/compare",
        json={
            "plot_a": {"land_type": "commercial", "area_sqft": 1200.0},
            "plot_b": {"locality_id": locs["Simmakkal"], "land_type": "commercial", "area_sqft": 1200.0},
        },
    )
    assert err_a.status_code == 422
    assert err_a.json()["detail"]["plot"] == "plot_a"
