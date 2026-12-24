"""Tests for TNCDBR 2019 Rule 35 conditional lookup tables & Decimal envelope."""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from backend.plan_envelope.config import load_plan_rules_config  # noqa: E402
from backend.plan_envelope.service import AMENDMENT_NOTE, compute_plan_envelope  # noqa: E402


def test_repo_config_loads_tncdbr_2019_tables_with_pdf_source() -> None:
    cfg = load_plan_rules_config()
    assert cfg.source_url == "https://onlineppa.tn.gov.in/sites/default/files/2023-12/TNCDBR-2019.pdf"
    assert cfg.document_date == "2019-02-04"
    assert cfg.verified is False
    assert cfg.table_35_1_a.fsi.value == Decimal("2.0")
    assert cfg.table_35_1_b.fsi.value == Decimal("2.0")
    assert cfg.table_35_1_a.fsi.page == 32
    assert cfg.table_35_1_b.fsi.page == 33


def test_table_35_1_a_worked_other_area_30ft_road_6_5m_height() -> None:
    """40 x 60 ft (12.19 x 18.29 m), other, 30 ft road (9.14 m), height 6.5 m -> FSB 3.0m, SSB 1.0m both, RSB 0m."""
    cfg = load_plan_rules_config()
    res = compute_plan_envelope(
        plot_width_ft=Decimal("40"),
        plot_depth_ft=Decimal("60"),
        road_side="south",
        road_width_ft=Decimal("30"),
        floors=2,
        area_type="other",
        building_height_m=Decimal("6.5"),
        dwellings=1,
        rules=cfg,
    )
    assert res["rule_covered"] is True
    assert res["table_id"] == "35(1)(a)"
    assert res["amendment_note"] == AMENDMENT_NOTE
    assert res["setbacks"]["front"]["value_m"] == "3.00"
    assert res["setbacks"]["left"]["value_m"] == "1.00"
    assert res["setbacks"]["right"]["value_m"] == "1.00"
    assert res["setbacks"]["rear"]["value_m"] == "0.00"
    assert res["max_fsi"] == "2.0"
    assert res["floor_area_limit_sqft"] == "4800.00"
    assert res["feasible"] is True


def test_table_35_1_a_boundary_exactly_7m_height_and_9m_width() -> None:
    """Exactly 7.0 m height & 9.0 m width (29.5276 ft) -> SSB 1.0 m on ONE side, RSB 0 m."""
    cfg = load_plan_rules_config()
    res = compute_plan_envelope(
        plot_width_ft=Decimal("29.52"),
        plot_depth_ft=Decimal("50"),
        road_side="south",
        road_width_ft=Decimal("29.52"),  # 9.00 m -> FSB 1.5 m
        floors=2,
        area_type="other",
        building_height_m=Decimal("7.0"),
        dwellings=4,
        rules=cfg,
    )
    assert res["rule_covered"] is True
    assert res["sides_count"] == 1
    assert res["setbacks"]["front"]["value_m"] == "1.50"
    assert res["setbacks"]["left"]["value_m"] == "1.00"
    assert res["setbacks"]["right"]["value_m"] == "0.00"
    assert res["setbacks"]["rear"]["value_m"] == "0.00"


def test_table_35_1_b_worked_20_dwellings_14m_height() -> None:
    """20 dwellings (>16), other area, 12m road (39.37 ft), 14m height -> FSB 3.0m, SSB/RSB 2.5m."""
    cfg = load_plan_rules_config()
    res = compute_plan_envelope(
        plot_width_ft=Decimal("60"),
        plot_depth_ft=Decimal("80"),
        road_side="south",
        road_width_ft=Decimal("39.37"),
        floors=4,
        area_type="other",
        building_height_m=Decimal("14.0"),
        dwellings=20,
        rules=cfg,
    )
    assert res["rule_covered"] is True
    assert res["table_id"] == "35(1)(b)"
    assert res["setbacks"]["front"]["value_m"] == "3.00"
    assert res["setbacks"]["left"]["value_m"] == "2.50"
    assert res["setbacks"]["right"]["value_m"] == "2.50"
    assert res["setbacks"]["rear"]["value_m"] == "2.50"
    assert res["feasible"] is True


def test_outside_table_high_rise_returns_rule_not_covered() -> None:
    """Height 20.0 m exceeds 18.30 m -> rule not covered."""
    cfg = load_plan_rules_config()
    res = compute_plan_envelope(
        plot_width_ft=Decimal("60"),
        plot_depth_ft=Decimal("80"),
        road_side="south",
        road_width_ft=Decimal("40"),
        floors=6,
        area_type="other",
        building_height_m=Decimal("20.0"),
        dwellings=10,
        rules=cfg,
    )
    assert res["rule_covered"] is False
    assert res["feasible"] is False
    assert "rule not covered" in res["message"].lower()


def test_impossible_plot_user_setbacks_exceed_dimensions() -> None:
    cfg = load_plan_rules_config()
    res = compute_plan_envelope(
        plot_width_ft=Decimal("20"),
        plot_depth_ft=Decimal("25"),
        road_side="north",
        road_width_ft=Decimal("30"),
        floors=1,
        area_type="other",
        building_height_m=Decimal("3.5"),
        dwellings=1,
        user_front_setback_ft=Decimal("15"),
        user_rear_setback_ft=Decimal("15"),
        user_left_setback_ft=Decimal("10"),
        user_right_setback_ft=Decimal("10"),
        rules=cfg,
    )
    assert res["feasible"] is False
    assert "larger than or equal to the plot" in res["message"].lower()
