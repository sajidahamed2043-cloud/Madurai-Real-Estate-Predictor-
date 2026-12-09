"""Configuration loader and validator for simulator_v2 (no magic numbers in code)."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping, Optional

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"

ALLOWED_DECAY_SHAPES = frozenset({"linear", "exponential"})
CANONICAL_STAGES = (
    "announced",
    "tendered",
    "under_construction",
    "completed",
    "on_hold",
    "cancelled",
)


@dataclass(frozen=True)
class ProjectTypeScenarioConfig:
    """Validated scenario parameters for a single infrastructure project type."""

    type_key: str
    uplift_low_pct: float
    uplift_base_pct: float
    uplift_high_pct: float
    decay_radius_km: float
    decay_shape: str
    typical_horizon_years: Optional[str]
    assumption_note: str
    source_note: str


@dataclass(frozen=True)
class SimulatorV2Config:
    """Validated top-level configuration for simulator_v2."""

    total_uplift_cap_pct: float
    min_distance_km: float
    max_link_radius_km: float
    exp_decay_rate: float
    status_confidence: dict[str, float]
    legacy_stage_map: dict[str, str]
    type_aliases: dict[str, str]
    project_types: dict[str, ProjectTypeScenarioConfig]


def _req_float(mapping: Mapping[str, Any], key: str, ctx: str) -> float:
    if key not in mapping or isinstance(mapping[key], bool) or not isinstance(mapping[key], (int, float)):
        raise ValueError(f"Missing or invalid numeric key '{key}' in {ctx}.")
    return float(mapping[key])


def parse_simulator_v2_config(
    raw: Mapping[str, Any],
    source_label: str = "config",
) -> SimulatorV2Config:
    """Parse and strictly validate the ``simulator_v2`` section of ``config.yaml``."""
    sec = raw.get("simulator_v2")
    if not isinstance(sec, Mapping):
        raise ValueError(f"Missing or invalid 'simulator_v2' section in {source_label}.")

    cap_pct = _req_float(sec, "total_uplift_cap_pct", f"{source_label}.simulator_v2")
    if cap_pct <= 0.0:
        raise ValueError(f"total_uplift_cap_pct must be > 0; got {cap_pct}.")

    min_dist = _req_float(sec, "min_distance_km", f"{source_label}.simulator_v2")
    if min_dist < 0.0:
        raise ValueError(f"min_distance_km must be >= 0; got {min_dist}.")

    max_radius = _req_float(sec, "max_link_radius_km", f"{source_label}.simulator_v2")
    if max_radius <= 0.0:
        raise ValueError(f"max_link_radius_km must be > 0; got {max_radius}.")

    exp_rate = _req_float(sec, "exp_decay_rate", f"{source_label}.simulator_v2")
    if exp_rate <= 0.0:
        raise ValueError(f"exp_decay_rate must be > 0; got {exp_rate}.")

    raw_status = sec.get("status_confidence")
    if not isinstance(raw_status, Mapping):
        raise ValueError(f"Missing 'status_confidence' mapping in {source_label}.simulator_v2.")
    status_confidence: dict[str, float] = {}
    for st in CANONICAL_STAGES:
        val = _req_float(raw_status, st, f"{source_label}.simulator_v2.status_confidence")
        if not (0.0 <= val <= 1.0):
            raise ValueError(f"status_confidence[{st!r}] must be in [0, 1]; got {val}.")
        status_confidence[st] = val
    if not (
        status_confidence["announced"]
        < status_confidence["tendered"]
        < status_confidence["under_construction"]
        < status_confidence["completed"]
    ):
        raise ValueError(
            "status_confidence must satisfy announced < tendered < under_construction < completed."
        )

    raw_legacy = sec.get("legacy_stage_map")
    if not isinstance(raw_legacy, Mapping) or not raw_legacy:
        raise ValueError(f"Missing 'legacy_stage_map' in {source_label}.simulator_v2.")
    legacy_stage_map: dict[str, str] = {}
    for k, v in raw_legacy.items():
        norm_v = str(v).strip().lower()
        if norm_v not in status_confidence:
            raise ValueError(f"legacy_stage_map[{k!r}] points to unknown stage {v!r}.")
        legacy_stage_map[str(k).strip().lower()] = norm_v

    raw_aliases = sec.get("type_aliases") or {}
    if not isinstance(raw_aliases, Mapping):
        raise ValueError(f"Invalid 'type_aliases' in {source_label}.simulator_v2.")
    type_aliases = {
        str(k).strip().lower(): str(v).strip().lower()
        for k, v in raw_aliases.items()
    }

    raw_types = sec.get("project_types")
    if not isinstance(raw_types, Mapping) or "generic" not in raw_types:
        raise ValueError(
            f"Missing 'project_types' (or required 'generic' fallback) in {source_label}.simulator_v2."
        )

    project_types: dict[str, ProjectTypeScenarioConfig] = {}
    for type_key, entry in raw_types.items():
        if not isinstance(entry, Mapping):
            raise ValueError(f"Invalid entry for project type {type_key!r}.")
        ctx = f"{source_label}.simulator_v2.project_types.{type_key}"
        uplift = entry.get("uplift_pct")
        if not isinstance(uplift, Mapping):
            raise ValueError(f"Missing 'uplift_pct' mapping in {ctx}.")
        low = _req_float(uplift, "low", f"{ctx}.uplift_pct")
        base = _req_float(uplift, "base", f"{ctx}.uplift_pct")
        high = _req_float(uplift, "high", f"{ctx}.uplift_pct")
        if not (0.0 <= low <= base <= high):
            raise ValueError(
                f"Invariant violated in {ctx}: require 0 <= low ({low}) <= base ({base}) <= high ({high})."
            )

        radius = _req_float(entry, "decay_radius_km", ctx)
        if radius <= 0.0:
            raise ValueError(f"decay_radius_km must be > 0 in {ctx}; got {radius}.")

        shape = str(entry.get("decay_shape") or "").strip().lower()
        if shape not in ALLOWED_DECAY_SHAPES:
            raise ValueError(
                f"decay_shape in {ctx} must be one of {sorted(ALLOWED_DECAY_SHAPES)}; got {shape!r}."
            )

        assumption_note = str(entry.get("assumption_note") or "").strip()
        source_note = str(entry.get("source_note") or "").strip()
        if not assumption_note or not source_note:
            raise ValueError(f"assumption_note and source_note are required in {ctx}.")

        horizon = entry.get("typical_horizon_years")
        norm_key = str(type_key).strip().lower()
        project_types[norm_key] = ProjectTypeScenarioConfig(
            type_key=norm_key,
            uplift_low_pct=low,
            uplift_base_pct=base,
            uplift_high_pct=high,
            decay_radius_km=radius,
            decay_shape=shape,
            typical_horizon_years=str(horizon).strip() if horizon is not None else None,
            assumption_note=assumption_note,
            source_note=source_note,
        )

    for alias_k, alias_target in type_aliases.items():
        if alias_target not in project_types:
            raise ValueError(
                f"type_aliases[{alias_k!r}] references unknown project type {alias_target!r}."
            )

    return SimulatorV2Config(
        total_uplift_cap_pct=cap_pct,
        min_distance_km=min_dist,
        max_link_radius_km=max_radius,
        exp_decay_rate=exp_rate,
        status_confidence=status_confidence,
        legacy_stage_map=legacy_stage_map,
        type_aliases=type_aliases,
        project_types=project_types,
    )


@lru_cache(maxsize=8)
def _load_cached(resolved_path: str) -> SimulatorV2Config:
    path = Path(resolved_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_simulator_v2_config(raw, source_label=str(path))


def load_simulator_v2_config(config_path: str | Path | None = None) -> SimulatorV2Config:
    """Load and cache the ``simulator_v2`` section from ``config.yaml``."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    return _load_cached(str(path.resolve()))
