"""Unit, config-invariant, and API regression tests for What-If v2 scenario overlay."""

from __future__ import annotations

import copy
import sys
from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
for path in (ROOT_DIR, BACKEND_DIR):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

import app.main as app_main  # noqa: E402
from backend.simulator_v2 import (  # noqa: E402
    NO_PROJECTS_NOTE,
    SCENARIO_DISCLAIMERS,
    compute_decay_factor,
    compute_scenarios,
    load_simulator_v2_config,
    parse_simulator_v2_config,
)
from backend.simulator_v2.scenarios import resolve_stage_and_confidence  # noqa: E402


@pytest.mark.parametrize(
    ("shape", "dist", "radius", "expected"),
    [
        ("linear", 0.0, 4.0, 1.0),
        ("linear", 2.0, 4.0, 0.5),
        ("linear", 4.0, 4.0, 0.0),
        ("linear", 6.0, 4.0, 0.0),
        ("exponential", 0.0, 4.0, 1.0),
        ("exponential", 4.0, 4.0, 0.0),
        ("exponential", 5.5, 4.0, 0.0),
    ],
)
def test_decay_shape_math_edges(shape: str, dist: float, radius: float, expected: float) -> None:
    assert compute_decay_factor(dist, radius, shape) == pytest.approx(expected, abs=1e-6)


def test_exponential_decay_mid_is_strictly_convex_below_linear() -> None:
    lin_mid = compute_decay_factor(2.0, 4.0, "linear")
    exp_mid = compute_decay_factor(2.0, 4.0, "exponential", exp_decay_rate=2.0)
    assert 0.0 < exp_mid < lin_mid < 1.0


def test_config_invariants_and_rejection_of_broken_ordering() -> None:
    cfg = load_simulator_v2_config()
    # Status ordering: announced < tendered < under_construction < completed
    sc = cfg.status_confidence
    assert sc["announced"] < sc["tendered"] < sc["under_construction"] < sc["completed"]
    assert sc["on_hold"] == 0.0 and sc["cancelled"] == 0.0

    # Every configured project type satisfies 0 <= low <= base <= high and has required source_note
    for key, tcfg in cfg.project_types.items():
        assert 0.0 <= tcfg.uplift_low_pct <= tcfg.uplift_base_pct <= tcfg.uplift_high_pct, key
        assert tcfg.decay_radius_km > 0.0
        assert "not empirically calibrated" in tcfg.source_note.lower()

    # Config validation MUST fail if low > base for any type
    raw = yaml.safe_load((ROOT_DIR / "config.yaml").read_text(encoding="utf-8"))
    broken = copy.deepcopy(raw)
    broken["simulator_v2"]["project_types"]["road"]["uplift_pct"] = {
        "low": 6.0,
        "base": 2.5,
        "high": 5.0,
    }
    with pytest.raises(ValueError, match="Invariant violated"):
        parse_simulator_v2_config(broken)


@pytest.mark.parametrize(
    ("raw_stage", "expected_stage", "expected_positive"),
    [
        ("proposed", "announced", True),
        ("approved", "tendered", True),
        ("announced", "announced", True),
        ("tendered", "tendered", True),
        ("under_construction", "under_construction", True),
        ("completed", "completed", True),
        ("on_hold", "on_hold", False),
        ("cancelled", "cancelled", False),
        ("unknown_stage", "unknown_stage", False),
    ],
)
def test_legacy_stage_mapping_and_confidence(
    raw_stage: str, expected_stage: str, expected_positive: bool
) -> None:
    cfg = load_simulator_v2_config()
    stage, conf = resolve_stage_and_confidence(raw_stage, cfg)
    assert stage == expected_stage
    assert (conf > 0.0) is expected_positive


def test_multiplicative_combination_and_total_cap() -> None:
    cfg = load_simulator_v2_config()
    # Two completed metro projects at 0.5 km -> combined < sum, multiplicative = 1 - (1-u1)*(1-u2)
    two_projects = [
        {"name": "P1", "project_type": "metro_or_rail", "status": "completed", "distance_km": 0.5},
        {"name": "P2", "project_type": "it_park", "status": "completed", "distance_km": 0.5},
    ]
    res = compute_scenarios(10000.0, two_projects, config=cfg, area_sqft=1000.0)
    assert res["available"] is True
    base = res["scenarios"]["base"]
    u1 = base["contributions"][0]["uplift_pct"] / 100.0
    u2 = base["contributions"][1]["uplift_pct"] / 100.0
    expected_comb = (1.0 - (1.0 - u1) * (1.0 - u2)) * 100.0
    assert base["combined_uplift_pct"] == pytest.approx(expected_comb, abs=0.05)
    assert base["cap_applied"] is False
    assert base["projected_total"] == pytest.approx(base["projected_price_per_sqft"] * 1000.0, abs=0.01)

    # Many high-uplift completed projects near centroid -> hits 25% cap
    many_projects = [
        {"name": f"M{i}", "project_type": "metro_or_rail", "status": "completed", "distance_km": 0.1}
        for i in range(8)
    ]
    capped = compute_scenarios(10000.0, many_projects, config=cfg)
    high = capped["scenarios"]["high"]
    assert high["cap_applied"] is True
    assert high["combined_uplift_pct"] == pytest.approx(cfg.total_uplift_cap_pct, abs=1e-6)
    assert high["uncapped_uplift_pct"] > cfg.total_uplift_cap_pct
    assert high["projected_price_per_sqft"] == pytest.approx(12500.0, abs=0.01)


def test_distance_clamp_and_unknown_type_fallback() -> None:
    cfg = load_simulator_v2_config()
    res = compute_scenarios(
        8000.0,
        [{"name": "Spaceport", "project_type": "hyperloop_unknown", "status": "completed", "distance_km": 0.0}],
        config=cfg,
    )
    contrib = res["scenarios"]["base"]["contributions"][0]
    assert contrib["distance_km"] == 0.0
    assert contrib["effective_distance_km"] == cfg.min_distance_km
    assert contrib["resolved_type"] == "generic"
    assert contrib["fallback_used"] is True
    assert res["assumptions_used"][0]["fallback_used"] is True


def test_no_projects_returns_available_false_and_null_scenarios() -> None:
    res = compute_scenarios(9000.0, [], area_sqft=1200.0)
    assert res["available"] is False
    assert res["note"] == NO_PROJECTS_NOTE
    assert res["scenarios"] is None
    assert res["project_count"] == 0
    assert res["baseline_price_per_sqft"] == 9000.0
    assert res["disclaimers"] == list(SCENARIO_DISCLAIMERS)


@pytest.fixture(scope="module")
def api_client():
    with TestClient(app_main.app) as client:
        yield client


def test_scenarios_endpoint_matches_ml_baseline_and_old_endpoint_unchanged(
    api_client: TestClient,
) -> None:
    # Old v1 endpoint remains backward compatible
    v1_res = api_client.post(
        "/api/v1/simulation/infra-uplift",
        json={
            "locality_id": 1,
            "project_type": "metro_or_rail",
            "status": "approved",
            "distance_km": 1.0,
        },
    )
    assert v1_res.status_code == 200
    v1_baseline = v1_res.json()["baseline_mean_price"]

    # New v2 endpoint baseline equals exact unchanged ML baseline
    v2_res = api_client.post(
        "/api/v1/simulation/scenarios",
        json={"locality_id": 1, "area_sqft": 1500.0},
    )
    assert v2_res.status_code == 200
    body = v2_res.json()
    assert body["baseline_price_per_sqft"] == pytest.approx(round(v1_baseline, 2), abs=0.01)
    assert body["available"] is True
    assert body["project_count"] > 0
    assert body["disclaimers"] == list(SCENARIO_DISCLAIMERS)
    assert (
        body["scenarios"]["low"]["combined_uplift_pct"]
        <= body["scenarios"]["base"]["combined_uplift_pct"]
        <= body["scenarios"]["high"]["combined_uplift_pct"]
    )
    # No forecast or causal claims in disclaimers or assumptions
    for d in body["disclaimers"]:
        assert "not forecasts" in d.lower() or "forecast" not in d.lower()

    # Unknown locality -> 422
    bad = api_client.post("/api/v1/simulation/scenarios", json={"locality_id": 9999})
    assert bad.status_code == 422
