"""Strict loader for conditional TNCDBR 2019 Rule 35 tables in config.yaml."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path
from typing import Literal, Optional

import yaml
from pydantic import BaseModel, ConfigDict, Field

PROJECT_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_CONFIG_PATH = PROJECT_ROOT / "config.yaml"

AreaType = Literal["cba", "ews", "other"]


class RuleProvenance(BaseModel):
    """Source metadata attached to every conditional table row."""

    model_config = ConfigDict(extra="forbid")

    page: int = Field(..., ge=1)
    table: str = Field(..., min_length=1)
    document_date: str = Field(..., min_length=1)
    verified: bool = False


class ScalarRule(RuleProvenance):
    value: Optional[Decimal] = None


class AreaLimitRow(RuleProvenance):
    area_type: AreaType
    min_road_width_m: Decimal
    max_road_width_m: Optional[Decimal] = None
    max_height_m: Decimal
    max_dwellings: int


class FrontSetbackRow(RuleProvenance):
    area_type: Optional[AreaType] = None
    min_road_width_m: Decimal
    min_exclusive: bool = False
    max_road_width_m: Optional[Decimal] = None
    setback_m: Decimal


class SideSetbackRow(RuleProvenance):
    area_type: AreaType
    min_height_m: Optional[Decimal] = None
    height_min_exclusive: bool = False
    max_height_m: Decimal
    min_plot_width_m: Optional[Decimal] = None
    width_min_exclusive: bool = False
    max_plot_width_m: Optional[Decimal] = None
    setback_m: Decimal
    sides_count: int = Field(..., ge=0, le=2)


class RearSetbackRow(RuleProvenance):
    area_type: AreaType
    min_height_m: Optional[Decimal] = None
    height_min_exclusive: bool = False
    max_height_m: Decimal
    setback_m: Decimal


class Table35A(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    max_dwellings: int
    fsi: ScalarRule
    max_coverage_pct: ScalarRule
    area_limits: list[AreaLimitRow]
    front_setbacks: list[FrontSetbackRow]
    side_setbacks: list[SideSetbackRow]
    rear_setbacks: list[RearSetbackRow]


class Table35B(BaseModel):
    model_config = ConfigDict(extra="forbid")

    description: str
    min_dwellings_exclusive: int
    min_road_width_m: Decimal
    max_height_m: Decimal
    fsi: ScalarRule
    max_coverage_pct: ScalarRule
    front_setbacks: list[FrontSetbackRow]
    side_and_rear_setbacks: list[SideSetbackRow]


class PlanRulesConfig(BaseModel):
    """Top-level ``plan_rules`` conditional lookup tables from TNCDBR 2019."""

    model_config = ConfigDict(extra="forbid")

    jurisdiction: str = Field(..., min_length=1)
    source_url: str = Field(..., min_length=1)
    document_date: str = Field(..., min_length=1)
    verified: bool = False
    table_35_1_a: Table35A
    table_35_1_b: Table35B


def load_plan_rules_config(config_path: str | Path | None = None) -> PlanRulesConfig:
    """Strictly load and validate ``plan_rules`` from YAML."""
    path = Path(config_path) if config_path is not None else DEFAULT_CONFIG_PATH
    if not path.exists():
        raise FileNotFoundError(f"Configuration file not found: {path}")
    raw = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict) or not isinstance(raw.get("plan_rules"), dict):
        raise ValueError(f"Missing required 'plan_rules' section in {path}")
    return PlanRulesConfig.model_validate(raw["plan_rules"])
