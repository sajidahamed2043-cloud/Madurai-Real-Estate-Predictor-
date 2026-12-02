"""Typed configuration loader with validation for Module 3 infrastructure intelligence."""

from __future__ import annotations

import math
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


@dataclass(frozen=True)
class ImpactDefaults:
    """ASSUMED default spatial impact parameters applied when promoting a notice."""

    impact_radius_km: float = 1.0
    impact_strength: float = 0.3


@dataclass(frozen=True)
class InfraBridgeConfig:
    """Validated settings for bridging approved notices into ML-side infra tables."""

    include_approved_notices: bool = False
    # ASSUMED default impact weight for bridged locality-centroid links.
    impact_weight: float = 0.3
    blocked_url_hosts: tuple[str, ...] = ("example.madurai.gov.in", "example.invalid")


@dataclass(frozen=True)
class InfrastructureIntelligenceConfig:
    """Validated settings for the infrastructure intelligence pipeline."""

    confidence_threshold: float
    fixtures_dir: Path
    locality_aliases_path: Path
    impact_defaults: ImpactDefaults = ImpactDefaults()


def _resolve_path(raw_value: Any, field_name: str, base_dir: Path) -> Path:
    if not isinstance(raw_value, str) or not raw_value.strip():
        raise ValueError(f"infrastructure_intelligence.{field_name} must be a non-empty string path.")
    candidate = Path(raw_value.strip())
    if not candidate.is_absolute():
        candidate = (base_dir / candidate).resolve()
    return candidate


def _validate_unit_float(raw_value: Any, field_name: str) -> float:
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        raise ValueError(f"{field_name} must be a number in [0.0, 1.0].")
    value = float(raw_value)
    if not math.isfinite(value) or not (0.0 <= value <= 1.0):
        raise ValueError(f"{field_name} must be between 0.0 and 1.0, got {value!r}.")
    return value


def _validate_positive_float(raw_value: Any, field_name: str) -> float:
    if isinstance(raw_value, bool) or not isinstance(raw_value, (int, float)):
        raise ValueError(f"{field_name} must be a positive number.")
    value = float(raw_value)
    if not math.isfinite(value) or value <= 0.0:
        raise ValueError(f"{field_name} must be > 0.0, got {value!r}.")
    return value


def _parse_impact_defaults(raw_section: Any) -> ImpactDefaults:
    if raw_section is None:
        return ImpactDefaults()
    if not isinstance(raw_section, dict):
        raise ValueError("infrastructure_intelligence.impact_defaults must be a YAML mapping.")
    radius = _validate_positive_float(
        raw_section.get("impact_radius_km", 1.0),
        "infrastructure_intelligence.impact_defaults.impact_radius_km",
    )
    strength = _validate_unit_float(
        raw_section.get("impact_strength", 0.3),
        "infrastructure_intelligence.impact_defaults.impact_strength",
    )
    return ImpactDefaults(impact_radius_km=radius, impact_strength=strength)


def load_config(config_path: str | Path | None = None) -> InfrastructureIntelligenceConfig:
    """Load and validate the ``infrastructure_intelligence`` section from ``config.yaml``."""
    resolved_config_path = Path(config_path).resolve() if config_path is not None else DEFAULT_CONFIG_PATH
    if not resolved_config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {resolved_config_path}")

    raw_data = yaml.safe_load(resolved_config_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, dict):
        raise ValueError(f"Configuration file {resolved_config_path} must contain a YAML mapping.")

    section = raw_data.get("infrastructure_intelligence")
    if not isinstance(section, dict):
        raise ValueError(
            f"Missing or invalid 'infrastructure_intelligence' section in {resolved_config_path}."
        )

    base_dir = resolved_config_path.parent
    confidence_threshold = _validate_unit_float(
        section.get("confidence_threshold"),
        "infrastructure_intelligence.confidence_threshold",
    )
    fixtures_dir = _resolve_path(section.get("fixtures_dir"), "fixtures_dir", base_dir)
    locality_aliases_path = _resolve_path(
        section.get("locality_aliases_path"),
        "locality_aliases_path",
        base_dir,
    )
    impact_defaults = _parse_impact_defaults(section.get("impact_defaults"))

    return InfrastructureIntelligenceConfig(
        confidence_threshold=confidence_threshold,
        fixtures_dir=fixtures_dir,
        locality_aliases_path=locality_aliases_path,
        impact_defaults=impact_defaults,
    )


def load_bridge_config(config_path: str | Path | None = None) -> InfraBridgeConfig:
    """Load and validate the ``infra_bridge`` section from ``config.yaml``."""
    resolved_config_path = (
        Path(config_path).resolve() if config_path is not None else DEFAULT_CONFIG_PATH
    )
    if not resolved_config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {resolved_config_path}")

    raw_data = yaml.safe_load(resolved_config_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, dict):
        raise ValueError(f"Configuration file {resolved_config_path} must contain a YAML mapping.")

    section = raw_data.get("infra_bridge")
    if section is None:
        return InfraBridgeConfig()
    if not isinstance(section, dict):
        raise ValueError(
            f"Invalid 'infra_bridge' section in {resolved_config_path}: expected a YAML mapping."
        )

    raw_flag = section.get("include_approved_notices", False)
    if not isinstance(raw_flag, bool):
        raise ValueError(
            "infra_bridge.include_approved_notices must be a boolean (true/false), "
            f"got {raw_flag!r}."
        )

    impact_weight = _validate_unit_float(
        section.get("impact_weight", 0.3),
        "infra_bridge.impact_weight",
    )

    raw_blocked = section.get(
        "blocked_url_hosts",
        ["example.madurai.gov.in", "example.invalid"],
    )
    if not isinstance(raw_blocked, list) or not all(
        isinstance(item, str) and item.strip() for item in raw_blocked
    ):
        raise ValueError(
            "infra_bridge.blocked_url_hosts must be a list of non-empty host strings."
        )
    blocked_url_hosts = tuple(item.strip().lower().rstrip(".") for item in raw_blocked)

    return InfraBridgeConfig(
        include_approved_notices=raw_flag,
        impact_weight=impact_weight,
        blocked_url_hosts=blocked_url_hosts,
    )
