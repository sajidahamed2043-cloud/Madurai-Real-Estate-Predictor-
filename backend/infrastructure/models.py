"""SQLAlchemy model for curated Madurai infrastructure projects.

This module intentionally uses a dedicated table (``infrastructure_seed_projects``)
so that it does not interfere with the legacy infrastructure tables that already
exist in the wider project.  The model is otherwise a normal part of the shared
SQLAlchemy ``Base`` metadata and works with both SQLite (development) and
PostgreSQL (later deployment).
"""

from __future__ import annotations

import datetime
from enum import Enum
from typing import Optional

from sqlalchemy import Boolean, Date, Enum as SQLAlchemyEnum, Float, Integer, String, Text, UniqueConstraint, false, text
from sqlalchemy.orm import Mapped, mapped_column

try:  # Running with ``backend`` on sys.path (the application's normal import style)
    from app.db.base import Base
except ModuleNotFoundError:  # Running with the project root on sys.path
    from backend.app.db.base import Base


class ProjectType(str, Enum):
    """Supported categories of government / public infrastructure projects."""

    ROAD_PROJECT = "road_project"
    RING_ROAD = "ring_road"
    IT_PARK = "it_park"
    MASTER_PLAN_CHANGE = "master_plan_change"
    METRO_OR_RAIL = "metro_or_rail"
    HOSPITAL = "hospital"
    SCHOOL = "school"
    COMMERCIAL_HUB = "commercial_hub"
    OTHER = "other"


class ProjectStatus(str, Enum):
    """Lifecycle status of an infrastructure project."""

    PROPOSED = "proposed"
    APPROVED = "approved"
    UNDER_CONSTRUCTION = "under_construction"
    COMPLETED = "completed"


PROJECT_TYPE_VALUES = tuple(item.value for item in ProjectType)
PROJECT_STATUS_VALUES = tuple(item.value for item in ProjectStatus)


class InfrastructureProject(Base):
    """A curated government development project relevant to Madurai land values."""

    __tablename__ = "infrastructure_seed_projects"
    __table_args__ = (
        UniqueConstraint("name", "locality", name="uq_infra_seed_project_name_locality"),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    project_type: Mapped[ProjectType] = mapped_column(
        SQLAlchemyEnum(
            ProjectType,
            name="infra_seed_project_type",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
            length=32,
        ),
        nullable=False,
        index=True,
    )
    status: Mapped[ProjectStatus] = mapped_column(
        SQLAlchemyEnum(
            ProjectStatus,
            name="infra_seed_project_status",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
            length=32,
        ),
        nullable=False,
        default=ProjectStatus.PROPOSED,
        server_default=text("'proposed'"),
        index=True,
    )

    announced_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    expected_completion_year: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)

    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    locality: Mapped[str] = mapped_column(String(120), nullable=False, index=True)

    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    source_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=false(),
    )
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return (
            f"<InfrastructureProject(id={self.id!r}, name={self.name!r}, "
            f"type={self.project_type!r}, status={self.status!r}, locality={self.locality!r})>"
        )
