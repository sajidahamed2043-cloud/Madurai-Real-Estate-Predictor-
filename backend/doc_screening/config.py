"""Configuration loader for rule-based patta/chitta consistency screening."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


@dataclass(frozen=True)
class DocScreeningConfig:
    """Validated configuration for patta/chitta consistency screening."""

    fuzzy_locality_threshold: float
    short_locality_max_chars: int
    short_locality_fuzzy_threshold: float
    area_tolerance_pct: float
    unit_to_sqft_factors: dict[str, float]
    survey_number_pattern: str
    required_fields: tuple[str, ...]
    land_classification_map: dict[str, str]


def parse_doc_screening_config(
    raw: Mapping[str, Any],
    source_label: str = "config",
) -> DocScreeningConfig:
    """Parse and validate the ``doc_screening`` section from a raw config mapping."""
    sec = raw.get("doc_screening")
    if not isinstance(sec, Mapping):
        raise ValueError(f"Missing or invalid 'doc_screening' section in {source_label}.")

    def _req_float(key: str) -> float:
        if key not in sec or isinstance(sec[key], bool) or not isinstance(sec[key], (int, float)):
            raise ValueError(f"Invalid or missing numeric key 'doc_screening.{key}' in {source_label}.")
        return float(sec[key])

    fuzzy_threshold = _req_float("fuzzy_locality_threshold")
    if not (0.0 <= fuzzy_threshold <= 100.0):
        raise ValueError("fuzzy_locality_threshold must be between 0 and 100.")

    raw_short_max = sec.get("short_locality_max_chars")
    if isinstance(raw_short_max, bool) or not isinstance(raw_short_max, int) or raw_short_max < 1:
        raise ValueError(
            f"Invalid or missing integer key 'doc_screening.short_locality_max_chars' in {source_label}."
        )
    short_threshold = _req_float("short_locality_fuzzy_threshold")
    if not (0.0 <= short_threshold <= 100.0):
        raise ValueError("short_locality_fuzzy_threshold must be between 0 and 100.")

    area_tol = _req_float("area_tolerance_pct")
    if area_tol < 0.0:
        raise ValueError("area_tolerance_pct must be non-negative.")

    raw_factors = sec.get("unit_to_sqft_factors")
    if not isinstance(raw_factors, Mapping) or not raw_factors:
        raise ValueError(f"Missing 'doc_screening.unit_to_sqft_factors' in {source_label}.")
    unit_factors: dict[str, float] = {}
    for k, v in raw_factors.items():
        if isinstance(v, bool) or not isinstance(v, (int, float)) or float(v) <= 0.0:
            raise ValueError(f"Invalid unit conversion factor for '{k}': {v!r}")
        unit_factors[str(k).strip().lower()] = float(v)

    survey_pattern = sec.get("survey_number_pattern")
    if not isinstance(survey_pattern, str) or not survey_pattern.strip():
        raise ValueError(f"Missing 'doc_screening.survey_number_pattern' in {source_label}.")

    req_fields_raw = sec.get("required_fields")
    if not isinstance(req_fields_raw, list) or not req_fields_raw:
        raise ValueError(f"Missing 'doc_screening.required_fields' in {source_label}.")
    required_fields = tuple(str(f).strip() for f in req_fields_raw if str(f).strip())

    raw_lc_map = sec.get("land_classification_map")
    if not isinstance(raw_lc_map, Mapping) or not raw_lc_map:
        raise ValueError(f"Missing 'doc_screening.land_classification_map' in {source_label}.")
    lc_map = {
        str(k).strip().lower(): str(v).strip().lower()
        for k, v in raw_lc_map.items()
        if str(k).strip() and str(v).strip()
    }

    return DocScreeningConfig(
        fuzzy_locality_threshold=fuzzy_threshold,
        short_locality_max_chars=int(raw_short_max),
        short_locality_fuzzy_threshold=short_threshold,
        area_tolerance_pct=area_tol,
        unit_to_sqft_factors=unit_factors,
        survey_number_pattern=survey_pattern,
        required_fields=required_fields,
        land_classification_map=lc_map,
    )


@lru_cache(maxsize=8)
def _load_cached(resolved_path: str) -> DocScreeningConfig:
    path = Path(resolved_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_doc_screening_config(raw, source_label=str(path))


def load_doc_screening_config(config_path: str | Path | None = None) -> DocScreeningConfig:
    """Load and cache the ``doc_screening`` section from ``config.yaml``."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    return _load_cached(str(path.resolve()))
