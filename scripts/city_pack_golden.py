"""Capture/check C1 responses against an untouched temporary copy of dev.db.

Only --capture writes the checked-in baseline. Run it before application changes.
Normal execution compares full response JSON, including order and exact numbers.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = ROOT / "tests/fixtures/city_pack/golden.json"
for path in (ROOT, ROOT / "backend"):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def collect(client):
    records = []

    def request(label, method, url, payload=None, expected_status=200):
        response = client.request(method, url, **({"json": payload} if payload is not None else {}))
        assert response.status_code == expected_status, (label, response.status_code, response.text)
        body = response.json()
        records.append(dict(label=label, method=method, url=url, payload=payload,
                            status=response.status_code, body=body))
        return body

    request("localities", "GET", "/api/v1/localities")
    for lid in (1, 18):
        ctx = request(f"context-{lid}", "GET", f"/api/v1/localities/{lid}/context")
        parcel = {**ctx["model_features"], "land_type": ctx["default_land_type"],
                  "area_sqft": 1500.0, "road_width_ft": 30.0}
        request(f"predict-{lid}", "POST", "/api/v1/valuation/predict", parcel)
        request(f"fair-price-{lid}", "POST", "/api/v1/valuation/fair-price", {**parcel, "asking_price_per_sqft": 6000})
        request(f"brief-{lid}", "GET", f"/api/v1/localities/{lid}/brief")
        request(f"what-if-{lid}", "POST", "/api/v1/simulation/scenarios",
                {"locality_id": lid, "area_sqft": 1500, "exclude_snapshot_projects": False})
    request("compare", "POST", "/api/v1/valuation/compare", {
        "plot_a": {"locality_id": 1, "land_type": "residential", "area_sqft": 1500, "road_width_ft": 30},
        "plot_b": {"locality_id": 6, "land_type": "residential", "area_sqft": 1500, "road_width_ft": 30}})
    request("budget", "POST", "/api/v1/valuation/budget-finder",
            {"budget_inr": 8500000, "area_sqft": 1500, "land_type": "residential"})
    request("pin", "POST", "/api/v1/valuation/pin",
            {"lat": 9.9277, "lng": 78.1158, "land_type": "commercial", "area_sqft": 1200})
    request("pin-outside", "POST", "/api/v1/valuation/pin",
            {"lat": 12.97, "lng": 77.59, "land_type": "residential", "area_sqft": 1200}, 422)
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--capture", action="store_true")
    args = parser.parse_args()
    os.environ["RAPIDFUZZ_IMPLEMENTATION"] = "python"
    with tempfile.TemporaryDirectory(prefix="mli-golden-") as temporary:
        db = Path(temporary) / "dev.db"
        shutil.copy2(Path(os.environ.get("MLI_TEST_DB_SOURCE", ROOT / "dev.db")), db)
        from scripts.city_scope_migration import migrate
        migrate(db, "upgrade")
        os.environ["DATABASE_URL"] = "sqlite:///" + db.as_posix()
        from fastapi.testclient import TestClient
        from app.main import create_app

        with TestClient(create_app()) as client:
            records = collect(client)
        from app.db.session import engine
        engine.dispose()
    if args.capture:
        assert not GOLDEN.exists(), "Golden baseline exists. Do not overwrite it after refactoring."
        GOLDEN.parent.mkdir(parents=True, exist_ok=True)
        GOLDEN.write_text(json.dumps(records, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8")
        print(f"Captured {len(records)} responses before code changes")
    else:
        expected = json.loads(GOLDEN.read_text(encoding="utf-8"))
        assert len(records) == len(expected)
        for actual, wanted in zip(records, expected):
            assert canonical(actual) == canonical(wanted), f"Golden mismatch: {actual['label']}"
        print(f"Exact golden match: {len(records)}/{len(expected)} responses")
    print("Response SHA-256:", hashlib.sha256(canonical(records).encode()).hexdigest())


if __name__ == "__main__":
    main()
