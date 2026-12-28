"""Integration tests for Module 8: FastAPI endpoints and lifespan startup."""

from __future__ import annotations

import json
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
from app.api.schemas import FAIR_PRICE_SCOPE  # noqa: E402
from app.db.base import Base  # noqa: E402
from app.db.session import get_db  # noqa: E402
from ml.simulation.infra_impact import ASSUMPTION_NOTE  # noqa: E402
from ml.training.config import (  # noqa: E402
    ALL_FEATURE_COLUMNS,
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
)
from sqlalchemy import create_engine  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

SEED_PATH = ROOT_DIR / "city_packs" / "madurai" / "curated_projects.json"


@pytest.fixture(scope="module")
def api_client(tmp_path_factory: pytest.TempPathFactory):
    """Run FastAPI TestClient against an isolated temp SQLite DB so dev.db is never read or touched."""
    db_path = tmp_path_factory.mktemp("test_api_db") / "isolated.db"
    engine = create_engine(
        f"sqlite:///{db_path.as_posix()}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(bind=engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)

    def _override_get_db():
        with TestingSession() as db:
            yield db

    app_main.app.dependency_overrides[get_db] = _override_get_db
    try:
        with TestClient(app_main.app) as client:
            yield client
    finally:
        app_main.app.dependency_overrides.pop(get_db, None)
        engine.dispose()


@pytest.fixture(scope="module")
def sample_test_parcel_payload() -> tuple[pd.DataFrame, dict]:
    """Return the first test-split parcel as both a 1-row DataFrame and a JSON payload."""
    df = pd.read_csv(DEFAULT_DATA_PATH)
    _, test_df = train_test_split(
        df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    row_df = test_df.iloc[[0]]
    payload = {}
    for col in ALL_FEATURE_COLUMNS:
        val = row_df.iloc[0][col]
        payload[col] = val.item() if hasattr(val, "item") else val
    return row_df, payload


def test_health_endpoint_returns_200(api_client: TestClient) -> None:
    """GET /api/health continues to return HTTP 200."""
    response = api_client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_localities_returns_18_entries(api_client: TestClient) -> None:
    """GET /api/v1/localities returns all 18 localities."""
    response = api_client.get("/api/v1/localities")
    assert response.status_code == 200
    localities = response.json()["localities"]
    assert len(localities) == 18
    assert all("locality_id" in item and "locality_name" in item for item in localities)


def test_predict_matches_model_predict_within_1e_6(
    api_client: TestClient, sample_test_parcel_payload
) -> None:
    """POST /api/v1/valuation/predict matches model.predict on the same row within 1e-6."""
    row_df, payload = sample_test_parcel_payload
    response = api_client.post("/api/v1/valuation/predict", json=payload)
    assert response.status_code == 200

    api_pred = response.json()["predicted_price_per_sqft"]
    assert isinstance(api_pred, float) and api_pred > 0.0

    encoded = app_main.app.state.preprocessor.transform(row_df)
    direct_pred = float(app_main.app.state.model.predict(encoded)[0])
    assert api_pred == pytest.approx(direct_pred, abs=1e-6)


def test_no_locality_variant_ignores_locality_name_in_predict(
    api_client: TestClient, sample_test_parcel_payload
) -> None:
    """Under default model.variant='no_locality', locality_name is accepted but ignored."""
    assert app_main.app.state.model_variant == "no_locality"
    _, payload = sample_test_parcel_payload

    pred_a = api_client.post("/api/v1/valuation/predict", json=payload).json()[
        "predicted_price_per_sqft"
    ]
    alt_payload = {**payload, "locality_name": "CompletelyDifferentLocality"}
    res_b = api_client.post("/api/v1/valuation/predict", json=alt_payload)
    assert res_b.status_code == 200
    assert res_b.json()["predicted_price_per_sqft"] == pytest.approx(pred_a, abs=1e-9)


def test_fair_price_fair_underpriced_and_invalid_asking(
    api_client: TestClient, sample_test_parcel_payload
) -> None:
    """Fair-price endpoint handles fair, underpriced, scope, and HTTP 422 on asking=0."""
    _, payload = sample_test_parcel_payload
    pred = api_client.post("/api/v1/valuation/predict", json=payload).json()[
        "predicted_price_per_sqft"
    ]

    fair_res = api_client.post(
        "/api/v1/valuation/fair-price",
        json={**payload, "asking_price_per_sqft": pred},
    )
    assert fair_res.status_code == 200
    fair_body = fair_res.json()
    assert fair_body["verdict"] == "fair"
    assert fair_body["scope"] == FAIR_PRICE_SCOPE

    under_res = api_client.post(
        "/api/v1/valuation/fair-price",
        json={**payload, "asking_price_per_sqft": pred * 0.75},
    )
    assert under_res.status_code == 200
    assert under_res.json()["verdict"] == "underpriced"
    assert under_res.json()["scope"] == FAIR_PRICE_SCOPE

    zero_res = api_client.post(
        "/api/v1/valuation/fair-price",
        json={**payload, "asking_price_per_sqft": 0},
    )
    assert zero_res.status_code == 422


def test_simulation_uplift_and_validation_errors(api_client: TestClient) -> None:
    """Simulator endpoint returns exact assumption_note, arithmetic, and 422 on invalid inputs."""
    ok_res = api_client.post(
        "/api/v1/simulation/infra-uplift",
        json={
            "locality_id": 2,
            "project_type": "it_park",
            "status": "under_construction",
            "distance_km": 1.0,
        },
    )
    assert ok_res.status_code == 200
    body = ok_res.json()
    assert body["assumption_note"] == ASSUMPTION_NOTE
    assert "per_parcel" not in body
    assert body["combined_mean_price"] == pytest.approx(
        body["baseline_mean_price"] + body["uplift_mean_amount"], abs=1e-6
    )

    cancelled_res = api_client.post(
        "/api/v1/simulation/infra-uplift",
        json={
            "locality_id": 2,
            "project_type": "it_park",
            "status": "cancelled",
            "distance_km": 1.0,
        },
    )
    assert cancelled_res.status_code == 422

    unknown_loc_res = api_client.post(
        "/api/v1/simulation/infra-uplift",
        json={
            "locality_id": 9999,
            "project_type": "it_park",
            "status": "approved",
            "distance_km": 1.0,
        },
    )
    assert unknown_loc_res.status_code == 422


def test_infrastructure_projects_returns_seeded_unverified_list(
    api_client: TestClient,
) -> None:
    """GET /api/v1/infrastructure/projects returns seeded count with verified=False."""
    expected_count = len(json.loads(SEED_PATH.read_text(encoding="utf-8"))["projects"])
    res = api_client.get("/api/v1/infrastructure/projects")
    assert res.status_code == 200
    body = res.json()
    assert body["count"] == expected_count
    assert len(body["projects"]) == expected_count
    assert all(item["verified"] is False for item in body["projects"])


def test_unknown_extra_field_returns_422(
    api_client: TestClient, sample_test_parcel_payload
) -> None:
    """Extra unknown fields in request bodies are rejected with HTTP 422."""
    _, payload = sample_test_parcel_payload
    res = api_client.post(
        "/api/v1/valuation/predict",
        json={**payload, "unexpected_extra_field": 123},
    )
    assert res.status_code == 422


def test_explainer_built_once_across_multiple_fair_price_requests(
    monkeypatch: pytest.MonkeyPatch, sample_test_parcel_payload
) -> None:
    """build_explainer is called exactly once at startup across multiple fair-price requests."""
    import ml.explainability.explain as explain_mod

    call_count = 0
    original_build = app_main.build_explainer

    def counted_build_explainer(model, background_matrix):
        nonlocal call_count
        call_count += 1
        return original_build(model, background_matrix)

    monkeypatch.setattr(app_main, "build_explainer", counted_build_explainer)
    monkeypatch.setattr(explain_mod, "build_explainer", counted_build_explainer)

    _, payload = sample_test_parcel_payload
    with TestClient(app_main.create_app()) as local_client:
        for mult in (0.9, 1.0, 1.15):
            res = local_client.post(
                "/api/v1/valuation/fair-price",
                json={**payload, "asking_price_per_sqft": 7000.0 * mult},
            )
            assert res.status_code == 200

    assert call_count == 1
