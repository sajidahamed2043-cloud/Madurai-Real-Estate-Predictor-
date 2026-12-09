"""Configuration loader for real-world asking-price evaluation harness."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


@dataclass(frozen=True)
class EvaluationConfig:
    """Validated config for asking-price validation and real-world check reporting."""

    min_rows_for_real_claim: int
    min_rows_per_group: int
    max_asking_per_sqft_outlier_factor: float
    default_road_width_ft: float
    fuzzy_locality_threshold: float
    personal_column_keywords: tuple[str, ...]


def parse_evaluation_config(
    raw: Mapping[str, Any],
    source_label: str = "config",
) -> EvaluationConfig:
    sec = raw.get("evaluation")
    if not isinstance(sec, Mapping):
        raise ValueError(f"Missing or invalid 'evaluation' section in {source_label}.")

    min_claim = int(sec["min_rows_for_real_claim"])
    min_group = int(sec["min_rows_per_group"])
    outlier_factor = float(sec["max_asking_per_sqft_outlier_factor"])
    default_road = float(sec["default_road_width_ft"])
    fuzzy_thr = float(sec["fuzzy_locality_threshold"])
    kw_raw = sec.get("personal_column_keywords") or []
    if min_claim < 1 or min_group < 1 or outlier_factor <= 1.0 or default_road <= 0.0:
        raise ValueError(f"Invalid numeric threshold in {source_label}.evaluation.")
    if not (0.0 <= fuzzy_thr <= 100.0):
        raise ValueError("evaluation.fuzzy_locality_threshold must be in [0, 100].")

    keywords = tuple(str(k).strip().lower() for k in kw_raw if str(k).strip())
    return EvaluationConfig(
        min_rows_for_real_claim=min_claim,
        min_rows_per_group=min_group,
        max_asking_per_sqft_outlier_factor=outlier_factor,
        default_road_width_ft=default_road,
        fuzzy_locality_threshold=fuzzy_thr,
        personal_column_keywords=keywords,
    )


@lru_cache(maxsize=8)
def _load_cached(resolved_path: str) -> EvaluationConfig:
    path = Path(resolved_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_evaluation_config(raw, source_label=str(path))


def load_evaluation_config(config_path: str | Path | None = None) -> EvaluationConfig:
    """Load and cache the ``evaluation`` section from ``config.yaml``."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    return _load_cached(str(path.resolve()))
