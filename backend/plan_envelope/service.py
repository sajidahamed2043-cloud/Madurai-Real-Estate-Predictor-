"""Pure Decimal lookup & buildable-envelope calculation for TNCDBR 2019 Rule 35."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal, Optional

from .config import AreaType, PlanRulesConfig

DISCLAIMER_TEXT = (
    "Preliminary check, not an approval. Rules change often; confirm with the local planning authority."
)
AMENDMENT_NOTE = "Based on the 2019 text. Later amendments are not included."

FT_TO_M = Decimal("0.3048")  # Exact international foot
SQFT_PER_SQM = Decimal("1") / (FT_TO_M * FT_TO_M)

RoadSide = Literal["north", "south", "east", "west"]


def _q2(val: Decimal) -> Decimal:
    return val.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def ft_to_m(ft: Decimal) -> Decimal:
    return _q2(ft * FT_TO_M)


def m_to_ft(m: Decimal) -> Decimal:
    return _q2(m / FT_TO_M)


def _match_range(
    val: Decimal,
    min_val: Optional[Decimal],
    min_exclusive: bool,
    max_val: Optional[Decimal],
) -> bool:
    if min_val is not None:
        if min_exclusive and not (val > min_val):
            return False
        if not min_exclusive and not (val >= min_val):
            return False
    if max_val is not None and not (val <= max_val):
        return False
    return True


def _lookup_rule_35(
    *,
    area_type: AreaType,
    building_height_m: Decimal,
    plot_width_m: Decimal,
    road_width_m: Decimal,
    dwellings: int,
    rules: PlanRulesConfig,
) -> dict[str, Any]:
    """Look up conditional Rule 35(1)(a) or 35(1)(b) values strictly from the 2019 PDF tables."""
    if building_height_m > rules.table_35_1_b.max_height_m:
        return {"covered": False, "reason": "Height exceeds 18.30 m (non-high-rise limit). Rule not covered."}

    # Table 35(1)(a): <= 16 dwellings
    if dwellings <= rules.table_35_1_a.max_dwellings:
        t = rules.table_35_1_a
        limit_match = None
        for row in t.area_limits:
            if (
                row.area_type == area_type
                and _match_range(road_width_m, row.min_road_width_m, False, row.max_road_width_m)
                and building_height_m <= row.max_height_m
                and dwellings <= row.max_dwellings
            ):
                limit_match = row
                break
        if limit_match is None:
            return {
                "covered": False,
                "reason": (
                    f"Plot conditions (area={area_type}, height={building_height_m:.2f} m, "
                    f"road={road_width_m:.2f} m, dwellings={dwellings}) fall outside Rule 35(1)(a). "
                    "Rule not covered."
                ),
            }

        fsb_row = next(
            (
                r
                for r in t.front_setbacks
                if r.area_type == area_type
                and _match_range(road_width_m, r.min_road_width_m, r.min_exclusive, r.max_road_width_m)
            ),
            None,
        )
        ssb_row = next(
            (
                r
                for r in t.side_setbacks
                if r.area_type == area_type
                and _match_range(building_height_m, r.min_height_m, r.height_min_exclusive, r.max_height_m)
                and _match_range(plot_width_m, r.min_plot_width_m, r.width_min_exclusive, r.max_plot_width_m)
            ),
            None,
        )
        rsb_row = next(
            (
                r
                for r in t.rear_setbacks
                if r.area_type == area_type
                and _match_range(building_height_m, r.min_height_m, r.height_min_exclusive, r.max_height_m)
            ),
            None,
        )
        if not fsb_row or not ssb_row or not rsb_row:
            return {"covered": False, "reason": "Rule not covered for this combination of inputs."}

        left_m = ssb_row.setback_m if ssb_row.sides_count >= 1 else Decimal("0")
        right_m = ssb_row.setback_m if ssb_row.sides_count == 2 else Decimal("0")
        return {
            "covered": True,
            "table_id": "35(1)(a)",
            "front_m": fsb_row.setback_m,
            "front_ref": f"{fsb_row.table}, PDF p.{fsb_row.page}",
            "rear_m": rsb_row.setback_m,
            "rear_ref": f"{rsb_row.table}, PDF p.{rsb_row.page}",
            "left_m": left_m,
            "right_m": right_m,
            "sides_count": ssb_row.sides_count,
            "side_ref": f"{ssb_row.table}, PDF p.{ssb_row.page}",
            "fsi": t.fsi.value,
            "fsi_ref": f"{t.fsi.table}, PDF p.{t.fsi.page}",
            "max_height_m": limit_match.max_height_m,
            "max_coverage_pct": t.max_coverage_pct.value,
        }

    # Table 35(1)(b): > 16 dwellings (CBA or Other only; EWS not listed)
    tb = rules.table_35_1_b
    if area_type == "ews":
        return {"covered": False, "reason": "EWS areas exceeding 16 dwellings are not in Rule 35(1)(b). Rule not covered."}
    if road_width_m < tb.min_road_width_m:
        return {"covered": False, "reason": "Road width below 9.0 m required by Rule 35(1)(b). Rule not covered."}

    fsb_row = next(
        (
            r
            for r in tb.front_setbacks
            if _match_range(road_width_m, r.min_road_width_m, r.min_exclusive, r.max_road_width_m)
        ),
        None,
    )
    sr_row = next(
        (
            r
            for r in tb.side_and_rear_setbacks
            if r.area_type == area_type
            and _match_range(building_height_m, r.min_height_m, r.height_min_exclusive, r.max_height_m)
        ),
        None,
    )
    if not fsb_row or not sr_row:
        return {"covered": False, "reason": "Rule not covered for this combination of inputs."}

    left_m = sr_row.setback_m if sr_row.sides_count >= 1 else Decimal("0")
    right_m = sr_row.setback_m if sr_row.sides_count == 2 else Decimal("0")
    return {
        "covered": True,
        "table_id": "35(1)(b)",
        "front_m": fsb_row.setback_m,
        "front_ref": f"{fsb_row.table}, PDF p.{fsb_row.page}",
        "rear_m": sr_row.setback_m,
        "rear_ref": f"{sr_row.table}, PDF p.{sr_row.page}",
        "left_m": left_m,
        "right_m": right_m,
        "sides_count": sr_row.sides_count,
        "side_ref": f"{sr_row.table}, PDF p.{sr_row.page}",
        "fsi": tb.fsi.value,
        "fsi_ref": f"{tb.fsi.table}, PDF p.{tb.fsi.page}",
        "max_height_m": tb.max_height_m,
        "max_coverage_pct": tb.max_coverage_pct.value,
    }


def _sb_entry(val_m: Optional[Decimal], source: str, label: str) -> dict[str, Any]:
    return {
        "value_m": str(_q2(val_m)) if val_m is not None else None,
        "value_ft": str(m_to_ft(val_m)) if val_m is not None else None,
        "source": source,
        "label": label,
        "verified": False,
    }


def compute_plan_envelope(
    *,
    plot_width_ft: Decimal,
    plot_depth_ft: Decimal,
    road_side: RoadSide,
    road_width_ft: Decimal,
    floors: int,
    rules: PlanRulesConfig,
    area_type: AreaType = "other",
    building_height_m: Optional[Decimal] = None,
    dwellings: int = 1,
    user_front_setback_ft: Optional[Decimal] = None,
    user_rear_setback_ft: Optional[Decimal] = None,
    user_left_setback_ft: Optional[Decimal] = None,
    user_right_setback_ft: Optional[Decimal] = None,
) -> dict[str, Any]:
    """Compute rectangular buildable envelope from TNCDBR 2019 Rule 35 tables using Decimal."""
    if plot_width_ft <= 0 or plot_depth_ft <= 0:
        raise ValueError("Plot width and depth must both be greater than 0.")
    if road_width_ft <= 0:
        raise ValueError("Road width must be greater than 0.")
    if floors < 1:
        raise ValueError("Floors must be at least 1.")
    if dwellings < 1:
        raise ValueError("Dwellings must be at least 1.")

    # Exact international foot conversion
    plot_width_m = plot_width_ft * FT_TO_M
    plot_depth_m = plot_depth_ft * FT_TO_M
    road_width_m = road_width_ft * FT_TO_M
    eff_height_m = building_height_m if building_height_m is not None else Decimal(floors) * Decimal("3.0")
    if eff_height_m <= 0:
        raise ValueError("Building height must be greater than 0.")

    # Rule 35 table lookup uses the plot width perpendicular to the road edge
    rule_plot_width_m = plot_width_m if road_side in ("north", "south") else plot_depth_m
    lookup = _lookup_rule_35(
        area_type=area_type,
        building_height_m=eff_height_m,
        plot_width_m=rule_plot_width_m,
        road_width_m=road_width_m,
        dwellings=dwellings,
        rules=rules,
    )

    # User overrides always take precedence (labelled "entered by you")
    def _pick(user_ft: Optional[Decimal], rule_m: Optional[Decimal], rule_ref: str) -> tuple[Optional[Decimal], str, str]:
        if user_ft is not None:
            return (user_ft * FT_TO_M, "entered_by_you", "entered by you")
        if lookup["covered"] and rule_m is not None:
            return (rule_m, "unverified_rule", rule_ref)
        return (None, "rule_not_covered", "rule not covered")

    f_m, f_src, f_lbl = _pick(user_front_setback_ft, lookup.get("front_m"), lookup.get("front_ref", ""))
    r_m, r_src, r_lbl = _pick(user_rear_setback_ft, lookup.get("rear_m"), lookup.get("rear_ref", ""))
    l_m, l_src, l_lbl = _pick(user_left_setback_ft, lookup.get("left_m"), lookup.get("side_ref", ""))
    rt_m, rt_src, rt_lbl = _pick(user_right_setback_ft, lookup.get("right_m"), lookup.get("side_ref", ""))

    setbacks = {
        "front": _sb_entry(f_m, f_src, f_lbl),
        "rear": _sb_entry(r_m, r_src, r_lbl),
        "left": _sb_entry(l_m, l_src, l_lbl),
        "right": _sb_entry(rt_m, rt_src, rt_lbl),
    }

    plot_area_sqft = _q2(plot_width_ft * plot_depth_ft)
    plot_area_sqm = _q2(plot_width_m * plot_depth_m)

    missing_setbacks = [k for k in ("front", "rear", "left", "right") if setbacks[k]["value_m"] is None]
    feasible = False
    message = "" if lookup["covered"] else lookup["reason"]
    buildable_width_m: Optional[Decimal] = None
    buildable_depth_m: Optional[Decimal] = None
    buildable_footprint_sqft: Optional[Decimal] = None
    buildable_footprint_sqm: Optional[Decimal] = None
    footprint_source = "rule_not_covered"

    if not missing_setbacks:
        assert f_m is not None and r_m is not None and l_m is not None and rt_m is not None
        if road_side in ("north", "south"):
            bw_m = plot_width_m - l_m - rt_m
            bd_m = plot_depth_m - f_m - r_m
        else:
            bw_m = plot_width_m - f_m - r_m
            bd_m = plot_depth_m - l_m - rt_m

        if bw_m <= 0 or bd_m <= 0:
            feasible = False
            message = (
                "Setbacks are larger than or equal to the plot. "
                "Reduce the entered setbacks or check plot dimensions."
            )
        else:
            feasible = True
            buildable_width_m = bw_m
            buildable_depth_m = bd_m
            fp_m2 = bw_m * bd_m
            buildable_footprint_sqm = _q2(fp_m2)
            buildable_footprint_sqft = _q2(fp_m2 * SQFT_PER_SQM)
            all_entered = all(setbacks[k]["source"] == "entered_by_you" for k in ("front", "rear", "left", "right"))
            all_rule = all(setbacks[k]["source"] == "unverified_rule" for k in ("front", "rear", "left", "right"))
            footprint_source = "entered_by_you" if all_entered else "unverified_rule" if all_rule else "mixed"

    fsi_val = lookup.get("fsi") if lookup["covered"] else None
    floor_area_limit_sqft = _q2(plot_area_sqft * fsi_val) if fsi_val is not None else None
    floor_area_limit_sqm = _q2(plot_area_sqm * fsi_val) if fsi_val is not None else None
    projected_floor_area_sqft = (
        _q2(buildable_footprint_sqft * Decimal(floors)) if buildable_footprint_sqft is not None else None
    )

    return {
        "disclaimer": DISCLAIMER_TEXT,
        "amendment_note": AMENDMENT_NOTE,
        "rectangular_only_note": "Rectangular plots only.",
        "north_note": "North is not assumed — road edge is labelled explicitly.",
        "source_url": rules.source_url,
        "document_date": rules.document_date,
        "jurisdiction": rules.jurisdiction,
        "rules_verified": rules.verified,
        "rule_covered": lookup["covered"],
        "table_id": lookup.get("table_id"),
        "area_type": area_type,
        "dwellings": dwellings,
        "building_height_m": str(_q2(eff_height_m)),
        "building_height_ft": str(m_to_ft(eff_height_m)),
        "sides_count": lookup.get("sides_count"),
        "road_side": road_side,
        "road_width_ft": str(_q2(road_width_ft)),
        "road_width_m": str(_q2(road_width_m)),
        "floors": floors,
        "plot_width_ft": str(_q2(plot_width_ft)),
        "plot_width_m": str(_q2(plot_width_m)),
        "plot_depth_ft": str(_q2(plot_depth_ft)),
        "plot_depth_m": str(_q2(plot_depth_m)),
        "plot_area_sqft": str(plot_area_sqft),
        "plot_area_sqm": str(plot_area_sqm),
        "setbacks": setbacks,
        "missing_setbacks": missing_setbacks,
        "feasible": feasible,
        "message": message,
        "buildable_width_ft": str(m_to_ft(buildable_width_m)) if buildable_width_m is not None else None,
        "buildable_width_m": str(_q2(buildable_width_m)) if buildable_width_m is not None else None,
        "buildable_depth_ft": str(m_to_ft(buildable_depth_m)) if buildable_depth_m is not None else None,
        "buildable_depth_m": str(_q2(buildable_depth_m)) if buildable_depth_m is not None else None,
        "buildable_footprint_sqft": str(buildable_footprint_sqft) if buildable_footprint_sqft is not None else None,
        "buildable_footprint_sqm": str(buildable_footprint_sqm) if buildable_footprint_sqm is not None else None,
        "footprint_source": footprint_source,
        "projected_floor_area_sqft": str(projected_floor_area_sqft) if projected_floor_area_sqft is not None else None,
        "floor_area_limit_sqft": str(floor_area_limit_sqft) if floor_area_limit_sqft is not None else None,
        "floor_area_limit_sqm": str(floor_area_limit_sqm) if floor_area_limit_sqm is not None else None,
        "floor_area_source": "unverified_rule" if fsi_val is not None else "rule_not_covered",
        "max_fsi": str(fsi_val) if fsi_val is not None else None,
        "max_coverage_pct": None,
        "max_height_m": str(_q2(lookup["max_height_m"])) if lookup.get("max_height_m") is not None else None,
    }
