"""Pure-function Low / Base / High infrastructure scenario overlay engine (v2).

All uplifts are transparent, config-driven rule-based assumptions layered on top of
the unchanged ML baseline estimate — never forecasts or causal effects.
"""

from __future__ import annotations

import math
from typing import Any, Mapping, Optional, Sequence

from backend.simulator_v2.config import (
    ProjectTypeScenarioConfig,
    SimulatorV2Config,
    load_simulator_v2_config,
)

NO_PROJECTS_NOTE = "No linked projects for this locality."

SCENARIO_DISCLAIMERS: tuple[str, ...] = (
    "Rule-based scenario overlay on top of the ML baseline estimate.",
    "Assumptions are illustrative scenario parameters, not forecasts or causal effects.",
    "Project distances are measured to the locality centroid, not to individual plots.",
)

SNAPSHOT_OVERLAP_DISCLOSURE = (
    "Baseline already reflects the seeded project snapshot, so scenario uplift "
    "on those projects may partly overlap with it."
)

SCENARIO_LEVELS: tuple[str, ...] = ("low", "base", "high")


def compute_decay_factor(
    distance_km: float,
    decay_radius_km: float,
    decay_shape: str,
    *,
    exp_decay_rate: float = 2.0,
) -> float:
    """Compute distance decay factor in [0.0, 1.0].

    - ``linear``: ``max(0, 1 - d / R)`` for ``d < R``, else ``0.0``.
    - ``exponential``: continuous truncated exponential
      ``(exp(-rate * d / R) - exp(-rate)) / (1 - exp(-rate))`` for ``d < R``, else ``0.0``.
    """
    if distance_km < 0.0 or not math.isfinite(distance_km):
        raise ValueError(f"distance_km must be a finite non-negative number; got {distance_km!r}.")
    if decay_radius_km <= 0.0 or not math.isfinite(decay_radius_km):
        raise ValueError(f"decay_radius_km must be > 0; got {decay_radius_km!r}.")
    if distance_km >= decay_radius_km:
        return 0.0

    norm_shape = str(decay_shape).strip().lower()
    if norm_shape == "linear":
        return max(0.0, 1.0 - (distance_km / decay_radius_km))
    if norm_shape == "exponential":
        e_edge = math.exp(-exp_decay_rate)
        e_val = math.exp(-exp_decay_rate * (distance_km / decay_radius_km))
        return max(0.0, min(1.0, (e_val - e_edge) / (1.0 - e_edge)))
    raise ValueError(f"Unsupported decay_shape: {decay_shape!r}.")


def resolve_project_type_config(
    raw_type: Optional[str],
    cfg: SimulatorV2Config,
) -> tuple[ProjectTypeScenarioConfig, bool]:
    """Resolve ``raw_type`` to a ``ProjectTypeScenarioConfig`` and ``fallback_used`` flag."""
    norm = str(raw_type or "").strip().lower()
    if norm in cfg.project_types:
        return cfg.project_types[norm], False
    if norm in cfg.type_aliases:
        return cfg.project_types[cfg.type_aliases[norm]], False
    return cfg.project_types["generic"], True


def resolve_stage_and_confidence(
    raw_status: Optional[str],
    cfg: SimulatorV2Config,
) -> tuple[str, float]:
    """Map a legacy or canonical status string to ``(canonical_stage, confidence)``."""
    norm = str(raw_status or "").strip().lower()
    canonical = cfg.legacy_stage_map.get(norm)
    if canonical is None:
        return norm or "unknown", 0.0
    return canonical, float(cfg.status_confidence[canonical])


def compute_scenarios(
    baseline_price: float,
    projects_with_distance: Sequence[Mapping[str, Any]],
    *,
    config: Optional[SimulatorV2Config] = None,
    area_sqft: Optional[float] = None,
    exclude_snapshot_projects: bool = False,
) -> dict[str, Any]:
    """Compute Low / Base / High multiplicative scenario overlays on top of ``baseline_price``.

    Returns ``available=False`` with ``scenarios=None`` (nulls, not zeros) when no projects
    are supplied. Baseline price always equals the unchanged ML estimate.
    """
    if isinstance(baseline_price, bool) or not math.isfinite(float(baseline_price)) or float(baseline_price) <= 0.0:
        raise ValueError(f"baseline_price must be a finite positive number; got {baseline_price!r}.")
    if area_sqft is not None:
        if isinstance(area_sqft, bool) or not math.isfinite(float(area_sqft)) or float(area_sqft) <= 0.0:
            raise ValueError(f"area_sqft must be a finite positive number; got {area_sqft!r}.")

    cfg = config if config is not None else load_simulator_v2_config()
    baseline_f = float(baseline_price)
    area_f = float(area_sqft) if area_sqft is not None else None

    if not projects_with_distance:
        return {
            "available": False,
            "note": NO_PROJECTS_NOTE,
            "baseline_price_per_sqft": round(baseline_f, 2),
            "baseline_total": round(baseline_f * area_f, 2) if area_f is not None else None,
            "area_sqft": area_f,
            "project_count": 0,
            "exclude_snapshot_projects": bool(exclude_snapshot_projects),
            "scenarios": None,
            "assumptions_used": [],
            "disclaimers": list(SCENARIO_DISCLAIMERS),
            "snapshot_disclosure": SNAPSHOT_OVERLAP_DISCLOSURE,
        }

    # Pre-resolve each project once
    resolved_projects: list[dict[str, Any]] = []
    assumptions_seen: dict[str, dict[str, Any]] = {}

    for proj in projects_with_distance:
        raw_dist = float(proj["distance_km"])
        if not math.isfinite(raw_dist) or raw_dist < 0.0:
            raise ValueError(f"Project distance_km must be >= 0; got {raw_dist!r}.")

        clamped_dist = max(raw_dist, cfg.min_distance_km)
        type_cfg, fallback_used = resolve_project_type_config(proj.get("project_type"), cfg)
        canonical_stage, confidence = resolve_stage_and_confidence(proj.get("status"), cfg)
        decay_factor = compute_decay_factor(
            clamped_dist,
            type_cfg.decay_radius_km,
            type_cfg.decay_shape,
            exp_decay_rate=cfg.exp_decay_rate,
        )

        in_snapshot = bool(proj.get("in_model_snapshot", False))
        excluded = bool(exclude_snapshot_projects and in_snapshot)

        resolved_projects.append(
            {
                "name": str(proj.get("name") or "Unnamed project"),
                "project_type": str(proj.get("project_type") or "unknown"),
                "resolved_type": type_cfg.type_key,
                "fallback_used": fallback_used,
                "status": str(proj.get("status") or "unknown"),
                "canonical_stage": canonical_stage,
                "distance_km": round(raw_dist, 3),
                "effective_distance_km": round(clamped_dist, 3),
                "decay_factor": round(decay_factor, 4),
                "confidence": round(confidence, 4),
                "provenance_kind": str(proj.get("provenance_kind") or "seeded_project"),
                "in_model_snapshot": in_snapshot,
                "excluded_by_filter": excluded,
                "type_cfg": type_cfg,
            }
        )

        if type_cfg.type_key not in assumptions_seen:
            assumptions_seen[type_cfg.type_key] = {
                "project_type": type_cfg.type_key,
                "uplift_low_pct": type_cfg.uplift_low_pct,
                "uplift_base_pct": type_cfg.uplift_base_pct,
                "uplift_high_pct": type_cfg.uplift_high_pct,
                "decay_radius_km": type_cfg.decay_radius_km,
                "decay_shape": type_cfg.decay_shape,
                "typical_horizon_years": type_cfg.typical_horizon_years,
                "assumption_note": type_cfg.assumption_note,
                "source_note": type_cfg.source_note,
                "fallback_used": fallback_used,
            }

    cap_frac = cfg.total_uplift_cap_pct / 100.0
    scenarios: dict[str, dict[str, Any]] = {}

    for level in SCENARIO_LEVELS:
        contributions: list[dict[str, Any]] = []
        survival_product = 1.0
        zero_effect_count = 0

        for rp in resolved_projects:
            tcfg: ProjectTypeScenarioConfig = rp["type_cfg"]
            zero_dist_pct = (
                tcfg.uplift_low_pct
                if level == "low"
                else tcfg.uplift_base_pct
                if level == "base"
                else tcfg.uplift_high_pct
            )
            if rp["excluded_by_filter"]:
                u_frac = 0.0
            else:
                u_frac = (zero_dist_pct / 100.0) * rp["decay_factor"] * rp["confidence"]
                u_frac = max(0.0, min(1.0, u_frac))
                if rp["decay_factor"] == 0.0:
                    zero_effect_count += 1
            survival_product *= 1.0 - u_frac

            contributions.append(
                {
                    "name": rp["name"],
                    "project_type": rp["project_type"],
                    "resolved_type": rp["resolved_type"],
                    "fallback_used": rp["fallback_used"],
                    "status": rp["status"],
                    "canonical_stage": rp["canonical_stage"],
                    "distance_km": rp["distance_km"],
                    "effective_distance_km": rp["effective_distance_km"],
                    "decay_factor": rp["decay_factor"],
                    "confidence": rp["confidence"],
                    "uplift_pct": round(u_frac * 100.0, 2),
                    "provenance_kind": rp["provenance_kind"],
                    "in_model_snapshot": rp["in_model_snapshot"],
                    "excluded_by_filter": rp["excluded_by_filter"],
                }
            )

        raw_combined_frac = 1.0 - survival_product
        cap_applied = raw_combined_frac > cap_frac + 1e-12
        combined_frac = min(raw_combined_frac, cap_frac)
        projected_price = round(baseline_f * (1.0 + combined_frac), 2)
        projected_total = round(projected_price * area_f, 2) if area_f is not None else None

        scenarios[level] = {
            "combined_uplift_pct": round(combined_frac * 100.0, 2),
            "uncapped_uplift_pct": round(raw_combined_frac * 100.0, 2),
            "cap_applied": cap_applied,
            "cap_pct": cfg.total_uplift_cap_pct,
            "projected_price_per_sqft": projected_price,
            "projected_total": projected_total,
            "zero_effect_count": zero_effect_count,
            "contributions": contributions,
        }

    return {
        "available": True,
        "note": None,
        "baseline_price_per_sqft": round(baseline_f, 2),
        "baseline_total": round(baseline_f * area_f, 2) if area_f is not None else None,
        "area_sqft": area_f,
        "project_count": len(resolved_projects),
        "exclude_snapshot_projects": bool(exclude_snapshot_projects),
        "scenarios": scenarios,
        "assumptions_used": list(assumptions_seen.values()),
        "disclaimers": list(SCENARIO_DISCLAIMERS),
        "snapshot_disclosure": SNAPSHOT_OVERLAP_DISCLOSURE,
    }
