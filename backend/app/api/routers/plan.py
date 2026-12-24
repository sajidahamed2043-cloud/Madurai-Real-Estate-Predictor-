"""FastAPI router for Phase 13a TNCDBR 2019 Rule 35 rectangular house-plan envelope."""

from __future__ import annotations

from decimal import Decimal
from typing import Any, Literal, Optional

from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel, ConfigDict, Field

from backend.plan_envelope.config import AreaType, load_plan_rules_config
from backend.plan_envelope.service import AMENDMENT_NOTE, DISCLAIMER_TEXT, compute_plan_envelope

router = APIRouter(prefix="/plan", tags=["plan"])


class PlanEnvelopeRequest(BaseModel):
    """Strict input schema for POST /api/v1/plan/envelope."""

    model_config = ConfigDict(extra="forbid")

    plot_width_ft: Decimal = Field(..., gt=0)
    plot_depth_ft: Decimal = Field(..., gt=0)
    road_side: Literal["north", "south", "east", "west"]
    road_width_ft: Decimal = Field(..., gt=0)
    floors: int = Field(..., ge=1, le=20)
    area_type: AreaType = "other"
    building_height_m: Optional[Decimal] = Field(default=None, gt=0)
    dwellings: int = Field(default=1, ge=1, le=500)
    user_front_setback_ft: Optional[Decimal] = Field(default=None, ge=0)
    user_rear_setback_ft: Optional[Decimal] = Field(default=None, ge=0)
    user_left_setback_ft: Optional[Decimal] = Field(default=None, ge=0)
    user_right_setback_ft: Optional[Decimal] = Field(default=None, ge=0)


@router.get("/rules")
def get_plan_rules() -> dict[str, Any]:
    """Return configured TNCDBR 2019 Rule 35 conditional lookup tables."""
    rules = load_plan_rules_config()
    return {
        "disclaimer": DISCLAIMER_TEXT,
        "amendment_note": AMENDMENT_NOTE,
        **rules.model_dump(mode="json"),
    }


@router.post("/envelope")
def post_plan_envelope(payload: PlanEnvelopeRequest) -> dict[str, Any]:
    """Compute rectangular buildable envelope with Decimal arithmetic and ft/m display."""
    rules = load_plan_rules_config()
    try:
        return compute_plan_envelope(
            plot_width_ft=payload.plot_width_ft,
            plot_depth_ft=payload.plot_depth_ft,
            road_side=payload.road_side,
            road_width_ft=payload.road_width_ft,
            floors=payload.floors,
            rules=rules,
            area_type=payload.area_type,
            building_height_m=payload.building_height_m,
            dwellings=payload.dwellings,
            user_front_setback_ft=payload.user_front_setback_ft,
            user_rear_setback_ft=payload.user_rear_setback_ft,
            user_left_setback_ft=payload.user_left_setback_ft,
            user_right_setback_ft=payload.user_right_setback_ft,
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
