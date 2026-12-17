"""Concurrency, lazy-init, and numeric-equivalence regression tests for SHAP TreeExplainer."""

from __future__ import annotations

import concurrent.futures
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for _p in (ROOT_DIR, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import app.main as app_main  # noqa: E402
from ml.explainability.explain import (  # noqa: E402
    _extract_scalar_expected_value,
    explain_parcel,
)

# Reference values captured from the unfixed code on Simmakkal (locality_id=1) default context
REFERENCE_PREDICTED = 9428.255233560632
REFERENCE_BASE_VALUE = 6620.3538225149305
REFERENCE_OTHER_FEATURES = 163.84262706904022
REFERENCE_TOP_5 = [
    ("zone_type", 2497.6318564282415),
    ("land_type", -863.6128395388743),
    ("weighted_influence_within_5km", 261.8763532773505),
    ("dist_city_centre_km", 247.85549540636882),
    ("dist_railway_km", 227.46272166736497),
]


def _build_simmakkal_fair_price_payload(client: TestClient) -> dict:
    ctx = client.get("/api/v1/localities/1/context").json()
    features = dict(ctx["model_features"])
    features["area_sqft"] = float(ctx["typical_area_sqft"])
    features["road_width_ft"] = float(ctx["typical_road_width_ft"])
    features["land_type"] = ctx["default_land_type"]
    return {**features, "asking_price_per_sqft": 8500.0}


def test_fair_price_concurrent_requests_when_expected_value_starts_none() -> None:
    """Reproduces the exact TypeError observed when TreeExplainer starts with expected_value=None.

    When shap._cext is unavailable (e.g. blocked by Windows Application Control) or
    TreeEnsemble.trees is None, TreeExplainer.__init__ leaves expected_value=None until
    the first shap_values() call. Under concurrent FastAPI threadpool requests, reading
    expected_value before shap_values() fails with:
      TypeError: float() argument must be a string or a real number, not 'NoneType'
    """
    fresh_app = app_main.create_app()
    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        payload = _build_simmakkal_fair_price_payload(client)

        # Simulate the exact uninitialized state left by TreeExplainer when _cext is absent
        client.app.state.explainer.expected_value = None

        def _call_fair_price(_idx: int):
            return client.post("/api/v1/valuation/fair-price", json=payload)

        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            responses = list(pool.map(_call_fair_price, range(12)))

        statuses = [r.status_code for r in responses]
        assert all(s == 200 for s in statuses), f"Expected all 200 OK, got {statuses}"
        predicted_vals = [r.json()["predicted_price_per_sqft"] for r in responses]
        assert all(abs(v - REFERENCE_PREDICTED) <= 1e-9 for v in predicted_vals)


def test_fresh_app_concurrent_requests_across_all_shap_endpoints() -> None:
    """12 concurrent threads hitting /fair-price, /pin, and /compare on a fresh app all succeed."""
    fresh_app = app_main.create_app()
    with TestClient(fresh_app, raise_server_exceptions=False) as client:
        fair_payload = _build_simmakkal_fair_price_payload(client)
        pin_payload = {
            "lat": 9.9252,
            "lng": 78.1198,
            "land_type": "residential",
            "area_sqft": 1500.0,
            "road_width_ft": 30.0,
            "asking_price": 8000.0,
        }
        cmp_payload = {
            "plot_a": {"locality_id": 1, "land_type": "residential", "area_sqft": 1500.0},
            "plot_b": {"locality_id": 2, "land_type": "residential", "area_sqft": 1500.0},
        }

        tasks = [
            ("/api/v1/valuation/fair-price", fair_payload),
            ("/api/v1/valuation/pin", pin_payload),
            ("/api/v1/valuation/compare", cmp_payload),
        ] * 4

        def _hit(item):
            ep, pl = item
            return client.post(ep, json=pl)

        with concurrent.futures.ThreadPoolExecutor(max_workers=12) as pool:
            responses = list(pool.map(_hit, tasks))

        statuses = [r.status_code for r in responses]
        assert all(s == 200 for s in statuses), f"Expected all 200 OK, got {statuses}"


def test_explain_parcel_numeric_equivalence_within_1e_9() -> None:
    """SHAP contributions and base value match the pre-fix reference within 1e-9."""
    fresh_app = app_main.create_app()
    with TestClient(fresh_app) as client:
        fair_payload = _build_simmakkal_fair_price_payload(client)
        parcel_row = {k: v for k, v in fair_payload.items() if k != "asking_price_per_sqft"}

        res = explain_parcel(
            model=client.app.state.model,
            preprocessor=client.app.state.preprocessor,
            parcel_row=parcel_row,
            explainer=client.app.state.explainer,
        )

    assert abs(res["predicted_price_per_sqft"] - REFERENCE_PREDICTED) <= 1e-9
    assert abs(res["base_value_per_sqft"] - REFERENCE_BASE_VALUE) <= 1e-9
    assert abs(res["other_features"] - REFERENCE_OTHER_FEATURES) <= 1e-9

    top_5_actual = [(feat, eff) for feat, _val, eff in res["contributions"][:5]]
    assert len(top_5_actual) == 5
    for (act_feat, act_eff), (ref_feat, ref_eff) in zip(top_5_actual, REFERENCE_TOP_5):
        assert act_feat == ref_feat
        assert abs(act_eff - ref_eff) <= 1e-9


@pytest.mark.parametrize(
    ("raw_expected_value", "expected_float"),
    [
        (6620.35, 6620.35),
        (np.float64(6620.35), 6620.35),
        (np.array([6620.35]), 6620.35),
        (np.array([[6620.35]]), 6620.35),
        ([6620.35], 6620.35),
    ],
)
def test_extract_scalar_expected_value_handles_scalar_and_array_forms(
    raw_expected_value: object, expected_float: float
) -> None:
    stub = SimpleNamespace(expected_value=raw_expected_value)
    assert abs(_extract_scalar_expected_value(stub) - expected_float) <= 1e-12
