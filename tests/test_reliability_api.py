"""API integration and regression tests for reliability and comparables on valuation endpoints."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient
from sklearn.model_selection import train_test_split

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for path in (ROOT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import app.main as app_main  # noqa: E402
from ml.training.config import (  # noqa: E402
    ALL_FEATURE_COLUMNS,
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
)
from ml.valuation.fair_price import check_fair_price  # noqa: E402


@pytest.fixture(scope="module")
def api_client():
    with TestClient(app_main.app) as client:
        yield client


@pytest.fixture(scope="module")
def fixed_test_parcels() -> list[tuple[pd.DataFrame, dict]]:
    """Three deterministic parcels from the held-out test split."""
    df = pd.read_csv(DEFAULT_DATA_PATH)
    _, test_df = train_test_split(
        df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    samples: list[tuple[pd.DataFrame, dict]] = []
    for idx in (0, 5, 12):
        row_df = test_df.iloc[[idx]]
        payload = {}
        for col in ALL_FEATURE_COLUMNS:
            val = row_df.iloc[0][col]
            payload[col] = val.item() if hasattr(val, "item") else val
        samples.append((row_df, payload))
    return samples


def test_predict_and_fair_price_include_reliability_and_comparables(
    api_client: TestClient, fixed_test_parcels
) -> None:
    _, payload = fixed_test_parcels[0]

    pred_res = api_client.post("/api/v1/valuation/predict", json=payload)
    assert pred_res.status_code == 200
    pred_body = pred_res.json()
    assert pred_body["reliability"]["level"] in ("High", "Medium", "Low")
    assert isinstance(pred_body["reliability"]["outside_training_range"], bool)
    assert isinstance(pred_body["reliability"]["reasons"], list)
    assert len(pred_body["reliability"]["reasons"]) <= 4
    assert isinstance(pred_body["reliability"]["signals"], dict)
    assert len(pred_body["comparables"]["items"]) == 5
    assert pred_body["comparables"]["median"] > 0
    assert pred_body["comparables"]["min"] <= pred_body["comparables"]["median"] <= pred_body["comparables"]["max"]
    assert isinstance(pred_body["comparables"]["relaxed_land_type"], bool)

    fair_res = api_client.post(
        "/api/v1/valuation/fair-price",
        json={**payload, "asking_price_per_sqft": pred_body["predicted_price_per_sqft"]},
    )
    assert fair_res.status_code == 200
    fair_body = fair_res.json()
    assert fair_body["reliability"] == pred_body["reliability"]
    assert fair_body["comparables"] == pred_body["comparables"]


def test_regression_existing_numbers_unchanged_for_3_fixed_inputs(
    api_client: TestClient, fixed_test_parcels
) -> None:
    """All pre-existing fair-price and prediction numbers remain identical to direct model calls."""
    model = app_main.app.state.model
    preprocessor = app_main.app.state.preprocessor
    explainer = app_main.app.state.explainer
    calibration = app_main.app.state.calibration

    for row_df, payload in fixed_test_parcels:
        asking = 8500.0
        direct = check_fair_price(
            model=model,
            preprocessor=preprocessor,
            parcel_row=payload,
            asking_price_per_sqft=asking,
            explainer=explainer,
            calibration=calibration,
        )
        res = api_client.post(
            "/api/v1/valuation/fair-price",
            json={**payload, "asking_price_per_sqft": asking},
        )
        assert res.status_code == 200
        body = res.json()

        for field in (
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
            assert body[field] == pytest.approx(direct[field], abs=1e-9)
        assert body["verdict"] == direct["verdict"]
        assert body["calibration"] == direct["calibration"]

        # Predict endpoint matches direct model.predict too
        pred_res = api_client.post("/api/v1/valuation/predict", json=payload)
        assert pred_res.status_code == 200
        direct_pred = float(model.predict(preprocessor.transform(row_df))[0])
        assert pred_res.json()["predicted_price_per_sqft"] == pytest.approx(direct_pred, abs=1e-9)


def test_empty_dataset_returns_nulls_instead_of_zeros(fixed_test_parcels) -> None:
    """When comparables < 1, API returns nulls for median/min/max/dispersion and Low reliability."""
    _, payload = fixed_test_parcels[0]
    empty_df = pd.DataFrame(
        columns=["locality_name", "land_type", "zone_type", "area_sqft", "road_width_ft", "price_per_sqft"]
    )
    with TestClient(app_main.create_app()) as local_client:
        local_client.app.state.parcels_df = empty_df
        res = local_client.post(
            "/api/v1/valuation/fair-price",
            json={**payload, "asking_price_per_sqft": 9000.0},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["comparables"]["items"] == []
        assert body["comparables"]["median"] is None
        assert body["comparables"]["min"] is None
        assert body["comparables"]["max"] is None
        assert body["comparables"]["dispersion"] is None
        assert body["reliability"]["level"] == "Low"


def test_out_of_range_area_alone_sets_flag_and_caps_at_medium_via_api(
    api_client: TestClient, fixed_test_parcels
) -> None:
    _, payload = fixed_test_parcels[0]
    extreme_payload = {**payload, "area_sqft": 75000.0, "asking_price_per_sqft": 9000.0}
    res = api_client.post("/api/v1/valuation/fair-price", json=extreme_payload)
    assert res.status_code == 200
    body = res.json()
    assert body["reliability"]["outside_training_range"] is True
    assert body["reliability"]["signals"]["in_training_range"]["passed"] is False
    assert any("Area is larger than 99%" in r for r in body["reliability"]["reasons"])
    # Unless 2+ core comparable signals also fail, out-of-range alone caps at Medium (never Low)
    core_fails = sum(
        1
        for k in ("comparable_support", "comparable_agreement", "comparable_dispersion")
        if not body["reliability"]["signals"][k]["passed"]
    )
    if core_fails < 2:
        assert body["reliability"]["level"] == "Medium"
    else:
        assert body["reliability"]["level"] == "Low"
