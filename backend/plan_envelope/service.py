"""Pure Decimal buildable-envelope calculation for rectangular plots."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal, Optional

from .config import PlanRuleEntry, PlanRulesConfig

DISCLAIMER_TEXT = (
    "Preliminary check, not an approval. Rules change often; confirm with the local planning authority."
)

RoadSide = Literal["north", "south", "east", "west"]


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _resolve_setback(
    rule: PlanRuleEntry,
    user_value: Optional[Decimal],
) -> tuple[Optional[Decimal], str, str]:
    """Resolve one setback value without ever assuming zero.

    Returns ``(value_or_none, source_kind, label)``.
    """
    if user_value is not None:
        return (user_value, "entered_by_you", "entered by you")
    if rule.value is not None:
        src = "official_rule" if rule.verified else "unverified_rule"
        return (rule.value, src, rule.rule_ref)
    return (None, "rule_not_configured", "rule not configured")


def compute_plan_envelope(
    *,
    plot_width_ft: Decimal,
    plot_depth_ft: Decimal,
    road_side: RoadSide,
    road_width_ft: Decimal,
    floors: int,
    rules: PlanRulesConfig,
    user_front_setback_ft: Optional[Decimal] = None,
    user_rear_setback_ft: Optional[Decimal] = None,
    user_left_setback_ft: Optional[Decimal] = None,
    user_right_setback_ft: Optional[Decimal] = None,
) -> dict[str, Any]:
    """Compute rectangular buildable footprint and area metrics using Decimal."""
    if plot_width_ft <= 0 or plot_depth_ft <= 0:
        raise ValueError("Plot width and depth must both be greater than 0.")
    if road_width_ft <= 0:
        raise ValueError("Road width must be greater than 0.")
    if floors < 1:
        raise ValueError("Floors must be at least 1.")
    for name, val in (
        ("front", user_front_setback_ft),
        ("rear", user_rear_setback_ft),
        ("left", user_left_setback_ft),
        ("right", user_right_setback_ft),
    ):
        if val is not None and val < 0:
            raise ValueError(f"User-entered {name} setback cannot be negative.")

    front_val, front_src, front_lbl = _resolve_setback(rules.front_setback_ft, user_front_setback_ft)
    rear_val, rear_src, rear_lbl = _resolve_setback(rules.rear_setback_ft, user_rear_setback_ft)
    left_val, left_src, left_lbl = _resolve_setback(rules.side_setback_ft, user_left_setback_ft)
    right_val, right_src, right_lbl = _resolve_setback(rules.side_setback_ft, user_right_setback_ft)

    plot_area_sqft = _q2(plot_width_ft * plot_depth_ft)

    setbacks = {
        "front": {
            "value_ft": str(_q2(front_val)) if front_val is not None else None,
            "source": front_src,
            "label": front_lbl,
            "verified": bool(rules.front_setback_ft.verified) if front_src == "official_rule" else False,
        },
        "rear": {
            "value_ft": str(_q2(rear_val)) if rear_val is not None else None,
            "source": rear_src,
            "label": rear_lbl,
            "verified": bool(rules.rear_setback_ft.verified) if rear_src == "official_rule" else False,
        },
        "left": {
            "value_ft": str(_q2(left_val)) if left_val is not None else None,
            "source": left_src,
            "label": left_lbl,
            "verified": bool(rules.side_setback_ft.verified) if left_src == "official_rule" else False,
        },
        "right": {
            "value_ft": str(_q2(right_val)) if right_val is not None else None,
            "source": right_src,
            "label": right_lbl,
            "verified": bool(rules.side_setback_ft.verified) if right_src == "official_rule" else False,
        },
    }

    missing_setbacks = [
        k for k in ("front", "rear", "left", "right") if setbacks[k]["value_ft"] is None
    ]

    buildable_width_ft: Optional[Decimal] = None
    buildable_depth_ft: Optional[Decimal] = None
    buildable_footprint_sqft: Optional[Decimal] = None
    footprint_source = "rule_not_configured"
    feasible = False
    message = ""

    if missing_setbacks:
        message = (
            "Rule not configured for: "
            + ", ".join(missing_setbacks)
            + " setback(s). Enter those setbacks manually to compute the buildable envelope."
        )
    else:
        assert front_val is not None and rear_val is not None and left_val is not None and right_val is not None
        # Horizontal vs vertical axis depends on which edge has the road
        if road_side in ("north", "south"):
            bw = plot_width_ft - left_val - right_val
            bd = plot_depth_ft - front_val - rear_val
        else:
            bw = plot_width_ft - front_val - rear_val
            bd = plot_depth_ft - left_val - right_val

        if bw <= 0 or bd <= 0:
            feasible = False
            problems = []
            if bw <= 0:
                problems.append(f"remaining width is {bw:.2f} ft (plot width {plot_width_ft:.2f} ft)")
            if bd <= 0:
                problems.append(f"remaining depth is {bd:.2f} ft (plot depth {plot_depth_ft:.2f} ft)")
            message = (
                "Setbacks are larger than or equal to the plot: "
                + "; ".join(problems)
                + ". Reduce the entered setbacks or check plot dimensions."
            )
        else:
            feasible = True
            buildable_width_ft = _q2(bw)
            buildable_depth_ft = _q2(bd)
            raw_fp = bw * bd
            if rules.max_coverage_pct.value is not None:
                coverage_cap = plot_area_sqft * (rules.max_coverage_pct.value / Decimal("100"))
                buildable_footprint_sqft = _q2(min(raw_fp, coverage_cap))
            else:
                buildable_footprint_sqft = _q2(raw_fp)
            all_entered = all(setbacks[k]["source"] == "entered_by_you" for k in ("front", "rear", "left", "right"))
            footprint_source = "entered_by_you" if all_entered else "mixed"

    floor_area_limit_sqft: Optional[Decimal] = None
    floor_area_source = "rule_not_configured"
    if rules.max_fsi.value is not None:
        floor_area_limit_sqft = _q2(plot_area_sqft * rules.max_fsi.value)
        floor_area_source = "official_rule" if rules.max_fsi.verified else "unverified_rule"

    projected_floor_area_sqft: Optional[Decimal] = None
    if buildable_footprint_sqft is not None:
        projected_floor_area_sqft = _q2(buildable_footprint_sqft * Decimal(floors))

    return {
        "disclaimer": DISCLAIMER_TEXT,
        "rectangular_only_note": "Rectangular plots only.",
        "north_note": "North is not assumed — road edge is labelled explicitly.",
        "jurisdiction": rules.jurisdiction,
        "rules_verified": rules.verified,
        "road_side": road_side,
        "road_width_ft": str(_q2(road_width_ft)),
        "floors": floors,
        "plot_width_ft": str(_q2(plot_width_ft)),
        "plot_depth_ft": str(_q2(plot_depth_ft)),
        "plot_area_sqft": str(plot_area_sqft),
        "setbacks": setbacks,
        "missing_setbacks": missing_setbacks,
        "feasible": feasible,
        "message": message,
        "buildable_width_ft": str(buildable_width_ft) if buildable_width_ft is not None else None,
        "buildable_depth_ft": str(buildable_depth_ft) if buildable_depth_ft is not None else None,
        "buildable_footprint_sqft": (
            str(buildable_footprint_sqft) if buildable_footprint_sqft is not None else None
        ),
        "footprint_source": footprint_source,
        "projected_floor_area_sqft": (
            str(projected_floor_area_sqft) if projected_floor_area_sqft is not None else None
        ),
        "floor_area_limit_sqft": (
            str(floor_area_limit_sqft) if floor_area_limit_sqft is not None else None
        ),
        "floor_area_source": floor_area_source,
        "max_fsi": str(rules.max_fsi.value) if rules.max_fsi.value is not None else None,
        "max_coverage_pct": (
            str(rules.max_coverage_pct.value) if rules.max_coverage_pct.value is not None else None
        ),
        "max_height_ft": (
            str(rules.max_height_ft.value) if rules.max_height_ft.value is not None else None
        ),
    }
