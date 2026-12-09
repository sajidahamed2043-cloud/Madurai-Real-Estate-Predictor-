"""Pure-function two-plot comparison: price deltas, interval overlap, grouped SHAP deltas, neutral summary."""

from __future__ import annotations

from typing import Any, Mapping, Optional

from backend.compare.config import CompareConfig, load_compare_config


def ranges_overlap(
    low_a: float,
    high_a: float,
    low_b: float,
    high_b: float,
) -> bool:
    """Return True if closed intervals ``[low_a, high_a]`` and ``[low_b, high_b]`` overlap (touching counts)."""
    a_lo, a_hi = (low_a, high_a) if low_a <= high_a else (high_a, low_a)
    b_lo, b_hi = (low_b, high_b) if low_b <= high_b else (high_b, low_b)
    return bool(a_lo <= b_hi and b_lo <= a_hi)


def group_shap_deltas(
    shap_a: Mapping[str, float],
    shap_b: Mapping[str, float],
    *,
    config: Optional[CompareConfig] = None,
    apply_min_threshold: bool = True,
) -> list[dict[str, Any]]:
    """Aggregate per-feature SHAP deltas (A minus B) into configured groups, top-N by |delta|.

    When ``apply_min_threshold=True``, groups with ``|delta| < config.min_driver_abs_rs``
    are dropped before taking the top N. Pass ``apply_min_threshold=False`` to inspect
    all unthresholded group totals (which sum to the full SHAP delta).
    """
    cfg = config if config is not None else load_compare_config()

    feature_to_group: dict[str, str] = {}
    group_labels: dict[str, str] = {}
    group_totals: dict[str, float] = {}
    for grp in cfg.feature_groups:
        group_labels[grp.group_id] = grp.label
        group_totals[grp.group_id] = 0.0
        for feat in grp.features:
            feature_to_group[feat] = grp.group_id

    all_features = set(shap_a.keys()) | set(shap_b.keys())
    for feat in all_features:
        delta = float(shap_a.get(feat, 0.0)) - float(shap_b.get(feat, 0.0))
        gid = feature_to_group.get(feat, "other")
        group_totals[gid] = group_totals.get(gid, 0.0) + delta

    items: list[dict[str, Any]] = []
    for gid, total in group_totals.items():
        rounded = round(total, 2)
        if rounded > 0.0:
            direction = "higher_for_a"
        elif rounded < 0.0:
            direction = "higher_for_b"
        else:
            direction = "neutral"
        items.append(
            {
                "group_id": gid,
                "label": group_labels.get(gid, gid),
                "delta_inr_per_sqft": rounded,
                "direction": direction,
            }
        )

    items.sort(key=lambda item: (-abs(item["delta_inr_per_sqft"]), item["group_id"]))
    if apply_min_threshold:
        items = [it for it in items if abs(it["delta_inr_per_sqft"]) >= cfg.min_driver_abs_rs]
    return items[: cfg.top_drivers_count]


def build_comparison_block(
    plot_a: Mapping[str, Any],
    plot_b: Mapping[str, Any],
    shap_a: Mapping[str, float],
    shap_b: Mapping[str, float],
    *,
    config: Optional[CompareConfig] = None,
) -> dict[str, Any]:
    """Build neutral comparison metrics, interval overlap flags, grouped SHAP drivers, and summary."""
    cfg = config if config is not None else load_compare_config()

    pred_a = float(plot_a["predicted_price_per_sqft"])
    pred_b = float(plot_b["predicted_price_per_sqft"])
    total_a = float(plot_a["estimated_total_price"])
    total_b = float(plot_b["estimated_total_price"])

    diff_sqft = round(pred_a - pred_b, 2)
    diff_sqft_pct = round(((pred_a - pred_b) / pred_b) * 100.0, 2) if pred_b > 0.0 else 0.0
    diff_total = round(total_a - total_b, 2)
    diff_total_pct = round(((total_a - total_b) / total_b) * 100.0, 2) if total_b > 0.0 else 0.0

    overlap_80 = ranges_overlap(
        float(plot_a["interval_80_low"]),
        float(plot_a["interval_80_high"]),
        float(plot_b["interval_80_low"]),
        float(plot_b["interval_80_high"]),
    )

    overlap_90: Optional[bool] = None
    if (
        plot_a.get("interval_90_low") is not None
        and plot_a.get("interval_90_high") is not None
        and plot_b.get("interval_90_low") is not None
        and plot_b.get("interval_90_high") is not None
    ):
        overlap_90 = ranges_overlap(
            float(plot_a["interval_90_low"]),
            float(plot_a["interval_90_high"]),
            float(plot_b["interval_90_low"]),
            float(plot_b["interval_90_high"]),
        )

    level_a = str(plot_a["reliability"]["level"])
    level_b = str(plot_b["reliability"]["level"])
    top_drivers = group_shap_deltas(shap_a, shap_b, config=cfg, apply_min_threshold=True)
    drivers_note = cfg.empty_drivers_note if not top_drivers else None

    tpl = cfg.summary_templates
    abs_pct = abs(diff_sqft_pct)
    if abs_pct <= cfg.equal_pct_threshold:
        price_line = tpl["equal"].format(abs_pct=abs_pct)
    elif diff_sqft_pct > 0.0:
        price_line = tpl["higher"].format(abs_pct=abs_pct)
    else:
        price_line = tpl["lower"].format(abs_pct=abs_pct)

    overlap_80_line = tpl["overlap_80_yes"] if overlap_80 else tpl["overlap_80_no"]
    summary = [price_line, overlap_80_line]
    if overlap_90 is not None:
        summary.append(tpl["overlap_90_yes"] if overlap_90 else tpl["overlap_90_no"])
    summary.append(tpl["reliability_line"].format(level_a=level_a, level_b=level_b))

    return {
        "price_per_sqft_diff": diff_sqft,
        "price_per_sqft_diff_pct": diff_sqft_pct,
        "total_price_diff": diff_total,
        "total_price_diff_pct": diff_total_pct,
        "overlap_80": overlap_80,
        "overlap_90": overlap_90,
        "reliability_a": level_a,
        "reliability_b": level_b,
        "top_drivers": top_drivers,
        "drivers_note": drivers_note,
        "drivers_footnote": cfg.drivers_footnote,
        "summary": summary,
        "disclaimer": cfg.disclaimer,
    }
