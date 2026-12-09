"""Configuration loader for rule-based reliability scoring and comparables."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"

REQUIRED_WEIGHT_KEYS = (
    "same_locality",
    "area_similarity",
    "road_width_similarity",
    "zone_type_match",
    "same_land_type",
)


@dataclass(frozen=True)
class ComparablesConfig:
    """Validated config for comparable parcel matching."""

    default_k: int
    weights: dict[str, float]
    area_log_scale: float
    road_width_scale_ft: float


@dataclass(frozen=True)
class ScoringConfig:
    """Validated config for rule-based reliability scoring."""

    training_range_lower_pct: float
    training_range_upper_pct: float
    min_similar_comparables: int
    comparable_similarity_threshold: float
    max_estimate_vs_median_ratio_diff: float
    max_comparable_dispersion: float
    max_conformal_half_width: float
    min_calibration_slice_n: int
    low_fail_count_threshold: int
    max_reasons: int


@dataclass(frozen=True)
class ReliabilityConfig:
    """Top-level validated reliability configuration."""

    comparables: ComparablesConfig
    scoring: ScoringConfig


def _require_mapping(parent: Mapping[str, Any], key: str, path_label: str) -> Mapping[str, Any]:
    val = parent.get(key)
    if not isinstance(val, Mapping):
        raise ValueError(f"Missing or invalid mapping '{key}' in {path_label}.")
    return val


def _require_float(mapping: Mapping[str, Any], key: str, path_label: str) -> float:
    if key not in mapping:
        raise ValueError(f"Missing required config key '{key}' in {path_label}.")
    raw = mapping[key]
    if isinstance(raw, bool) or not isinstance(raw, (int, float)):
        raise ValueError(f"Config key '{key}' must be a number in {path_label}; got {raw!r}.")
    return float(raw)


def _require_int(mapping: Mapping[str, Any], key: str, path_label: str) -> int:
    if key not in mapping:
        raise ValueError(f"Missing required config key '{key}' in {path_label}.")
    raw = mapping[key]
    if isinstance(raw, bool) or not isinstance(raw, int):
        raise ValueError(f"Config key '{key}' must be an integer in {path_label}; got {raw!r}.")
    return int(raw)


def parse_reliability_config(
    raw: Mapping[str, Any],
    source_label: str = "config",
) -> ReliabilityConfig:
    """Parse and validate a raw config mapping containing a 'reliability' section."""
    rel = _require_mapping(raw, "reliability", source_label)
    comp_raw = _require_mapping(rel, "comparables", f"{source_label}.reliability")
    weights_raw = _require_mapping(
        comp_raw, "weights", f"{source_label}.reliability.comparables"
    )

    weights: dict[str, float] = {}
    for key in REQUIRED_WEIGHT_KEYS:
        w = _require_float(weights_raw, key, f"{source_label}.reliability.comparables.weights")
        if w < 0.0:
            raise ValueError(f"Weight '{key}' must be non-negative; got {w}.")
        weights[key] = w
    if sum(weights.values()) <= 0.0:
        raise ValueError("Sum of reliability.comparables.weights must be positive.")

    area_log_scale = _require_float(
        comp_raw, "area_log_scale", f"{source_label}.reliability.comparables"
    )
    if area_log_scale <= 0.0:
        raise ValueError(f"area_log_scale must be positive; got {area_log_scale}.")

    road_width_scale_ft = _require_float(
        comp_raw, "road_width_scale_ft", f"{source_label}.reliability.comparables"
    )
    if road_width_scale_ft <= 0.0:
        raise ValueError(f"road_width_scale_ft must be positive; got {road_width_scale_ft}.")

    default_k = _require_int(comp_raw, "default_k", f"{source_label}.reliability.comparables")
    if default_k < 1:
        raise ValueError(f"default_k must be >= 1; got {default_k}.")

    comparables_cfg = ComparablesConfig(
        default_k=default_k,
        weights=weights,
        area_log_scale=area_log_scale,
        road_width_scale_ft=road_width_scale_ft,
    )

    score_raw = _require_mapping(rel, "scoring", f"{source_label}.reliability")
    label_s = f"{source_label}.reliability.scoring"
    lower_pct = _require_float(score_raw, "training_range_lower_pct", label_s)
    upper_pct = _require_float(score_raw, "training_range_upper_pct", label_s)
    if not (0.0 <= lower_pct < upper_pct <= 100.0):
        raise ValueError(
            f"training_range_lower_pct ({lower_pct}) and training_range_upper_pct ({upper_pct}) "
            "must satisfy 0 <= lower < upper <= 100."
        )

    scoring_cfg = ScoringConfig(
        training_range_lower_pct=lower_pct,
        training_range_upper_pct=upper_pct,
        min_similar_comparables=_require_int(score_raw, "min_similar_comparables", label_s),
        comparable_similarity_threshold=_require_float(
            score_raw, "comparable_similarity_threshold", label_s
        ),
        max_estimate_vs_median_ratio_diff=_require_float(
            score_raw, "max_estimate_vs_median_ratio_diff", label_s
        ),
        max_comparable_dispersion=_require_float(
            score_raw, "max_comparable_dispersion", label_s
        ),
        max_conformal_half_width=_require_float(score_raw, "max_conformal_half_width", label_s),
        min_calibration_slice_n=_require_int(score_raw, "min_calibration_slice_n", label_s),
        low_fail_count_threshold=_require_int(score_raw, "low_fail_count_threshold", label_s),
        max_reasons=_require_int(score_raw, "max_reasons", label_s),
    )

    return ReliabilityConfig(comparables=comparables_cfg, scoring=scoring_cfg)


@lru_cache(maxsize=8)
def _load_cached(resolved_path: str) -> ReliabilityConfig:
    path = Path(resolved_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_reliability_config(raw, source_label=str(path))


def load_reliability_config(config_path: str | Path | None = None) -> ReliabilityConfig:
    """Load and cache the ``reliability`` section from ``config.yaml``."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    return _load_cached(str(path.resolve()))
