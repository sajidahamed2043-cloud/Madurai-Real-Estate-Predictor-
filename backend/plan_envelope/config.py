"""Strict loader for ``plan_rules`` in config.yaml."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Optional

import yaml
from pydantic import BaseModel, ConfigDict, Field, field_validator

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"


class PlanRuleEntry(BaseModel):
    """Single planning rule parameter with provenance metadata."""

    model_config = ConfigDict(extra="forbid")

    value: Optional[Decimal] = None
    source_url: Optional[str] = None
    rule_ref: str = Field(..., min_length=1)
    as_of: str = Field(..., min_length=1)
    verified: bool = False

    @field_validator("value")
    @classmethod
    def validate_non_negative(cls, v: Optional[Decimal]) -> Optional[Decimal]:
        if v is not None and v < 0:
            raise ValueError("Rule value cannot be negative.")
        return v


class PlanRulesConfig(BaseModel):
    """Top-level ``plan_rules`` block in config.yaml."""

    model_config = ConfigDict(extra="forbid")

    jurisdiction: str = Field(..., min_length=1)
    portal_url: Optional[str] = None
    verified: bool = False
    front_setback_ft: PlanRuleEntry
    rear_setback_ft: PlanRuleEntry
    side_setback_ft: PlanRuleEntry
    max_fsi: PlanRuleEntry
    max_coverage_pct: PlanRuleEntry
    max_height_ft: PlanRuleEntry


def load_plan_rules_config(config_path: str | Path | None = None) -> PlanRulesConfig:
    """Strictly load and validate ``plan_rules`` from YAML."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("plan_rules"), dict):
        raise ValueError(f"Missing required 'plan_rules' section in {path}")
    return PlanRulesConfig.model_validate(raw["plan_rules"])
