"""Configuration loader for printable valuation report disclaimers and limitations."""

from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any, Mapping

import yaml

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


@dataclass(frozen=True)
class ReportConfig:
    """Validated config for report metadata, disclaimers, and limitations."""

    reliability_thresholds_version: str
    disclaimers: tuple[str, ...]
    limitations: tuple[str, ...]


def parse_report_config(
    raw: Mapping[str, Any],
    source_label: str = "config",
) -> ReportConfig:
    sec = raw.get("report")
    if not isinstance(sec, Mapping):
        raise ValueError(f"Missing or invalid 'report' section in {source_label}.")

    rel_ver = str(sec.get("reliability_thresholds_version") or "").strip()
    if not rel_ver:
        raise ValueError(f"Missing 'report.reliability_thresholds_version' in {source_label}.")

    raw_disc = sec.get("disclaimers")
    if not isinstance(raw_disc, list) or not raw_disc:
        raise ValueError(f"Missing 'report.disclaimers' list in {source_label}.")
    disclaimers = tuple(str(x).strip() for x in raw_disc if str(x).strip())

    raw_lim = sec.get("limitations")
    if not isinstance(raw_lim, list) or not raw_lim:
        raise ValueError(f"Missing 'report.limitations' list in {source_label}.")
    limitations = tuple(str(x).strip() for x in raw_lim if str(x).strip())

    return ReportConfig(
        reliability_thresholds_version=rel_ver,
        disclaimers=disclaimers,
        limitations=limitations,
    )


@lru_cache(maxsize=8)
def _load_cached(resolved_path: str) -> ReportConfig:
    path = Path(resolved_path)
    if not path.is_file():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return parse_report_config(raw, source_label=str(path))


def load_report_config(config_path: str | Path | None = None) -> ReportConfig:
    """Load and cache the ``report`` section from ``config.yaml``."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    return _load_cached(str(path.resolve()))
