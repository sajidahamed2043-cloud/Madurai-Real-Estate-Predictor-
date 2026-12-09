"""Configuration loader for two-plot comparison feature groups and neutral templates."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"

REQUIRED_TEMPLATE_KEYS = (
    "higher",
    "lower",
    "equal",
    "overlap_80_yes",
    "overlap_80_no",
    "overlap_90_yes",
    "overlap_90_no",
    "reliability_line",
)


@dataclass(frozen=True)
class FeatureGroupConfig:
    """Named group of model features for aggregating SHAP contribution deltas."""

    group_id: str
    label: str
    features: frozenset[str]


@dataclass(frozen=True)
class CompareConfig:
    """Validated configuration for plot comparison."""

    default_road_width_ft: float
    top_drivers_count: int
    min_driver_abs_rs: float
    equal_pct_threshold: float
    disclaimer: str
    empty_drivers_note: str
    drivers_footnote: str
    feature_groups: tuple[FeatureGroupConfig, ...]
    summary_templates: dict[str, str]


def parse_compare_config(
    raw: Mapping[str, Any],
    source_label: str = "config",
) -> CompareConfig:
    sec = raw.get("plot_comparison")
    if not isinstance(sec, Mapping):
        raise ValueError(f"Missing or invalid 'plot_comparison' section in {source_label}.")

    default_road = float(sec["default_road_width_ft"])
    if default_road <= 0.0:
        raise ValueError("default_road_width_ft must be > 0.")

    top_n = int(sec["top_drivers_count"])
    if top_n < 1:
        raise ValueError("top_drivers_count must be >= 1.")

    min_driver = float(sec["min_driver_abs_rs"])
    if min_driver < 0.0:
        raise ValueError("min_driver_abs_rs must be >= 0.")

    eq_pct = float(sec["equal_pct_threshold"])
    if eq_pct < 0.0:
        raise ValueError("equal_pct_threshold must be >= 0.")

    disclaimer = str(sec.get("disclaimer") or "").strip()
    if not disclaimer:
        raise ValueError("plot_comparison.disclaimer is required.")
    empty_drivers_note = str(sec.get("empty_drivers_note") or "").strip()
    drivers_footnote = str(sec.get("drivers_footnote") or "").strip()
    if not empty_drivers_note or not drivers_footnote:
        raise ValueError("plot_comparison.empty_drivers_note and drivers_footnote are required.")

    raw_groups = sec.get("feature_groups")
    if not isinstance(raw_groups, Mapping) or "other" not in raw_groups:
        raise ValueError("plot_comparison.feature_groups must include an 'other' group.")

    groups: list[FeatureGroupConfig] = []
    for gid, graw in raw_groups.items():
        if not isinstance(graw, Mapping):
            raise ValueError(f"Invalid feature_groups entry '{gid}'.")
        label = str(graw.get("label") or "").strip()
        if not label:
            raise ValueError(f"Missing label for feature group '{gid}'.")
        feats = frozenset(str(f).strip() for f in (graw.get("features") or []) if str(f).strip())
        groups.append(FeatureGroupConfig(group_id=str(gid).strip(), label=label, features=feats))

    raw_templates = sec.get("summary_templates")
    if not isinstance(raw_templates, Mapping):
        raise ValueError("Missing plot_comparison.summary_templates.")
    templates: dict[str, str] = {}
    for key in REQUIRED_TEMPLATE_KEYS:
        val = str(raw_templates.get(key) or "").strip()
        if not val:
            raise ValueError(f"Missing plot_comparison.summary_templates.{key}.")
        templates[key] = val

    return CompareConfig(
        default_road_width_ft=default_road,
        top_drivers_count=top_n,
        min_driver_abs_rs=min_driver,
        equal_pct_threshold=eq_pct,
        disclaimer=disclaimer,
        empty_drivers_note=empty_drivers_note,
        drivers_footnote=drivers_footnote,
        feature_groups=tuple(groups),
        summary_templates=templates,
    )


@lru_cache(maxsize=8)
def _load_cached(resolved_path: str) -> CompareConfig:
    path = Path(resolved_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_compare_config(raw, source_label=str(path))


def load_compare_config(config_path: str | Path | None = None) -> CompareConfig:
    """Load and cache the ``plot_comparison`` section from ``config.yaml``."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    return _load_cached(str(path.resolve()))
