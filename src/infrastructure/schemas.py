"""Pydantic v2 schemas for validating seed entries and serializing infrastructure data."""

from __future__ import annotations

import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from src.infrastructure.models import ProjectStatus, ProjectType


class InfrastructureProjectSeed(BaseModel):
    """Schema for validating each entry in data/seed/infrastructure_projects.json."""

    name: str = Field(..., min_length=3, max_length=200)
    project_type: ProjectType
    description: str = Field(..., min_length=10)
    source_authority: str = Field(..., min_length=2, max_length=120)
    source_url: Optional[str] = Field(default=None, max_length=500)
    status: ProjectStatus
    announced_date: datetime.date
    expected_completion_date: Optional[datetime.date] = None
    latitude: float = Field(..., ge=-90.0, le=90.0)
    longitude: float = Field(..., ge=-180.0, le=180.0)
    estimated_cost_crores: Optional[float] = Field(default=None, ge=0.0)
    is_seeded: bool = True
    verified: bool = False
    note: Optional[str] = None

    @field_validator("status", mode="before")
    @classmethod
    def _map_app_stage_to_ml_status(cls, value: object) -> object:
        """Accept app 6-stage names (e.g. 'on_hold') and map to ML 5-stage enum (matching bridge.STAGE_MAP)."""
        if isinstance(value, str):
            norm = value.strip().lower()
            stage_remap = {
                "announced": "proposed",
                "tendered": "proposed",
                "on_hold": "proposed",
            }
            return stage_remap.get(norm, norm)
        return value

    @field_validator("name", "description", "source_authority")
    @classmethod
    def _strip_required_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field must not be blank.")
        return cleaned

    @field_validator("source_url", "note")
    @classmethod
    def _normalize_optional_text(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @model_validator(mode="after")
    def _validate_cross_fields(self) -> "InfrastructureProjectSeed":
        if (
            self.expected_completion_date is not None
            and self.expected_completion_date < self.announced_date
        ):
            raise ValueError(
                f"expected_completion_date ({self.expected_completion_date}) cannot be "
                f"earlier than announced_date ({self.announced_date})."
            )
        if not self.verified and not self.note:
            raise ValueError("Unverified seed entries must include an explanatory 'note'.")
        return self


class InfrastructureProjectRead(BaseModel):
    """Read-only representation of a persisted InfrastructureProject."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    project_type: ProjectType
    description: str
    source_authority: str
    source_url: Optional[str]
    status: ProjectStatus
    announced_date: datetime.date
    expected_completion_date: Optional[datetime.date]
    latitude: float
    longitude: float
    estimated_cost_crores: Optional[float]
    created_at: datetime.datetime


class ProjectLocalityLinkRead(BaseModel):
    """Read-only representation of a ProjectLocalityLink with its project."""

    model_config = ConfigDict(from_attributes=True)

    project_id: int
    locality_id: int
    distance_km: float
    impact_weight: float
    project: InfrastructureProjectRead
