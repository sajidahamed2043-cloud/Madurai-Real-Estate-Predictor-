"""Tests for extended GET /api/v1/localities payload and single-source urban/rural derivation."""

from __future__ import annotations

import sys
from pathlib import Path

import pandas as pd
import pytest
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for path in (ROOT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import app.main as app_main  # noqa: E402
from ml.data_generation.localities import derive_urban_rural  # noqa: E402
from ml.training.config import DEFAULT_DATA_PATH  # noqa: E402


@pytest.mark.parametrize(
    ("zone_type", "expected"),
    [
        ("core", "urban"),
        ("developed", "urban"),
        ("developing", "rural"),
        ("peripheral", "rural"),
        ("  CORE  ", "urban"),
        ("Peripheral", "rural"),
    ],
)
def test_derive_urban_rural_all_four_zone_types(zone_type: str, expected: str) -> None:
    assert derive_urban_rural(zone_type) == expected


def test_derive_urban_rural_rejects_unknown_zone_type() -> None:
    with pytest.raises(ValueError, match="Unknown zone_type"):
        derive_urban_rural("suburban")


def test_localities_endpoint_returns_extended_fields_and_exact_avg_prices() -> None:
    parcels_df = pd.read_csv(DEFAULT_DATA_PATH)
    expected_means = (
        parcels_df.groupby("locality_id")["price_per_sqft"].mean().round(2).to_dict()
    )

    with TestClient(app_main.app) as client:
        response = client.get("/api/v1/localities")

    assert response.status_code == 200
    localities = response.json()["localities"]
    assert len(localities) == 18

    seen_zones: set[str] = set()
    urban_count = 0
    rural_count = 0

    for item in localities:
        assert set(item.keys()) == {
            "locality_id",
            "locality_name",
            "latitude",
            "longitude",
            "zone_type",
            "urban_rural",
            "avg_price_per_sqft",
            "parcel_count",
            "provenance",
        }
        zone = item["zone_type"]
        seen_zones.add(zone)
        assert item["urban_rural"] == derive_urban_rural(zone)
        if item["urban_rural"] == "urban":
            urban_count += 1
        else:
            rural_count += 1

        assert item["avg_price_per_sqft"] == pytest.approx(
            expected_means[item["locality_id"]], abs=1e-2
        )
        assert 9.8 <= item["latitude"] <= 10.0
        assert 78.0 <= item["longitude"] <= 78.3

    assert seen_zones == {"core", "developed", "developing", "peripheral"}
    assert urban_count == 9
    assert rural_count == 9
