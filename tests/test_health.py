"""Integration tests for the /api/health status endpoint."""

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

# Ensure backend directory is importable when running pytest from project root
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


@pytest.fixture(scope="module")
def live_client():
    """Start FastAPI with ASGI lifespan active so startup artifacts are loaded honestly."""
    with TestClient(app) as c:
        yield c


def test_health_endpoint_returns_200(live_client: TestClient) -> None:
    """Verify GET /api/health returns HTTP 200 and reports database connectivity."""
    response = live_client.get("/api/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["db_connected"] is True
    assert payload["db_backend"] in ("sqlite", "postgresql")


def test_health_endpoint_ok_with_loaded_model_and_status_fields(live_client: TestClient) -> None:
    """(c) On a lifespan-started app with both DB and model healthy, status is ok."""
    response = live_client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["db_connected"] is True
    assert payload["model_loaded"] is True
    assert isinstance(payload["model_variant"], str) and len(payload["model_variant"]) > 0
    assert payload["training_data_origin"] == "synthetic"
    assert isinstance(payload["server_time"], str) and payload["server_time"].endswith("Z")


def test_health_endpoint_degraded_when_model_not_loaded(live_client: TestClient) -> None:
    """(a) On a lifespan-started app, missing model in app.state reports status='degraded'."""
    original_model = getattr(app.state, "model", None)
    app.state.model = None
    try:
        response = live_client.get("/api/health")
    finally:
        app.state.model = original_model

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["db_connected"] is True
    assert payload["model_loaded"] is False


def test_health_endpoint_degraded_when_db_check_fails(live_client: TestClient) -> None:
    """(b) On a lifespan-started app, failing DB probe reports status='degraded'."""
    from sqlalchemy.exc import OperationalError
    from app.db.session import get_db

    class _FailingSession:
        def execute(self, *_args, **_kwargs):
            raise OperationalError("SELECT 1", {}, Exception("simulated db down"))

    def _override_failing_db():
        yield _FailingSession()

    app.dependency_overrides[get_db] = _override_failing_db
    try:
        response = live_client.get("/api/health")
    finally:
        app.dependency_overrides.pop(get_db, None)

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "degraded"
    assert payload["db_connected"] is False
    assert payload["model_loaded"] is True


def test_health_endpoint_exposes_no_paths_secrets_or_row_counts(live_client: TestClient) -> None:
    """Ensure GET /api/health never leaks file paths, secrets, database URLs, or row counts."""
    response = live_client.get("/api/health")

    assert response.status_code == 200
    payload = response.json()
    forbidden_keys = {
        "database_url",
        "db_path",
        "model_path",
        "model_dir",
        "admin_api_key",
        "secret",
        "row_count",
        "row_counts",
        "documents_count",
    }
    lower_keys = {k.lower() for k in payload.keys()}
    assert lower_keys.isdisjoint(forbidden_keys)

    serialized = str(payload)
    assert "dev.db" not in serialized
    assert "C:\\" not in serialized and "c:\\" not in serialized
    assert "/Users/" not in serialized
    assert "sqlite:///" not in serialized
