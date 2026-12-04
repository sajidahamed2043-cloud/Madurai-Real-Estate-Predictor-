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
class LiveScraperConfig:
    """Validated settings for the polite live government notice scraper."""

    source_name: str = "madurai.nic.in"
    user_agent: str = (
        "MaduraiLandIntelligenceBot/0.1 "
        "(+https://github.com/sajidahamed2043-cloud/Madurai-Real-Estate-Predictor-)"
    )
    timeout_seconds: float = 15.0
    min_delay_seconds: float = 1.0
    min_run_interval_seconds: int = 300
    respect_robots_txt: bool = True
    extract_pdf_text: bool = True
    max_pdf_bytes: int = 2_097_152
    category_urls: tuple[str, ...] = (
        "https://madurai.nic.in/notice_category/announcements/",
        "https://madurai.nic.in/notice_category/tenders/",
    )
    relevance_keywords: tuple[str, ...] = (
        "road",
        "bridge",
        "flyover",
        "metro",
        "hospital",
        "bus stand",
        "bus terminus",
        "drainage",
        "sewerage",
        "water supply",
        "railway",
        "industrial",
        "it park",
        "airport",
        "highway",
        "ring road",
        "bypass",
        "substation",
        "infrastructure",
        "smart city",
        "civic",
        "construction",
        "widening",
        "corridor",
    )
    project_intent_keywords: tuple[str, ...] = (
        "construction",
        "construct",
        "proposed",
        "upgrade",
        "expansion",
        "widening",
        "new",
        "tender",
        "laying",
        "development",
        "inauguration",
    )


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


def load_live_scraper_config(config_path: str | Path | None = None) -> LiveScraperConfig:
    """Load and validate the ``live_scraper`` section from ``config.yaml``."""
    resolved_config_path = (
        Path(config_path).resolve() if config_path is not None else DEFAULT_CONFIG_PATH
    )
    if not resolved_config_path.exists():
        raise FileNotFoundError(f"Configuration file not found: {resolved_config_path}")

    raw_data = yaml.safe_load(resolved_config_path.read_text(encoding="utf-8"))
    if not isinstance(raw_data, dict):
        raise ValueError(f"Configuration file {resolved_config_path} must contain a YAML mapping.")

    section = raw_data.get("live_scraper")
    if section is None:
        return LiveScraperConfig()
    if not isinstance(section, dict):
        raise ValueError(
            f"Invalid 'live_scraper' section in {resolved_config_path}: expected a YAML mapping."
        )

    defaults = LiveScraperConfig()
    source_name = str(section.get("source_name", defaults.source_name)).strip() or defaults.source_name
    user_agent = str(section.get("user_agent", defaults.user_agent)).strip() or defaults.user_agent
    timeout_seconds = _validate_positive_float(
        section.get("timeout_seconds", defaults.timeout_seconds),
        "live_scraper.timeout_seconds",
    )
    min_delay_raw = section.get("min_delay_seconds", defaults.min_delay_seconds)
    if isinstance(min_delay_raw, bool) or not isinstance(min_delay_raw, (int, float)) or float(min_delay_raw) < 0.0:
        raise ValueError("live_scraper.min_delay_seconds must be a number >= 0.0.")
    min_delay_seconds = float(min_delay_raw)

    min_run_raw = section.get("min_run_interval_seconds", defaults.min_run_interval_seconds)
    if isinstance(min_run_raw, bool) or not isinstance(min_run_raw, int) or min_run_raw < 0:
        raise ValueError("live_scraper.min_run_interval_seconds must be a non-negative integer.")

    respect_robots_txt = bool(section.get("respect_robots_txt", defaults.respect_robots_txt))
    extract_pdf_text = bool(section.get("extract_pdf_text", defaults.extract_pdf_text))

    max_pdf_bytes_raw = section.get("max_pdf_bytes", defaults.max_pdf_bytes)
    if isinstance(max_pdf_bytes_raw, bool) or not isinstance(max_pdf_bytes_raw, int) or max_pdf_bytes_raw < 0:
        raise ValueError("live_scraper.max_pdf_bytes must be a non-negative integer.")

    raw_urls = section.get("category_urls", list(defaults.category_urls))
    if not isinstance(raw_urls, list) or not all(isinstance(u, str) and u.strip() for u in raw_urls):
        raise ValueError("live_scraper.category_urls must be a list of non-empty URL strings.")
    category_urls = tuple(u.strip() for u in raw_urls)

    raw_keywords = section.get("relevance_keywords", list(defaults.relevance_keywords))
    if not isinstance(raw_keywords, list) or not all(
        isinstance(k, str) and k.strip() for k in raw_keywords
    ):
        raise ValueError("live_scraper.relevance_keywords must be a list of non-empty strings.")
    relevance_keywords = tuple(k.strip().lower() for k in raw_keywords)

    raw_intent = section.get("project_intent_keywords", list(defaults.project_intent_keywords))
    if not isinstance(raw_intent, list) or not all(
        isinstance(k, str) and k.strip() for k in raw_intent
    ):
        raise ValueError("live_scraper.project_intent_keywords must be a list of non-empty strings.")
    project_intent_keywords = tuple(k.strip().lower() for k in raw_intent)

    return LiveScraperConfig(
        source_name=source_name,
        user_agent=user_agent,
        timeout_seconds=timeout_seconds,
        min_delay_seconds=min_delay_seconds,
        min_run_interval_seconds=min_run_raw,
        respect_robots_txt=respect_robots_txt,
        extract_pdf_text=extract_pdf_text,
        max_pdf_bytes=max_pdf_bytes_raw,
        category_urls=category_urls,
        relevance_keywords=relevance_keywords,
        project_intent_keywords=project_intent_keywords,
    )
