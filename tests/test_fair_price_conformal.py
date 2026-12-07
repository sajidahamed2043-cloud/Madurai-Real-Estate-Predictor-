"""Tests for Fair-Price v2 split conformal calibration, graded verdicts, and API schema."""

from __future__ import annotations

import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.model_selection import train_test_split

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for p in (ROOT_DIR, BACKEND_DIR):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from app import main as app_main  # noqa: E402
from ml.evaluation.conformal import evaluate_conformal_coverage, predict_conformal_intervals  # noqa: E402
from ml.preprocessing.pipeline import ParcelPreprocessor  # noqa: E402
from ml.training.config import (  # noqa: E402
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    NO_LOCALITY_OUTPUT_DIR,
)
from ml.valuation.fair_price import (  # noqa: E402
    TOLERANCE_IGNORED_NOTE,
    grade_conformal_verdict,
    load_calibration,
    resolve_conformal_quantiles,
)


def test_resolve_conformal_quantiles_global_and_conditional() -> None:
    cal_global = {
        "method": "global_relative",
        "quantiles": {
            "global": {"q_80": 0.16, "q_90": 0.21},
            "by_land_type": {"residential": {"q_80": 0.14, "q_90": 0.19}},
        },
    }
    assert resolve_conformal_quantiles(cal_global, land_type="residential") == (0.16, 0.21)

    cal_cond = {**cal_global, "method": "land_type_conditional_relative"}
    assert resolve_conformal_quantiles(cal_cond, land_type="residential") == (0.14, 0.19)
    # Unknown land_type falls back to global
    assert resolve_conformal_quantiles(cal_cond, land_type="industrial") == (0.16, 0.21)


def test_grade_conformal_verdict_exact_edges() -> None:
    lo90, lo80, hi80, hi90 = 790.0, 840.0, 1160.0, 1210.0
    assert grade_conformal_verdict(789.99, lo80, hi80, lo90, hi90) == "underpriced"
    assert grade_conformal_verdict(790.0, lo80, hi80, lo90, hi90) == "slightly_underpriced"
    assert grade_conformal_verdict(839.99, lo80, hi80, lo90, hi90) == "slightly_underpriced"
    assert grade_conformal_verdict(840.0, lo80, hi80, lo90, hi90) == "fair"
    assert grade_conformal_verdict(1000.0, lo80, hi80, lo90, hi90) == "fair"
    assert grade_conformal_verdict(1160.0, lo80, hi80, lo90, hi90) == "fair"
    assert grade_conformal_verdict(1160.01, lo80, hi80, lo90, hi90) == "slightly_overpriced"
    assert grade_conformal_verdict(1210.0, lo80, hi80, lo90, hi90) == "slightly_overpriced"
    assert grade_conformal_verdict(1210.01, lo80, hi80, lo90, hi90) == "overpriced"


def test_saved_calibration_empirical_coverage_within_2_points_on_test_set() -> None:
    cal = load_calibration(NO_LOCALITY_OUTPUT_DIR)
    assert cal is not None
    assert cal["n_calibration"] == 960

    model = joblib.load(NO_LOCALITY_OUTPUT_DIR / "model.joblib")
    prep = ParcelPreprocessor.load(NO_LOCALITY_OUTPUT_DIR / "preprocessor.joblib")
    df = pd.read_csv(DEFAULT_DATA_PATH)
    _, test_df = train_test_split(
        df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    y_test = test_df["price_per_sqft"].to_numpy(dtype=np.float64)
    y_pred = np.asarray(model.predict(prep.transform(test_df)), dtype=np.float64)

    q_80, q_90 = resolve_conformal_quantiles(cal)
    lo80, hi80 = predict_conformal_intervals(y_pred, q_80)
    lo90, hi90 = predict_conformal_intervals(y_pred, q_90)

    cov80 = evaluate_conformal_coverage(y_test, lo80, hi80)["empirical_coverage"]
    cov90 = evaluate_conformal_coverage(y_test, lo90, hi90)["empirical_coverage"]
    assert abs(cov80 - 0.80) <= 0.02, f"80% coverage {cov80:.4f} outside +/-2 pts"
    assert abs(cov90 - 0.90) <= 0.02, f"90% coverage {cov90:.4f} outside +/-2 pts"


def test_fair_price_endpoint_conformal_schema_edges_and_old_client_compat() -> None:
    with TestClient(app_main.app) as client:
        ctx = client.get("/api/v1/localities/1/context").json()
        base_payload = {
            **ctx["model_features"],
            "land_type": ctx["default_land_type"],
            "area_sqft": ctx["typical_area_sqft"],
            "road_width_ft": ctx["typical_road_width_ft"],
        }
        pred = client.post("/api/v1/valuation/predict", json=base_payload).json()[
            "predicted_price_per_sqft"
        ]

        # Old-client request with tolerance_pct=10.0 still valid and returns tolerance_pct_note
        old_res = client.post(
            "/api/v1/valuation/fair-price",
            json={**base_payload, "asking_price_per_sqft": pred, "tolerance_pct": 10.0},
        )
        assert old_res.status_code == 200
        body = old_res.json()
        assert body["verdict"] == "fair"
        assert body["band_low"] == pytest.approx(body["interval_80_low"])
        assert body["band_high"] == pytest.approx(body["interval_80_high"])
        assert body["interval_90_low"] < body["interval_80_low"] < pred
        assert pred < body["interval_80_high"] < body["interval_90_high"]
        assert body["calibration"]["method"] in ("global_relative", "land_type_conditional_relative")
        assert body["calibration"]["n_calibration"] == 960
        assert isinstance(body["calibration"]["groups"], list)
        assert body["tolerance_pct_note"] == TOLERANCE_IGNORED_NOTE

        # Without tolerance_pct, intervals are identical and tolerance_pct_note is None
        clean_res = client.post(
            "/api/v1/valuation/fair-price",
            json={**base_payload, "asking_price_per_sqft": pred},
        )
        assert clean_res.status_code == 200
        clean_body = clean_res.json()
        assert clean_body["tolerance_pct_note"] is None
        assert clean_body["interval_80_low"] == pytest.approx(body["interval_80_low"])
        assert clean_body["interval_90_high"] == pytest.approx(body["interval_90_high"])

        lo90 = body["interval_90_low"]
        lo80 = body["interval_80_low"]
        hi80 = body["interval_80_high"]
        hi90 = body["interval_90_high"]

        # Exact edge verdict checks through the HTTP endpoint
        edge_cases = [
            (lo90 - 1.0, "underpriced"),
            (lo90, "slightly_underpriced"),
            (lo80 - 0.01, "slightly_underpriced"),
            (lo80, "fair"),
            (hi80, "fair"),
            (hi80 + 0.01, "slightly_overpriced"),
            (hi90, "slightly_overpriced"),
            (hi90 + 1.0, "overpriced"),
        ]
        for asking, expected_verdict in edge_cases:
            res = client.post(
                "/api/v1/valuation/fair-price",
                json={**base_payload, "asking_price_per_sqft": asking},
            )
            assert res.status_code == 200
            assert res.json()["verdict"] == expected_verdict, (
                f"asking={asking} expected {expected_verdict}, got {res.json()['verdict']}"
            )
