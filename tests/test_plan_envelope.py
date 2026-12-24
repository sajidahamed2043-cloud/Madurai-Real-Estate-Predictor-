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


def test_east_road_axis_swap() -> None:
    """Restored from b67d0bf: east road swaps front/rear onto X axis and left/right onto Y axis."""
    cfg = load_plan_rules_config()
    res = compute_plan_envelope(
        plot_width_ft=Decimal("50"),
        plot_depth_ft=Decimal("30"),
        road_side="east",
        road_width_ft=Decimal("24"),
        floors=1,
        area_type="other",
        building_height_m=Decimal("3.5"),
        dwellings=1,
        user_front_setback_ft=Decimal("10"),
        user_rear_setback_ft=Decimal("5"),
        user_left_setback_ft=Decimal("3"),
        user_right_setback_ft=Decimal("3"),
        rules=cfg,
    )
    assert res["feasible"] is True
    assert res["buildable_width_ft"] == "35.00"
    assert res["buildable_depth_ft"] == "24.00"
    assert res["footprint_source"] == "entered_by_you"


def test_config_rejects_negative_values_and_unknown_keys() -> None:
    """Restored from b67d0bf, adapted to conditional table schema."""
    import pytest
    from pydantic import ValidationError
    from backend.plan_envelope.config import FrontSetbackRow, ScalarRule

    with pytest.raises(ValidationError):
        ScalarRule(
            value=Decimal("2.0"),
            page=32,
            table="35(1)(a)",
            document_date="2019-02-04",
            verified=False,
            bogus_key=True,
        )
    with pytest.raises(ValidationError):
        FrontSetbackRow(
            area_type="other",
            min_road_width_m=Decimal("3.0"),
            setback_m=Decimal("1.5"),
            page=32,
            table="35(1)(a)",
            document_date="2019-02-04",
            verified=False,
            extra_unknown="nope",
        )
    with pytest.raises(ValueError):
        compute_plan_envelope(
            plot_width_ft=Decimal("-40"),
            plot_depth_ft=Decimal("60"),
            road_side="south",
            road_width_ft=Decimal("30"),
            floors=1,
            rules=load_plan_rules_config(),
        )


def test_uncovered_rule_never_treated_as_zero() -> None:
    """Restored from b67d0bf: an uncovered rule returns None setbacks & not feasible (never 0)."""
    cfg = load_plan_rules_config()
    res = compute_plan_envelope(
        plot_width_ft=Decimal("40"),
        plot_depth_ft=Decimal("60"),
        road_side="south",
        road_width_ft=Decimal("30"),
        floors=2,
        area_type="ews",
        building_height_m=Decimal("10.0"),  # exceeds EWS 9.0 m max (p.32 Row B)
        dwellings=1,
        rules=cfg,
    )
    assert res["rule_covered"] is False
    assert res["feasible"] is False
    assert res["buildable_footprint_sqft"] is None
    assert res["missing_setbacks"] == ["front", "rear", "left", "right"]
    for side in ("front", "rear", "left", "right"):
        assert res["setbacks"][side]["value_m"] is None
        assert res["setbacks"][side]["source"] == "rule_not_covered"


def _ft_for_exact_m(m_str: str) -> Decimal:
    """Convert exact metre string to feet using exact 0.3048 factor."""
    return Decimal(m_str) / Decimal("0.3048")


def test_boundary_height_7_0_and_7_01_m_table_35_1_a() -> None:
    """PDF p.33 Rule 35(1)(a) Row E(ii): <=7.0m (SSB 1m, RSB Nil) vs >7.0m..12.0m (SSB 1.5m, RSB 1.5m) for width >9m."""
    cfg = load_plan_rules_config()
    at_7 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("10.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("10.0"),
        floors=2,
        area_type="other",
        building_height_m=Decimal("7.0"),
        dwellings=1,
        rules=cfg,
    )
    assert at_7["rule_covered"] is True
    assert at_7["setbacks"]["left"]["value_m"] == "1.00"
    assert at_7["setbacks"]["right"]["value_m"] == "1.00"
    assert at_7["setbacks"]["rear"]["value_m"] == "0.00"

    above_7 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("10.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("10.0"),
        floors=3,
        area_type="other",
        building_height_m=Decimal("7.01"),
        dwellings=1,
        rules=cfg,
    )
    assert above_7["rule_covered"] is True
    assert above_7["setbacks"]["left"]["value_m"] == "1.50"
    assert above_7["setbacks"]["right"]["value_m"] == "1.50"
    assert above_7["setbacks"]["rear"]["value_m"] == "1.50"


def test_boundary_height_9_0_and_9_01_m_ews_table_35_1_a() -> None:
    """PDF p.32 Rule 35(1)(a) Row B (EWS): max height 9.0 m -> 9.0 covered, 9.01 not covered."""
    cfg = load_plan_rules_config()
    at_9 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("8.0"),
        plot_depth_ft=_ft_for_exact_m("12.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("3.0"),
        floors=2,
        area_type="ews",
        building_height_m=Decimal("9.0"),
        dwellings=1,
        rules=cfg,
    )
    assert at_9["rule_covered"] is True
    assert at_9["setbacks"]["front"]["value_m"] == "1.00"

    above_9 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("8.0"),
        plot_depth_ft=_ft_for_exact_m("12.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("3.0"),
        floors=3,
        area_type="ews",
        building_height_m=Decimal("9.01"),
        dwellings=1,
        rules=cfg,
    )
    assert above_9["rule_covered"] is False
    assert "rule not covered" in above_9["message"].lower()


def test_boundary_height_12_0_and_12_01_m_table_35_1_a_and_b() -> None:
    """PDF p.32-34: 35(1)(a) max 12.0m (12.01 not covered); 35(1)(b) 12.0m->1.5m vs 12.01m->2.5m."""
    cfg = load_plan_rules_config()
    a_at_12 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("10.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("10.0"),
        floors=3,
        area_type="other",
        building_height_m=Decimal("12.0"),
        dwellings=4,
        rules=cfg,
    )
    assert a_at_12["rule_covered"] is True
    assert a_at_12["setbacks"]["rear"]["value_m"] == "1.50"

    a_above_12 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("10.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("10.0"),
        floors=4,
        area_type="other",
        building_height_m=Decimal("12.01"),
        dwellings=4,
        rules=cfg,
    )
    assert a_above_12["rule_covered"] is False

    b_at_12 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("20.0"),
        plot_depth_ft=_ft_for_exact_m("25.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("12.0"),
        floors=4,
        area_type="other",
        building_height_m=Decimal("12.0"),
        dwellings=20,
        rules=cfg,
    )
    assert b_at_12["rule_covered"] is True
    assert b_at_12["setbacks"]["left"]["value_m"] == "1.50"

    b_above_12 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("20.0"),
        plot_depth_ft=_ft_for_exact_m("25.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("12.0"),
        floors=4,
        area_type="other",
        building_height_m=Decimal("12.01"),
        dwellings=20,
        rules=cfg,
    )
    assert b_above_12["rule_covered"] is True
    assert b_above_12["setbacks"]["left"]["value_m"] == "2.50"


def test_boundary_height_18_30_and_18_31_m_table_35_1_b() -> None:
    """PDF p.33-34 Rule 35(1)(b): <=18.30m -> SSB/RSB 3.0m; 18.31m -> rule not covered."""
    cfg = load_plan_rules_config()
    at_1830 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("20.0"),
        plot_depth_ft=_ft_for_exact_m("25.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("12.0"),
        floors=5,
        area_type="other",
        building_height_m=Decimal("18.30"),
        dwellings=20,
        rules=cfg,
    )
    assert at_1830["rule_covered"] is True
    assert at_1830["setbacks"]["left"]["value_m"] == "3.00"
    assert at_1830["setbacks"]["rear"]["value_m"] == "3.00"

    above_1830 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("20.0"),
        plot_depth_ft=_ft_for_exact_m("25.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("12.0"),
        floors=6,
        area_type="other",
        building_height_m=Decimal("18.31"),
        dwellings=20,
        rules=cfg,
    )
    assert above_1830["rule_covered"] is False


def test_boundary_plot_width_6_0_and_9_0_m_table_35_1_a() -> None:
    """PDF p.33 Rule 35(1)(a) Row E(ii) for 7m < h <= 12m: <=6m (1.0m one side), >6..9m (1.5m one side), >9m (1.5m both)."""
    cfg = load_plan_rules_config()
    # Use 6.0001 instead of dividing 6.0 if needed; verify exact 6.0 m & 9.0 m
    at_6 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("6.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("10.0"),
        floors=3,
        area_type="other",
        building_height_m=Decimal("10.0"),
        dwellings=1,
        rules=cfg,
    )
    assert at_6["sides_count"] == 1
    assert at_6["setbacks"]["left"]["value_m"] == "1.00"
    assert at_6["setbacks"]["right"]["value_m"] == "0.00"

    above_6 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("6.01"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("10.0"),
        floors=3,
        area_type="other",
        building_height_m=Decimal("10.0"),
        dwellings=1,
        rules=cfg,
    )
    assert above_6["sides_count"] == 1
    assert above_6["setbacks"]["left"]["value_m"] == "1.50"
    assert above_6["setbacks"]["right"]["value_m"] == "0.00"

    at_9 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("9.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("10.0"),
        floors=3,
        area_type="other",
        building_height_m=Decimal("10.0"),
        dwellings=1,
        rules=cfg,
    )
    assert at_9["sides_count"] == 1
    assert at_9["setbacks"]["left"]["value_m"] == "1.50"
    assert at_9["setbacks"]["right"]["value_m"] == "0.00"

    above_9 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("9.01"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("10.0"),
        floors=3,
        area_type="other",
        building_height_m=Decimal("10.0"),
        dwellings=1,
        rules=cfg,
    )
    assert above_9["sides_count"] == 2
    assert above_9["setbacks"]["left"]["value_m"] == "1.50"
    assert above_9["setbacks"]["right"]["value_m"] == "1.50"


def test_boundary_road_width_9_0_and_18_0_m_table_35_1_a() -> None:
    """PDF p.32 Rule 35(1)(a) Row E(i): <=9m (1.5m), >9..18m (3.0m), >18..30.5m (4.5m)."""
    cfg = load_plan_rules_config()
    at_9 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("12.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("9.0"),
        floors=2,
        area_type="other",
        building_height_m=Decimal("6.5"),
        dwellings=1,
        rules=cfg,
    )
    assert at_9["setbacks"]["front"]["value_m"] == "1.50"

    above_9 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("12.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("9.01"),
        floors=2,
        area_type="other",
        building_height_m=Decimal("6.5"),
        dwellings=1,
        rules=cfg,
    )
    assert above_9["setbacks"]["front"]["value_m"] == "3.00"

    at_18 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("12.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("18.0"),
        floors=2,
        area_type="other",
        building_height_m=Decimal("6.5"),
        dwellings=1,
        rules=cfg,
    )
    assert at_18["setbacks"]["front"]["value_m"] == "3.00"

    above_18 = compute_plan_envelope(
        plot_width_ft=_ft_for_exact_m("12.0"),
        plot_depth_ft=_ft_for_exact_m("18.0"),
        road_side="south",
        road_width_ft=_ft_for_exact_m("18.01"),
        floors=2,
        area_type="other",
        building_height_m=Decimal("6.5"),
        dwellings=1,
        rules=cfg,
    )
    assert above_18["setbacks"]["front"]["value_m"] == "4.50"


def test_user_typing_29_53_ft_vs_9_0_m_reports_side_of_limit() -> None:
    """29.53 ft * 0.3048 = 9.000744 m > 9.0 m -> triggers >9.0 m tier (FSB 3.0m, SSB both sides)."""
    cfg = load_plan_rules_config()
    res = compute_plan_envelope(
        plot_width_ft=Decimal("29.53"),
        plot_depth_ft=Decimal("50"),
        road_side="south",
        road_width_ft=Decimal("29.53"),
        floors=2,
        area_type="other",
        building_height_m=Decimal("6.5"),
        dwellings=1,
        rules=cfg,
    )
    assert res["road_width_m"] == "9.00"
    assert res["setbacks"]["front"]["value_m"] == "3.00"
    assert res["sides_count"] == 2

