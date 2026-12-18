"""Contract tests for Valuate API additive changes (base_value_per_sqft & optional asking_price)."""

from __future__ import annotations

import math
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import create_app  # noqa: E402
from ml.explainability.explain import explain_parcel  # noqa: E402

# Captured directly from the pre-change /api/v1/valuation/fair-price response on
# Simmakkal (locality_id=1) default context with asking_price_per_sqft=8500.0.
PRE_CHANGE_FAIR_PRICE_REF = {
    "asking_price_per_sqft": 8500.0,
    "predicted_price_per_sqft": 9428.255233560632,
    "price_gap_pct": -9.85,
    "verdict": "fair",
    "band_low": 7924.165676150706,
    "band_high": 10932.34479097056,
    "interval_80_low": 7924.165676150706,
    "interval_80_high": 10932.34479097056,
    "interval_90_low": 7453.884305100701,
    "interval_90_high": 11402.626162020566,
    "calibration": {
        "method": "global_relative",
        "n_calibration": 960,
        "groups": ["global"],
        "q_80": 0.15953,
        "q_90": 0.20941,
    },
    "tolerance_pct_note": None,
    "scope": "supported for the 18 training localities only",
    "explanation": [
        {
            "feature": "zone_type",
            "value": "core",
            "effect": 2497.6318564282415,
            "sentence": "urban zone type raises the estimate by 2498 INR per sq ft",
        },
        {
            "feature": "land_type",
            "value": "residential",
            "effect": -863.6128395388743,
            "sentence": "land use category lowers the estimate by 864 INR per sq ft",
        },
        {
            "feature": "weighted_influence_within_5km",
            "value": 1.8644,
            "effect": 261.8763532773505,
            "sentence": "project influence within 5 km raises the estimate by 262 INR per sq ft",
        },
        {
            "feature": "dist_city_centre_km",
            "value": 0.7619,
            "effect": 247.85549540636882,
            "sentence": "distance to city centre raises the estimate by 248 INR per sq ft",
        },
        {
            "feature": "dist_railway_km",
            "value": 1.3871,
            "effect": 227.46272166736497,
            "sentence": "distance to railway station raises the estimate by 227 INR per sq ft",
        },
    ],
}


@pytest.fixture(scope="module")
def api_client():
    with TestClient(create_app()) as client:
        yield client


def _simmakkal_base_payload(client: TestClient) -> dict:
    ctx = client.get("/api/v1/localities/1/context").json()
    return {
        **ctx["model_features"],
        "land_type": ctx["default_land_type"],
        "area_sqft": ctx["typical_area_sqft"],
        "road_width_ft": ctx["typical_road_width_ft"],
    }


def test_fair_price_returns_base_value_consistent_with_shap(api_client: TestClient) -> None:
    parcel = _simmakkal_base_payload(api_client)
    res = api_client.post(
        "/api/v1/valuation/fair-price",
        json={**parcel, "asking_price_per_sqft": 8500.0},
    )
    assert res.status_code == 200
    body = res.json()

    assert "base_value_per_sqft" in body
    assert isinstance(body["base_value_per_sqft"], (int, float))
    assert math.isfinite(body["base_value_per_sqft"])

    # Verify exact match with explain_parcel() and full SHAP additivity
    shap_full = explain_parcel(
        model=api_client.app.state.model,
        preprocessor=api_client.app.state.preprocessor,
        parcel_row=parcel,
        explainer=api_client.app.state.explainer,
        top_k=100,
    )
    assert abs(body["base_value_per_sqft"] - shap_full["base_value_per_sqft"]) < 1e-9
    reconstructed = body["base_value_per_sqft"] + sum(
        val for _, _, val in shap_full["contributions"]
    )
    assert abs(reconstructed - body["predicted_price_per_sqft"]) < 1e-6


@pytest.mark.parametrize("omit_mode", ["omitted", "explicit_null"])
def test_fair_price_omitted_asking_price_returns_null_verdict_and_identical_estimate(
    api_client: TestClient, omit_mode: str
) -> None:
    parcel = _simmakkal_base_payload(api_client)
    with_asking = api_client.post(
        "/api/v1/valuation/fair-price",
        json={**parcel, "asking_price_per_sqft": 8500.0},
    ).json()

    payload_no_asking = dict(parcel)
    if omit_mode == "explicit_null":
        payload_no_asking["asking_price_per_sqft"] = None

    res = api_client.post("/api/v1/valuation/fair-price", json=payload_no_asking)
    assert res.status_code == 200
    without_asking = res.json()

    # Verdict and asking-price comparison fields are explicitly null
    assert without_asking["asking_price_per_sqft"] is None
    assert without_asking["price_gap_pct"] is None
    assert without_asking["verdict"] is None
    assert without_asking["guideline"]["ratios"]["asking_vs_guideline"] is None
    assert without_asking["guideline"]["ratios"]["asking_vs_estimate"] is None

    # All estimate, range, explanation, reliability, comparables, and provenance fields are identical
    for key in (
        "predicted_price_per_sqft",
        "base_value_per_sqft",
        "band_low",
        "band_high",
        "interval_80_low",
        "interval_80_high",
        "interval_90_low",
        "interval_90_high",
        "calibration",
        "tolerance_pct_note",
        "explanation",
        "reliability",
        "comparables",
        "scope",
        "provenance",
    ):
        assert without_asking[key] == with_asking[key], f"Mismatch on {key}"


def test_fair_price_with_asking_price_matches_pre_change_reference(
    api_client: TestClient,
) -> None:
    parcel = _simmakkal_base_payload(api_client)
    res = api_client.post(
        "/api/v1/valuation/fair-price",
        json={**parcel, "asking_price_per_sqft": 8500.0},
    )
    assert res.status_code == 200
    body = res.json()

    for key in (
        "asking_price_per_sqft",
        "predicted_price_per_sqft",
        "price_gap_pct",
        "band_low",
        "band_high",
        "interval_80_low",
        "interval_80_high",
        "interval_90_low",
        "interval_90_high",
    ):
        assert abs(body[key] - PRE_CHANGE_FAIR_PRICE_REF[key]) < 1e-9, f"Drift in {key}"

    assert body["verdict"] == PRE_CHANGE_FAIR_PRICE_REF["verdict"]
    assert body["calibration"] == PRE_CHANGE_FAIR_PRICE_REF["calibration"]
    assert body["tolerance_pct_note"] == PRE_CHANGE_FAIR_PRICE_REF["tolerance_pct_note"]
    assert body["scope"] == PRE_CHANGE_FAIR_PRICE_REF["scope"]
    assert len(body["explanation"]) == len(PRE_CHANGE_FAIR_PRICE_REF["explanation"])
    for got, ref in zip(body["explanation"], PRE_CHANGE_FAIR_PRICE_REF["explanation"]):
        assert got["feature"] == ref["feature"]
        assert got["value"] == ref["value"]
        assert abs(got["effect"] - ref["effect"]) < 1e-9
        assert got["sentence"] == ref["sentence"]


@pytest.mark.parametrize("bad_asking", [0, -100, -0.01, "not-a-number", False])
def test_fair_price_invalid_asking_price_still_returns_422(
    api_client: TestClient, bad_asking
) -> None:
    parcel = _simmakkal_base_payload(api_client)
    res = api_client.post(
        "/api/v1/valuation/fair-price",
        json={**parcel, "asking_price_per_sqft": bad_asking},
    )
    assert res.status_code == 422


def test_pin_and_compare_expose_base_value_per_sqft(api_client: TestClient) -> None:
    # Pin WITH asking price runs check_fair_price -> returns base_value_per_sqft
    pin_with = api_client.post(
        "/api/v1/valuation/pin",
        json={
            "lat": 9.9252,
            "lng": 78.1198,
            "land_type": "residential",
            "area_sqft": 1500.0,
            "asking_price": 8500.0,
        },
    )
    assert pin_with.status_code == 200
    pin_with_body = pin_with.json()
    assert isinstance(pin_with_body["base_value_per_sqft"], (int, float))
    assert math.isfinite(pin_with_body["base_value_per_sqft"])
    assert len(pin_with_body["explanation"]) > 0

    # Pin WITHOUT asking price skips SHAP explanation -> base_value_per_sqft is null
    pin_without = api_client.post(
        "/api/v1/valuation/pin",
        json={
            "lat": 9.9252,
            "lng": 78.1198,
            "land_type": "residential",
            "area_sqft": 1500.0,
        },
    )
    assert pin_without.status_code == 200
    pin_without_body = pin_without.json()
    assert pin_without_body["base_value_per_sqft"] is None
    assert pin_without_body["explanation"] == []

    # Compare always runs explain_parcel for both plots -> both expose base_value_per_sqft
    cmp_res = api_client.post(
        "/api/v1/valuation/compare",
        json={
            "plot_a": {"locality_id": 1, "land_type": "residential", "area_sqft": 1500.0},
            "plot_b": {"locality_id": 2, "land_type": "residential", "area_sqft": 1500.0},
        },
    )
    assert cmp_res.status_code == 200
    cmp_body = cmp_res.json()
    assert isinstance(cmp_body["plot_a"]["base_value_per_sqft"], (int, float))
    assert isinstance(cmp_body["plot_b"]["base_value_per_sqft"], (int, float))
    assert abs(
        cmp_body["plot_a"]["base_value_per_sqft"] - cmp_body["plot_b"]["base_value_per_sqft"]
    ) < 1e-9
    assert abs(
        cmp_body["plot_a"]["base_value_per_sqft"] - pin_with_body["base_value_per_sqft"]
    ) < 1e-9


def test_fair_price_omitted_asking_price_preserves_provenance_contract(
    api_client: TestClient,
) -> None:
    parcel = _simmakkal_base_payload(api_client)
    res = api_client.post("/api/v1/valuation/fair-price", json=parcel)
    assert res.status_code == 200
    body = res.json()

    prov = body["provenance"]
    assert prov["origin"] == "synthetic"
    assert prov["source_kind"] == "model_output"
    assert prov["verified"] is False
    assert prov["training_data_origin"] == "synthetic"
    assert "provenance" in body["guideline"]
    assert "provenance" in body["reliability"]
