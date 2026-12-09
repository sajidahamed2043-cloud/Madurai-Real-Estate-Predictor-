"""Unit, parity, privacy, and API regression tests for Valuate-a-Pin (backend.pin_valuation)."""

from __future__ import annotations

import logging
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
from backend.pin_valuation import (  # noqa: E402
    PinOutOfAreaError,
    load_pin_valuation_config,
    resolve_pin,
)
from backend.reliability.scoring import TrainingRangeBounds, score_reliability  # noqa: E402
from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402
from ml.training.config import (  # noqa: E402
    ALL_FEATURE_COLUMNS,
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
)


@pytest.mark.parametrize(
    ("lat", "lng"),
    [
        (9.79, 78.12),   # south of bbox
        (10.06, 78.12),  # north of bbox
        (9.92, 77.99),   # west of bbox
        (9.92, 78.27),   # east of bbox
        (13.08, 80.27),  # Chennai
    ],
)
def test_resolve_pin_rejects_outside_bbox(lat: float, lng: float) -> None:
    with pytest.raises(PinOutOfAreaError) as exc_info:
        resolve_pin(lat, lng)
    assert exc_info.value.code == "out_of_area"


def test_resolve_pin_centroid_assignment_rounding_and_far_flag() -> None:
    cfg = load_pin_valuation_config()
    simmakkal = next(l for l in MADURAI_LOCALITIES if l["name"] == "Simmakkal")
    res = resolve_pin(simmakkal["latitude"], simmakkal["longitude"], config=cfg)
    assert res["assigned_locality"] == "Simmakkal"
    assert res["distance_km"] == 0.0
    assert res["far_from_known_localities"] is False
    assert res["lat_rounded"] == round(simmakkal["latitude"], cfg.coord_round_decimals)
    assert res["lng_rounded"] == round(simmakkal["longitude"], cfg.coord_round_decimals)

    # Near bbox corner (far from all 18 centroids) -> inside bbox but far_from_known_localities=True
    edge = resolve_pin(9.805, 78.255, config=cfg)
    assert edge["distance_km"] > cfg.max_assign_km
    assert edge["far_from_known_localities"] is True


def test_reliability_far_from_known_localities_caps_at_medium() -> None:
    bounds = TrainingRangeBounds(600.0, 12000.0, 15.0, 100.0, 1.0, 99.0)
    base = {
        "area_sqft": 1800.0,
        "road_width_ft": 40.0,
        "land_type": "commercial",
        "ml_estimate": 10000.0,
        "training_bounds": bounds,
        "comparables": {
            "items": [{"parcel_id": i, "similarity": 0.90, "price_per_sqft": 10000.0} for i in range(1, 6)],
            "median": 10000.0,
            "min": 9500.0,
            "max": 10500.0,
            "dispersion": 0.10,
            "relaxed_land_type": False,
        },
        "conformal_half_width": 0.1595,
        "calibration_slice_n": 234,
    }
    assert score_reliability({**base, "far_from_known_localities": False})["level"] == "High"
    far_res = score_reliability({**base, "far_from_known_localities": True})
    assert far_res["level"] == "Medium"
    assert far_res["signals"]["far_from_known_localities"]["passed"] is False
    assert any("far from the nearest covered locality" in r.lower() for r in far_res["reasons"])


@pytest.fixture(scope="module")
def api_client():
    with TestClient(app_main.app) as client:
        yield client


def test_pin_at_locality_centroid_matches_locality_flow_parity(api_client: TestClient) -> None:
    """Dropping a pin on a locality centroid yields identical prediction & landmark distances."""
    ctx = api_client.get("/api/v1/localities/1/context").json()
    lat = ctx["model_features"]["latitude"]
    lng = ctx["model_features"]["longitude"]
    land_type = ctx["default_land_type"]
    area_sqft = ctx["typical_area_sqft"]
    road_width_ft = ctx["typical_road_width_ft"]
    asking = 12000.0

    loc_res = api_client.post(
        "/api/v1/valuation/fair-price",
        json={
            **ctx["model_features"],
            "land_type": land_type,
            "area_sqft": area_sqft,
            "road_width_ft": road_width_ft,
            "asking_price_per_sqft": asking,
        },
    )
    assert loc_res.status_code == 200
    loc_body = loc_res.json()

    pin_res = api_client.post(
        "/api/v1/valuation/pin",
        json={
            "lat": lat,
            "lng": lng,
            "land_type": land_type,
            "area_sqft": area_sqft,
            "road_width_ft": road_width_ft,
            "asking_price": asking,
        },
    )
    assert pin_res.status_code == 200
    pin_body = pin_res.json()

    assert pin_body["pin"]["assigned_locality"] == ctx["locality_name"]
    assert pin_body["pin"]["distance_km"] == 0.0
    assert pin_body["pin"]["far_from_known_localities"] is False
    assert pin_body["predicted_price_per_sqft"] == pytest.approx(
        loc_body["predicted_price_per_sqft"], abs=1e-6
    )
    assert pin_body["verdict"] == loc_body["verdict"]
    assert pin_body["interval_80_low"] == pytest.approx(loc_body["interval_80_low"], abs=1e-6)
    assert pin_body["interval_80_high"] == pytest.approx(loc_body["interval_80_high"], abs=1e-6)
    assert pin_body["derived_context"]["nearest_landmarks"] == ctx["nearest_landmarks"]
    assert pin_body["reliability"]["level"] == loc_body["reliability"]["level"]
    assert pin_body["comparables"] == loc_body["comparables"]


def test_pin_privacy_no_raw_coords_in_response_or_logs_and_out_of_area_error(
    api_client: TestClient, caplog: pytest.LogCaptureFixture
) -> None:
    raw_lat = 9.927123456
    raw_lng = 78.115987654
    with caplog.at_level(logging.DEBUG):
        res = api_client.post(
            "/api/v1/valuation/pin",
            json={
                "lat": raw_lat,
                "lng": raw_lng,
                "land_type": "residential",
                "area_sqft": 1500.0,
            },
        )
    assert res.status_code == 200
    body = res.json()
    assert body["pin"]["lat_rounded"] == 9.927
    assert body["pin"]["lng_rounded"] == 78.116
    assert "9.927123" not in str(body)
    assert "78.115987" not in str(body)
    assert "9.927123" not in caplog.text
    assert "78.115987" not in caplog.text

    # Out of area returns typed 422 error
    out_res = api_client.post(
        "/api/v1/valuation/pin",
        json={"lat": 13.0827, "lng": 80.2707, "land_type": "residential", "area_sqft": 1500.0},
    )
    assert out_res.status_code == 422
    assert out_res.json()["detail"]["code"] == "out_of_area"


def test_existing_endpoints_regression_unchanged_for_3_fixed_inputs(
    api_client: TestClient,
) -> None:
    df = pd.read_csv(DEFAULT_DATA_PATH)
    _, test_df = train_test_split(
        df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    model = app_main.app.state.model
    preprocessor = app_main.app.state.preprocessor

    for idx in (0, 5, 12):
        row_df = test_df.iloc[[idx]]
        payload = {
            col: (row_df.iloc[0][col].item() if hasattr(row_df.iloc[0][col], "item") else row_df.iloc[0][col])
            for col in ALL_FEATURE_COLUMNS
        }
        direct_pred = float(model.predict(preprocessor.transform(row_df))[0])
        res = api_client.post("/api/v1/valuation/predict", json=payload)
        assert res.status_code == 200
        assert res.json()["predicted_price_per_sqft"] == pytest.approx(direct_pred, abs=1e-9)
