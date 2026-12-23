"""Route-contract guard: every httpClient wrapper entry exists in FastAPI OpenAPI routes."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402

ROUTE_CONTRACT_PATH = ROOT_DIR / "frontend" / "src" / "api" / "routeContract.json"


def _normalize_path(path: str) -> str:
    """Replace path parameter names with `{}` so `{id}` matches `{document_id}`."""
    return re.sub(r"\{[^}]+\}", "{}", path.rstrip("/") or "/")


def test_httpclient_route_contract_matches_fastapi_openapi() -> None:
    """Every method + path in routeContract.json must exist in FastAPI OpenAPI."""
    contract: dict[str, dict[str, str]] = json.loads(
        ROUTE_CONTRACT_PATH.read_text(encoding="utf-8")
    )
    assert len(contract) >= 16, f"Expected all httpClient wrappers, got {len(contract)}"

    openapi = app.openapi()
    available: set[tuple[str, str]] = set()
    for path, methods in openapi.get("paths", {}).items():
        norm = _normalize_path(path)
        for method in methods:
            if method.lower() in {"get", "post", "put", "patch", "delete"}:
                available.add((method.upper(), norm))

    missing: list[str] = []
    for wrapper_name, spec in contract.items():
        method = str(spec["method"]).upper()
        norm_path = _normalize_path(str(spec["path"]))
        if (method, norm_path) not in available:
            missing.append(f"{wrapper_name}: {method} {spec['path']}")

    assert not missing, (
        "Frontend routeContract.json entries missing from FastAPI OpenAPI:\n  - "
        + "\n  - ".join(missing)
    )
