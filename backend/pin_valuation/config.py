"""Configuration loader for pin-based valuation bounding box and thresholds."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


@dataclass(frozen=True)
class PinBBox:
    """Inclusive latitude/longitude bounding box for supported Madurai area."""

    lat_min: float
    lat_max: float
    lng_min: float
    lng_max: float


@dataclass(frozen=True)
class PinValuationConfig:
    """Validated config for pin valuation."""

    bbox: PinBBox
    max_assign_km: float
    max_value_km: float
    default_road_width_ft: float
    coord_round_decimals: int


def _req_float(mapping: Mapping[str, Any], key: str, ctx: str) -> float:
    if key not in mapping or isinstance(mapping[key], bool) or not isinstance(mapping[key], (int, float)):
        raise ValueError(f"Missing or invalid numeric key '{key}' in {ctx}.")
    return float(mapping[key])


def parse_pin_valuation_config(
    raw: Mapping[str, Any],
    source_label: str = "config",
) -> PinValuationConfig:
    sec = raw.get("pin_valuation")
    if not isinstance(sec, Mapping):
        raise ValueError(f"Missing or invalid 'pin_valuation' section in {source_label}.")
    bbox_raw = sec.get("bbox")
    if not isinstance(bbox_raw, Mapping):
        raise ValueError(f"Missing 'pin_valuation.bbox' in {source_label}.")

    lat_min = _req_float(bbox_raw, "lat_min", f"{source_label}.pin_valuation.bbox")
    lat_max = _req_float(bbox_raw, "lat_max", f"{source_label}.pin_valuation.bbox")
    lng_min = _req_float(bbox_raw, "lng_min", f"{source_label}.pin_valuation.bbox")
    lng_max = _req_float(bbox_raw, "lng_max", f"{source_label}.pin_valuation.bbox")
    if not (lat_min < lat_max and lng_min < lng_max):
        raise ValueError("Invalid bbox: require lat_min < lat_max and lng_min < lng_max.")

    max_assign_km = _req_float(sec, "max_assign_km", f"{source_label}.pin_valuation")
    if max_assign_km <= 0.0:
        raise ValueError(f"max_assign_km must be > 0; got {max_assign_km}.")

    max_value_km = _req_float(sec, "max_value_km", f"{source_label}.pin_valuation")
    if max_value_km < max_assign_km:
        raise ValueError(
            f"max_value_km ({max_value_km}) must be >= max_assign_km ({max_assign_km})."
        )

    default_road = _req_float(sec, "default_road_width_ft", f"{source_label}.pin_valuation")
    if default_road <= 0.0:
        raise ValueError(f"default_road_width_ft must be > 0; got {default_road}.")

    raw_dec = sec.get("coord_round_decimals")
    if isinstance(raw_dec, bool) or not isinstance(raw_dec, int) or raw_dec < 0 or raw_dec > 6:
        raise ValueError(f"coord_round_decimals must be an integer in [0, 6]; got {raw_dec!r}.")

    return PinValuationConfig(
        bbox=PinBBox(lat_min=lat_min, lat_max=lat_max, lng_min=lng_min, lng_max=lng_max),
        max_assign_km=max_assign_km,
        max_value_km=max_value_km,
        default_road_width_ft=default_road,
        coord_round_decimals=int(raw_dec),
    )


@lru_cache(maxsize=8)
def _load_cached(resolved_path: str) -> PinValuationConfig:
    path = Path(resolved_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_pin_valuation_config(raw, source_label=str(path))


def load_pin_valuation_config(config_path: str | Path | None = None) -> PinValuationConfig:
    """Load and cache the ``pin_valuation`` section from ``config.yaml``."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    return _load_cached(str(path.resolve()))
