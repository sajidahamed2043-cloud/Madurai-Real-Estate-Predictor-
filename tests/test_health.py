"""Integration tests for the /api/health endpoint."""

import sys
from pathlib import Path

from fastapi.testclient import TestClient

# Ensure backend directory is importable when running pytest from project root
BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

client = TestClient(app)


def test_health_endpoint_returns_200() -> None:
    """Verify GET /api/health returns HTTP 200 and reports database connectivity."""
    response = client.get("/api/health")
    assert response.status_code == 200

    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["db_connected"] is True
    assert payload["db_backend"] in ("sqlite", "postgresql")
