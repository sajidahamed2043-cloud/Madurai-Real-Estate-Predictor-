"""Tests for landmark alignment, GET /api/v1/localities/{id}/context, and 18-locality sanity guard."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for _path in (ROOT_DIR, BACKEND_DIR):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import app.main as app_main  # noqa: E402
from app.api.schemas import ParcelFeaturesRequest  # noqa: E402
from app.services.landmark_names import MAIN_ROAD_NAMED, verify_landmark_alignment  # noqa: E402
from ml.data_generation.constants import (  # noqa: E402
    ALLOWED_AGRI_LOCALITIES,
    BUS_STAND_POINTS,
    CITY_CENTRE_POINT,
    COMMERCIAL_HUB_POINTS,
    HOSPITAL_POINTS,
    MAIN_ROAD_NODES,
    RAILWAY_POINTS,
    SCHOOL_POINTS,
)
from ml.data_generation.generate_parcels import haversine_km, min_haversine_km  # noqa: E402

DERIVED_24_SPATIAL_INFRA_KEYS = {
    "latitude",
    "longitude",
    "dist_main_road_km",
    "dist_bus_stand_km",
    "dist_railway_km",
    "dist_hospital_km",
    "dist_school_km",
    "dist_commercial_hub_km",
    "dist_city_centre_km",
    "nearest_project_name",
    "nearest_project_category",
    "nearest_project_stage_as_of_date",
    "nearest_project_location_precision",
    "nearest_project_distance_km",
    "nearest_project_stage_weight",
    "nearest_project_weighted_influence",
    "project_count_within_3km",
    "project_count_within_5km",
    "weighted_influence_within_3km",
    "weighted_influence_within_5km",
    "dist_nearest_metro_km",
    "dist_nearest_ring_road_km",
    "dist_nearest_it_park_km",
    "dist_nearest_hospital_project_km",
}


def test_landmark_names_stay_aligned_with_constants() -> None:
    verify_landmark_alignment()
    assert all("major junction" in lm.name.lower() for lm in MAIN_ROAD_NAMED)


def test_locality_context_returns_404_for_unknown_id() -> None:
    with TestClient(app_main.app) as client:
        res = client.get("/api/v1/localities/9999/context")
    assert res.status_code == 404


def test_all_18_localities_context_predict_distances_and_sanity_guard() -> None:
    with TestClient(app_main.app) as client:
        locs_res = client.get("/api/v1/localities")
        assert locs_res.status_code == 200
        localities = locs_res.json()["localities"]
        assert len(localities) == 18

        agri_allowed_names: set[str] = set()

        for loc in localities:
            lid = loc["locality_id"]
            lname = loc["locality_name"]
            avg_price = float(loc["avg_price_per_sqft"])

            ctx_res = client.get(f"/api/v1/localities/{lid}/context")
            assert ctx_res.status_code == 200, f"Failed for locality {lid} ({lname})"
            ctx = ctx_res.json()

            mf = ctx["model_features"]
            # Contains all 24 derived spatial/infra features + locality_name & zone_type
            assert DERIVED_24_SPATIAL_INFRA_KEYS.issubset(mf.keys())
            assert mf["locality_name"] == lname
            assert mf["zone_type"] == loc["zone_type"]
            assert len(mf) == 26  # 24 spatial/infra + locality_name + zone_type

            # Distances match direct min_haversine_km over constants.py
            lat, lon = float(mf["latitude"]), float(mf["longitude"])
            assert mf["dist_main_road_km"] == pytest.approx(
                round(min_haversine_km(lat, lon, MAIN_ROAD_NODES), 4), abs=1e-4
            )
            assert mf["dist_bus_stand_km"] == pytest.approx(
                round(min_haversine_km(lat, lon, BUS_STAND_POINTS), 4), abs=1e-4
            )
            assert mf["dist_railway_km"] == pytest.approx(
                round(min_haversine_km(lat, lon, RAILWAY_POINTS), 4), abs=1e-4
            )
            assert mf["dist_hospital_km"] == pytest.approx(
                round(min_haversine_km(lat, lon, HOSPITAL_POINTS), 4), abs=1e-4
            )
            assert mf["dist_school_km"] == pytest.approx(
                round(min_haversine_km(lat, lon, SCHOOL_POINTS), 4), abs=1e-4
            )
            assert mf["dist_commercial_hub_km"] == pytest.approx(
                round(min_haversine_km(lat, lon, COMMERCIAL_HUB_POINTS), 4), abs=1e-4
            )
            assert mf["dist_city_centre_km"] == pytest.approx(
                round(haversine_km(lat, lon, CITY_CENTRE_POINT[0], CITY_CENTRE_POINT[1]), 4),
                abs=1e-4,
            )

            # Nearest landmarks & reference note
            landmarks = ctx["nearest_landmarks"]
            for cat in (
                "main_road",
                "bus_stand",
                "railway",
                "hospital",
                "school",
                "commercial_hub",
                "city_centre",
            ):
                assert cat in landmarks
                assert isinstance(landmarks[cat]["name"], str) and landmarks[cat]["name"]
                assert landmarks[cat]["distance_km"] >= 0.0
            assert "major junction" in landmarks["main_road"]["name"].lower()
            assert "approximate reference" in ctx["note"].lower()

            if "agricultural" in ctx["allowed_land_types"]:
                agri_allowed_names.add(lname)

            # Merging model_features + user inputs passes ParcelFeaturesRequest and /predict -> 200
            merged = {
                **mf,
                "area_sqft": ctx["typical_area_sqft"],
                "road_width_ft": ctx["typical_road_width_ft"],
                "land_type": ctx["default_land_type"],
            }
            validated = ParcelFeaturesRequest(**merged)
            pred_res = client.post("/api/v1/valuation/predict", json=validated.model_dump())
            assert pred_res.status_code == 200
            predicted = float(pred_res.json()["predicted_price_per_sqft"])

            # Sanity guard: predicted price within 0.5x to 1.5x of locality avg_price_per_sqft
            ratio = predicted / avg_price
            assert 0.5 <= ratio <= 1.5, (
                f"Sanity guard failed for {lname}: predicted={predicted:.2f}, "
                f"avg={avg_price:.2f}, ratio={ratio:.3f}"
            )

        # Agricultural allowed for exactly the 7 localities with share > 0
        assert agri_allowed_names == ALLOWED_AGRI_LOCALITIES
        assert len(agri_allowed_names) == 7
