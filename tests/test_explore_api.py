"""Tests for additive Explore API fields (parcel_count on localities)."""

from __future__ import annotations

import sys
from pathlib import Path

from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import create_app  # noqa: E402


def test_list_localities_includes_parcel_count_summing_to_dataset():
    with TestClient(create_app()) as client:
        resp = client.get("/api/v1/localities")
    assert resp.status_code == 200
    payload = resp.json()
    rows = payload["localities"]
    assert len(rows) == 18

    total_parcels = 0
    for row in rows:
        assert "parcel_count" in row
        assert isinstance(row["parcel_count"], int)
        assert row["parcel_count"] > 0
        total_parcels += row["parcel_count"]

    assert total_parcels == 6000
