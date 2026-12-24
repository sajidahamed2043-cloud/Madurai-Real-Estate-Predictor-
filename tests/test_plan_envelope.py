"""Tests for Phase 13a preliminary rectangular buildable envelope (Decimal)."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest
from pydantic import ValidationError

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from backend.plan_envelope.config import (  # noqa: E402
    PlanRuleEntry,
    PlanRulesConfig,
    load_plan_rules_config,
)
from backend.plan_envelope.service import compute_plan_envelope  # noqa: E402


def _make_rules(
    *,
    front: str | None = None,
    rear: str | None = None,
    side: str | None = None,
    fsi: str | None = None,
    coverage: str | None = None,
) -> PlanRulesConfig:
    def _entry(v: str | None, ref: str) -> PlanRuleEntry:
        return PlanRuleEntry(
            value=Decimal(v) if v is not None else None,
            source_url="https://dtcp.tn.gov.in",
            rule_ref=ref,
            as_of="2026-12-24",
            verified=False,
        )

    return PlanRulesConfig(
        jurisdiction="Tamil Nadu (test)",
        portal_url="https://www.tn.gov.in",
        verified=False,
        front_setback_ft=_entry(front, "front"),
        rear_setback_ft=_entry(rear, "rear"),
        side_setback_ft=_entry(side, "side"),
        max_fsi=_entry(fsi, "fsi"),
        max_coverage_pct=_entry(coverage, "coverage"),
        max_height_ft=_entry(None, "height"),
    )


def test_repo_config_yaml_plan_rules_load_strictly_with_unverified_nulls() -> None:
    cfg = load_plan_rules_config()
    assert cfg.verified is False
    assert cfg.front_setback_ft.value is None
    assert cfg.max_fsi.value is None


def test_config_rejects_negative_value_and_extra_keys() -> None:
    with pytest.raises(ValidationError):
        PlanRuleEntry(value=Decimal("-1"), rule_ref="x", as_of="2026-12-24", verified=False)
    with pytest.raises(ValidationError):
        PlanRuleEntry(value=Decimal("1"), rule_ref="x", as_of="2026-12-24", verified=False, bogus=True)


def test_worked_plot_1_south_road_decimal_exact() -> None:
    """40 x 60 ft plot, south road, user setbacks 10 / 5 / 5 / 5 -> 30 x 45 = 1350 sq ft."""
    res = compute_plan_envelope(
        plot_width_ft=Decimal("40"),
        plot_depth_ft=Decimal("60"),
        road_side="south",
        road_width_ft=Decimal("30"),
        floors=2,
        rules=_make_rules(fsi="2.0"),
        user_front_setback_ft=Decimal("10"),
        user_rear_setback_ft=Decimal("5"),
        user_left_setback_ft=Decimal("5"),
        user_right_setback_ft=Decimal("5"),
    )
    assert res["feasible"] is True
    assert res["plot_area_sqft"] == "2400.00"
    assert res["buildable_width_ft"] == "30.00"
    assert res["buildable_depth_ft"] == "45.00"
    assert res["buildable_footprint_sqft"] == "1350.00"
    assert res["projected_floor_area_sqft"] == "2700.00"
    assert res["floor_area_limit_sqft"] == "4800.00"
    assert res["footprint_source"] == "entered_by_you"


def test_worked_plot_2_east_road_swaps_axes() -> None:
    """50 x 30 ft plot, east road, front 10, rear 5, left 3, right 3 -> 35 x 24 = 840 sq ft."""
    res = compute_plan_envelope(
        plot_width_ft=Decimal("50"),
        plot_depth_ft=Decimal("30"),
        road_side="east",
        road_width_ft=Decimal("24"),
        floors=1,
        rules=_make_rules(),
        user_front_setback_ft=Decimal("10"),
        user_rear_setback_ft=Decimal("5"),
        user_left_setback_ft=Decimal("3"),
        user_right_setback_ft=Decimal("3"),
    )
    assert res["feasible"] is True
    assert res["buildable_width_ft"] == "35.00"
    assert res["buildable_depth_ft"] == "24.00"
    assert res["buildable_footprint_sqft"] == "840.00"
    assert res["floor_area_limit_sqft"] is None
    assert res["floor_area_source"] == "rule_not_configured"


def test_null_rule_never_assumes_zero() -> None:
    res = compute_plan_envelope(
        plot_width_ft=Decimal("40"),
        plot_depth_ft=Decimal("60"),
        road_side="south",
        road_width_ft=Decimal("30"),
        floors=2,
        rules=_make_rules(),
    )
    assert res["feasible"] is False
    assert res["buildable_footprint_sqft"] is None
    assert res["missing_setbacks"] == ["front", "rear", "left", "right"]
    assert "rule not configured" in res["message"].lower()


def test_impossible_plot_setbacks_exceed_dimensions() -> None:
    res = compute_plan_envelope(
        plot_width_ft=Decimal("20"),
        plot_depth_ft=Decimal("25"),
        road_side="north",
        road_width_ft=Decimal("20"),
        floors=1,
        rules=_make_rules(),
        user_front_setback_ft=Decimal("15"),
        user_rear_setback_ft=Decimal("15"),
        user_left_setback_ft=Decimal("10"),
        user_right_setback_ft=Decimal("10"),
    )
    assert res["feasible"] is False
    assert res["buildable_footprint_sqft"] is None
    assert "larger than or equal to the plot" in res["message"].lower()
