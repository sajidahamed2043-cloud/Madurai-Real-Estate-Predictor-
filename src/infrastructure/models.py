"""SQLAlchemy 2.x ORM models for Madurai infrastructure projects and locality links.

Reuses the shared ``Base`` and Module 2 ``Locality`` model from ``backend/app``
without duplicating the localities table. Uses non-native SQLAlchemy enums with
CHECK constraints so the schema works identically on SQLite and PostgreSQL.
"""

from __future__ import annotations

import datetime
import sys
from enum import Enum
from pathlib import Path
from typing import List, Optional

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    Enum as SAEnum,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

# Ensure the backend package root is importable so we reuse Module 1/2 Base & Locality.
_ROOT_DIR = Path(__file__).resolve().parents[2]
_BACKEND_DIR = _ROOT_DIR / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.models.locality import Locality  # noqa: E402


class ProjectType(str, Enum):
    """Categories of government development and infrastructure projects."""

    ROAD = "road"
    RING_ROAD = "ring_road"
    IT_PARK = "it_park"
    METRO_OR_RAIL = "metro_or_rail"
    BUS_TERMINAL = "bus_terminal"
    HOSPITAL = "hospital"
    SCHOOL = "school"
    MASTER_PLAN_CHANGE = "master_plan_change"
    OTHER = "other"


class ProjectStatus(str, Enum):
    """Lifecycle status of an infrastructure project."""

    PROPOSED = "proposed"
    APPROVED = "approved"
    UNDER_CONSTRUCTION = "under_construction"
    COMPLETED = "completed"
    CANCELLED = "cancelled"


def _utc_now() -> datetime.datetime:
    """Return a timezone-aware UTC timestamp for created_at defaults."""
    return datetime.datetime.now(datetime.timezone.utc)


class InfrastructureProject(Base):
    """Represents a government infrastructure or development project in Madurai."""

    # Dedicated table name avoids colliding with legacy tables on the shared Base.
    __tablename__ = "infra_projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False, index=True)
    project_type: Mapped[ProjectType] = mapped_column(
        SAEnum(
            ProjectType,
            name="m3_project_type_enum",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
            length=32,
        ),
        nullable=False,
        index=True,
    )
    description: Mapped[str] = mapped_column(Text, nullable=False)
    source_authority: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(500), nullable=True)
    status: Mapped[ProjectStatus] = mapped_column(
        SAEnum(
            ProjectStatus,
            name="m3_project_status_enum",
            native_enum=False,
            create_constraint=True,
            validate_strings=True,
            values_callable=lambda enum_cls: [item.value for item in enum_cls],
            length=32,
        ),
        nullable=False,
        index=True,
    )
    announced_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    expected_completion_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_cost_crores: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=_utc_now,
        server_default=func.now(),
    )

    locality_links: Mapped[List["ProjectLocalityLink"]] = relationship(
        "ProjectLocalityLink",
        back_populates="project",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<InfrastructureProject(id={self.id!r}, name={self.name!r}, "
            f"type={self.project_type.value!r}, status={self.status.value!r})>"
        )


class ProjectLocalityLink(Base):
    """Many-to-many association linking an infrastructure project to an impacted locality."""

    __tablename__ = "project_locality_links"
    __table_args__ = (
        UniqueConstraint("project_id", "locality_id", name="uq_project_locality_link"),
        CheckConstraint("distance_km >= 0.0", name="ck_link_distance_non_negative"),
        CheckConstraint(
            "impact_weight >= 0.0 AND impact_weight <= 1.0",
            name="ck_link_impact_weight_bounds",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("infra_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    locality_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("localities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    distance_km: Mapped[float] = mapped_column(Float, nullable=False)
    impact_weight: Mapped[float] = mapped_column(Float, nullable=False)

    # Pass class reference directly because backend/app/models/__init__.py
    # registers another InfrastructureProject on the shared Base.
    project: Mapped["InfrastructureProject"] = relationship(
        InfrastructureProject,
        back_populates="locality_links",
    )
    # One-way relationship to Module 2's Locality so we do not modify Module 2 files.
    locality: Mapped[Locality] = relationship(Locality)

    def __repr__(self) -> str:
        return (
            f"<ProjectLocalityLink(project_id={self.project_id!r}, "
            f"locality_id={self.locality_id!r}, distance_km={self.distance_km:.2f}, "
            f"impact_weight={self.impact_weight:.3f})>"
        )
