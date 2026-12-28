"""In-process FastAPI smoke test across every public endpoint on a throwaway DB copy.

Never modifies ``dev.db``. Exits 0 if all checks pass, 1 if any check fails.

Usage:
    python scripts/smoke_test.py
"""

from __future__ import annotations

import os
import shutil
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import app.main as app_main  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from app.models.patta_chitta_document import PattaChittaDocument  # noqa: E402
from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402


@dataclass
class SmokeCheckResult:
    name: str
    endpoint: str
    passed: bool
    status_code: int
    detail: str


def run_smoke_test() -> list[SmokeCheckResult]:
    """Run every public API endpoint against a throwaway SQLite copy of dev.db."""
    results: list[SmokeCheckResult] = []
    source_db = Path(os.environ.get("MLI_TEST_DB_SOURCE", PROJECT_ROOT / "dev.db")).resolve()

    with tempfile.TemporaryDirectory(prefix="madurai_smoke_") as tmpdir:
        tmp_db = Path(tmpdir) / "smoke_dev.db"
        if source_db.is_file():
            shutil.copy2(source_db, tmp_db)
            from scripts.city_scope_migration import migrate
            migrate(tmp_db, "upgrade")

        engine = create_engine(
            f"sqlite:///{tmp_db.as_posix()}",
            connect_args={"check_same_thread": False},
        )
        Base.metadata.create_all(bind=engine)
        SmokeSession = sessionmaker(autocommit=False, autoflush=False, bind=engine)

        # Ensure at least one locality & a confirmed fixture document exist in the throwaway DB
        with SmokeSession() as db:
            first_loc = db.scalar(select(Locality).order_by(Locality.id).limit(1))
            if first_loc is None:
                for loc in MADURAI_LOCALITIES:
                    db.add(
                        Locality(
                            name=str(loc["name"]),
                            latitude=float(loc["latitude"]),
                            longitude=float(loc["longitude"]),
                            zone_type=str(loc["zone_type"]),
                        )
                    )
                db.commit()
                first_loc = db.scalar(select(Locality).order_by(Locality.id).limit(1))

            fixture_doc = PattaChittaDocument(
                locality_id=first_loc.id if first_loc is not None else None,
                survey_number="123/4A",
                extracted_area_value=1500.0,
                extracted_area_unit="sqft",
                land_classification="residential",
                redacted_ocr_text="[OWNER LINE REDACTED]\nS.No: 123/4A\nArea: 1500 sqft",
                extraction_confidence=0.9,
                review_status="confirmed",
            )
            db.add(fixture_doc)
            db.commit()
            db.refresh(fixture_doc)
            fixture_doc_id = int(fixture_doc.id)
            fixture_loc_id = int(first_loc.id) if first_loc is not None else 1

        app = app_main.create_app()
        app.state.schema_engine = engine

        def _override_get_db():
            db = SmokeSession()
            try:
                yield db
            finally:
                db.close()

        app.dependency_overrides[get_db] = _override_get_db

        def _record(name: str, endpoint: str, resp: Any, ok: bool, detail: str) -> None:
            results.append(
                SmokeCheckResult(
                    name=name,
                    endpoint=endpoint,
                    passed=bool(ok),
                    status_code=int(resp.status_code),
                    detail=detail,
                )
            )

        with TestClient(app) as client:
            # 1. Health
            r = client.get("/api/health")
            body = r.json() if r.status_code == 200 else {}
            _record("Health", "GET /api/health", r, r.status_code == 200 and body.get("status") == "ok", f"status={body.get('status')}")

            # 2. Localities
            r = client.get("/api/v1/localities")
            locs = r.json().get("localities", []) if r.status_code == 200 else []
            _record("Localities", "GET /api/v1/localities", r, r.status_code == 200 and len(locs) == 18, f"count={len(locs)}")

            # 3. Locality context
            r = client.get("/api/v1/localities/1/context")
            ctx = r.json() if r.status_code == 200 else {}
            _record("Locality Context", "GET /api/v1/localities/1/context", r, r.status_code == 200 and "model_features" in ctx, f"locality={ctx.get('locality_name')}")

            base_parcel = {
                **ctx["model_features"],
                "land_type": ctx["default_land_type"],
                "area_sqft": ctx["typical_area_sqft"],
                "road_width_ft": ctx["typical_road_width_ft"],
            }

            # 4. Predict
            r = client.post("/api/v1/valuation/predict", json=base_parcel)
            pb = r.json() if r.status_code == 200 else {}
            _record(
                "Valuation Predict",
                "POST /api/v1/valuation/predict",
                r,
                r.status_code == 200 and pb.get("predicted_price_per_sqft", 0) > 0 and "reliability" in pb and "comparables" in pb,
                f"reliability={pb.get('reliability', {}).get('level')}",
            )

            # 5. Fair-Price + SHAP explain
            r = client.post(
                "/api/v1/valuation/fair-price",
                json={**base_parcel, "asking_price_per_sqft": pb.get("predicted_price_per_sqft", 8000.0)},
            )
            fb = r.json() if r.status_code == 200 else {}
            _record(
                "Fair-Price + Explain",
                "POST /api/v1/valuation/fair-price",
                r,
                r.status_code == 200 and "verdict" in fb and len(fb.get("explanation", [])) > 0 and "reliability" in fb,
                f"verdict={fb.get('verdict')}, shap_items={len(fb.get('explanation', []))}",
            )

            # 6. Guideline values GET
            r = client.get("/api/v1/guideline-values")
            gb = r.json() if r.status_code == 200 else {}
            _record("Guideline GET", "GET /api/v1/guideline-values", r, r.status_code == 200 and "items" in gb, f"count={gb.get('count')}")

            # 7. Simulation v1 (backward compatible)
            r = client.post(
                "/api/v1/simulation/infra-uplift",
                json={"locality_id": 1, "project_type": "metro_or_rail", "status": "approved", "distance_km": 1.0},
            )
            sb1 = r.json() if r.status_code == 200 else {}
            _record("Simulation v1", "POST /api/v1/simulation/infra-uplift", r, r.status_code == 200 and "combined_mean_price" in sb1, f"uplift={sb1.get('uplift_fraction')}")

            # 8. Simulation v2 (scenarios)
            r = client.post("/api/v1/simulation/scenarios", json={"locality_id": 1})
            sb2 = r.json() if r.status_code == 200 else {}
            _record("Simulation v2", "POST /api/v1/simulation/scenarios", r, r.status_code == 200 and sb2.get("available") is True and "scenarios" in sb2, f"projects={sb2.get('project_count')}")

            # 9. Pin valuation (valid)
            r = client.post(
                "/api/v1/valuation/pin",
                json={"lat": 9.9277, "lng": 78.1158, "land_type": "commercial", "area_sqft": 1200.0},
            )
            pin_ok = r.json() if r.status_code == 200 else {}
            _record("Pin Valuation (valid)", "POST /api/v1/valuation/pin", r, r.status_code == 200 and "pin" in pin_ok and "reliability" in pin_ok, f"loc={pin_ok.get('pin', {}).get('assigned_locality')}")

            # 10. Pin valuation (out_of_coverage)
            r = client.post(
                "/api/v1/valuation/pin",
                json={"lat": 9.810, "lng": 78.250, "land_type": "residential", "area_sqft": 1500.0},
            )
            pin_err = r.json().get("detail", {}) if r.status_code == 422 else {}
            _record("Pin Valuation (out_of_coverage)", "POST /api/v1/valuation/pin", r, r.status_code == 422 and pin_err.get("code") == "out_of_coverage", f"code={pin_err.get('code')}")

            # 11. Compare two plots
            r = client.post(
                "/api/v1/valuation/compare",
                json={
                    "plot_a": {"locality_id": 1, "land_type": "commercial", "area_sqft": 1500.0},
                    "plot_b": {"locality_id": 2, "land_type": "commercial", "area_sqft": 1500.0},
                },
            )
            cb = r.json() if r.status_code == 200 else {}
            _record("Compare Plots", "POST /api/v1/valuation/compare", r, r.status_code == 200 and "comparison" in cb and "plot_a" in cb and "plot_b" in cb, f"drivers={len(cb.get('comparison', {}).get('top_drivers', []))}")

            # 12. Documents screen (confirmed fixture doc in throwaway DB)
            r = client.post(
                f"/api/v1/documents/{fixture_doc_id}/screen",
                json={"locality_id": fixture_loc_id, "land_type": "residential", "area_sqft": 1500.0},
            )
            db_res = r.json() if r.status_code == 200 else {}
            _record("Documents Screen", f"POST /api/v1/documents/{fixture_doc_id}/screen", r, r.status_code == 200 and "checks" in db_res and "summary" in db_res, f"matched={db_res.get('summary', {}).get('matched')}")

            # 13. Report meta
            r = client.get("/api/v1/report/meta")
            rm = r.json() if r.status_code == 200 else {}
            _record("Report Meta", "GET /api/v1/report/meta", r, r.status_code == 200 and "model_name" in rm and len(rm.get("disclaimers", [])) >= 4, f"model={rm.get('model_variant')}")

        engine.dispose()

    return results


def print_smoke_table(results: list[SmokeCheckResult]) -> None:
    print(f"{'Result':<6} | {'HTTP':<4} | {'Check':<32} | {'Endpoint':<36} | Detail")
    print("-" * 110)
    for r in results:
        tag = "PASS" if r.passed else "FAIL"
        print(f"{tag:<6} | {r.status_code:<4} | {r.name:<32} | {r.endpoint:<36} | {r.detail}")
    passed = sum(1 for r in results if r.passed)
    print("-" * 110)
    print(f"Summary: {passed}/{len(results)} checks passed.")


def main() -> int:
    results = run_smoke_test()
    print_smoke_table(results)
    return 0 if all(r.passed for r in results) else 1


if __name__ == "__main__":
    raise SystemExit(main())
