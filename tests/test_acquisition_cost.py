"""Unit & API contract tests for config-driven acquisition cost calculation."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import create_app  # noqa: E402
from backend.acquisition_cost import (  # noqa: E402
    AcquisitionCostNotConfiguredError,
    calculate_acquisition_cost,
    load_acquisition_cost_config,
    parse_acquisition_cost_config,
)


@pytest.fixture(scope="module")
def api_client():
    with TestClient(create_app()) as client:
        yield client


def test_worked_example_50_lakh_gives_3_5_lakh_stamp_duty_and_1_lakh_registration() -> None:
    res = calculate_acquisition_cost(
        price_per_sqft=5000,
        area_sqft=1000,
        guideline_value_per_sqft=4000,
        stamp_duty_pct=Decimal("7.0"),
        registration_fee_pct=Decimal("2.0"),
    )
    assert res["price_value"] == 5_000_000
    assert res["guideline_value"] == 4_000_000
    assert res["duty_base"] == 5_000_000
    assert res["duty_base_source"] == "price"
    assert res["stamp_duty_amount"] == 350_000
    assert res["registration_fee_amount"] == 100_000
    assert res["total_govt_charges"] == 450_000
    assert res["total_acquisition_cost"] == 5_450_000
    assert res["guideline_missing"] is False


def test_guideline_higher_than_price_uses_guideline_as_duty_base() -> None:
    res = calculate_acquisition_cost(
        price_per_sqft=4000,
        area_sqft=1000,
        guideline_value_per_sqft=6000,
        stamp_duty_pct=Decimal("7.0"),
        registration_fee_pct=Decimal("2.0"),
    )
    assert res["price_value"] == 4_000_000
    assert res["guideline_value"] == 6_000_000
    assert res["duty_base"] == 6_000_000
    assert res["duty_base_source"] == "guideline"
    assert res["stamp_duty_amount"] == 420_000
    assert res["registration_fee_amount"] == 120_000
    assert res["total_govt_charges"] == 540_000
    # Buyer pays transaction price (40L) + charges computed on guideline (5.4L)
    assert res["total_acquisition_cost"] == 4_540_000
    assert res["guideline_missing"] is False


def test_missing_guideline_computes_on_price_and_sets_flag() -> None:
    res = calculate_acquisition_cost(
        price_per_sqft=5000,
        area_sqft=1000,
        guideline_value_per_sqft=None,
        stamp_duty_pct=Decimal("7.0"),
        registration_fee_pct=Decimal("2.0"),
    )
    assert res["guideline_value"] is None
    assert res["duty_base"] == 5_000_000
    assert res["duty_base_source"] == "price"
    assert res["guideline_missing"] is True
    assert res["total_acquisition_cost"] == 5_450_000


def test_decimal_exactness_avoids_float_drift() -> None:
    # 0.1 + 0.2 style awkward decimal boundary where float rounding drifts:
    # 100.005 * 10 = 1000.05 -> ROUND_HALF_UP = 1000? Wait: 1000.05 * 0.01 = 10.0005
    # Test exact half-rupee case: 100.5 * 1 = 100.5 -> ROUND_HALF_UP = 101 (float banker's rounding gives 100!)
    res = calculate_acquisition_cost(
        price_per_sqft="100.5",
        area_sqft="1",
        stamp_duty_pct="7.0",
        registration_fee_pct="2.0",
    )
    assert res["price_value"] == 101
    # 101 * 7 / 100 = 7.07 -> 7; 101 * 2 / 100 = 2.02 -> 2
    assert res["stamp_duty_amount"] == 7
    assert res["registration_fee_amount"] == 2
    assert res["total_govt_charges"] == 9
    assert res["total_acquisition_cost"] == 110

    # Exact float-representation trap: 2.675 * 100 = 267.5 (in binary float 2.675 is 2.6749999999...)
    res_trap = calculate_acquisition_cost(
        price_per_sqft="2.675",
        area_sqft="100",
        stamp_duty_pct="10",
        registration_fee_pct="2",
    )
    assert res_trap["price_value"] == 268
    assert res_trap["stamp_duty_amount"] == 27
    assert res_trap["registration_fee_amount"] == 5
    assert res_trap["total_govt_charges"] == 32
    assert res_trap["total_acquisition_cost"] == 300


def test_config_loader_rejects_missing_and_non_numeric_rates(tmp_path: Path) -> None:
    empty_cfg = tmp_path / "empty.yaml"
    empty_cfg.write_text("valuation:\n  fair_price_tolerance_pct: 10\n", encoding="utf-8")
    with pytest.raises(AcquisitionCostNotConfiguredError):
        load_acquisition_cost_config(empty_cfg)

    with pytest.raises(ValueError, match="stamp_duty_pct"):
        parse_acquisition_cost_config(
            {"acquisition_costs": {"registration_fee_pct": 2.0}},
            source_label="test",
        )

    with pytest.raises(ValueError, match="numeric"):
        parse_acquisition_cost_config(
            {"acquisition_costs": {"stamp_duty_pct": "seven", "registration_fee_pct": 2.0}},
            source_label="test",
        )

    with pytest.raises(ValueError, match="numeric"):
        parse_acquisition_cost_config(
            {"acquisition_costs": {"stamp_duty_pct": True, "registration_fee_pct": 2.0}},
            source_label="test",
        )


def test_endpoint_uses_config_only_and_handles_absent_config(
    tmp_path: Path,
) -> None:
    missing_cfg = tmp_path / "missing.yaml"
    missing_cfg.write_text("model:\n  variant: no_locality\n", encoding="utf-8")

    custom_cfg = tmp_path / "custom.yaml"
    custom_cfg.write_text(
        """
acquisition_costs:
  stamp_duty_pct: 5.0
  registration_fee_pct: 4.0
  verified: true
  as_of: "2026-12-20"
  source_url: "https://tnreginet.gov.in/portal/"
  note: "Test confirmed config"
""".strip(),
        encoding="utf-8",
    )

    app = create_app()
    with TestClient(app) as client:
        # 1. Absent section -> configured=False, no numbers returned
        app.state.acquisition_cost_config_path = missing_cfg
        r_missing = client.post(
            "/api/v1/valuation/acquisition-cost",
            json={"price_per_sqft": 5000, "area_sqft": 1000},
        )
        assert r_missing.status_code == 200
        body_missing = r_missing.json()
        assert body_missing["configured"] is False
        assert body_missing["message"] == "Rates not configured."
        assert body_missing["stamp_duty_amount"] is None
        assert body_missing["total_acquisition_cost"] is None
        assert body_missing["provenance"]["verified"] is False

        # 2. Custom config -> output reflects ONLY custom config rates & verified=true
        app.state.acquisition_cost_config_path = custom_cfg
        r_custom = client.post(
            "/api/v1/valuation/acquisition-cost",
            json={"price_per_sqft": 5000, "area_sqft": 1000},
        )
        assert r_custom.status_code == 200
        body_custom = r_custom.json()
        assert body_custom["configured"] is True
        assert body_custom["stamp_duty_pct"] == 5.0
        assert body_custom["registration_fee_pct"] == 4.0
        assert body_custom["stamp_duty_amount"] == 250_000
        assert body_custom["registration_fee_amount"] == 200_000
        assert body_custom["total_acquisition_cost"] == 5_450_000
        assert body_custom["rates_verified"] is True
        assert body_custom["provenance"]["verified"] is True
        assert body_custom["provenance"]["source_is_official"] is True
        assert body_custom["provenance"]["source_kind"] == "official"
        assert body_custom["provenance"]["as_of"] == "2026-12-20"


def test_endpoint_default_config_and_provenance_contract(api_client: TestClient) -> None:
    res = api_client.post(
        "/api/v1/valuation/acquisition-cost",
        json={"price_per_sqft": 5000, "area_sqft": 1000},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["configured"] is True
    assert body["stamp_duty_pct"] == 7.0
    assert body["registration_fee_pct"] == 2.0
    assert body["stamp_duty_amount"] == 350_000
    assert body["registration_fee_amount"] == 100_000
    assert body["total_govt_charges"] == 450_000
    assert body["total_acquisition_cost"] == 5_450_000
    assert body["guideline_missing"] is True
    assert body["guideline_missing_note"]
    assert body["rates_verified"] is False
    assert body["rates_as_of"] == "2026-12-19"
    assert body["rates_source_url"] == "https://tnreginet.gov.in"
    assert len(body["scope_notes"]) >= 4

    prov = body["provenance"]
    assert prov["origin"] == "unverified"
    assert prov["source_kind"] == "official"
    assert prov["source_is_official"] is True
    assert prov["verified"] is False
    assert prov["is_sample"] is False
    assert prov["as_of"] == "2026-12-19"


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"price_per_sqft": 0, "area_sqft": 1000},
        {"price_per_sqft": -500, "area_sqft": 1000},
        {"price_per_sqft": 2_000_000, "area_sqft": 1000},
        {"price_per_sqft": 5000, "area_sqft": 0},
        {"price_per_sqft": 5000, "area_sqft": 20_000_000},
        {"price_per_sqft": 5000, "area_sqft": 1000, "guideline_value_per_sqft": -1},
        {"price_per_sqft": 5000, "area_sqft": 1000, "unexpected": 1},
    ],
)
def test_endpoint_validation_rejects_invalid_inputs_with_422(
    api_client: TestClient, bad_payload: dict
) -> None:
    res = api_client.post("/api/v1/valuation/acquisition-cost", json=bad_payload)
    assert res.status_code == 422
