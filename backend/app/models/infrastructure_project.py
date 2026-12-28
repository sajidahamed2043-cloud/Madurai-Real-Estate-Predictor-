"""SQLAlchemy ORM models for Madurai infrastructure projects, stage history, and route geometries."""

from __future__ import annotations

import datetime
from typing import List, Optional

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship, validates

from app.db.base import Base
from app.db.city_scope import CityScoped

VALID_STAGES = (
    "announced",
    "tendered",
    "under_construction",
    "completed",
    "cancelled",
    "on_hold",
)

VALID_PROVENANCE_STATUSES = (
    "verified",
    "unverified",
    "assumed",
)

VALID_PROVENANCE_POLICIES = (
    "verified_only",
    "include_unverified",
    "include_assumed",
)

STAGE_PRECEDENCE = {
    "announced": 1,
    "tendered": 2,
    "under_construction": 3,
    "completed": 4,
    "on_hold": 2,
    "cancelled": 0,
}


class InfrastructureProject(CityScoped, Base):
    """Represents a planned, under-construction, or completed infrastructure project in Madurai.

    NOTE: All records created by default are UNVERIFIED CANDIDATE DATA (is_verified=False, is_synthetic=True).
    TODO: Verify details against official sources (DTCP, NHAI, TN Registration Dept, TNRERA).
    """

    __tablename__ = "infrastructure_projects"
    __table_args__ = (UniqueConstraint("city_id", "name", name="uq_infrastructure_project_city_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    # Allowed project types: metro, ring_road, highway, it_park, hospital, airport, bus_terminus, industrial_corridor, education, civic
    project_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    # Current status convenience field (reflects latest historical stage effective as of today)
    status: Mapped[str] = mapped_column(String(32), nullable=False, index=True)

    announced_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    approval_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    construction_start_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    expected_completion_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)
    completed_date: Mapped[Optional[datetime.date]] = mapped_column(Date, nullable=True)

    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    impact_radius_km: Mapped[float] = mapped_column(Float, nullable=False)
    impact_strength: Mapped[float] = mapped_column(Float, nullable=False)  # 0.0 - 1.0 (ASSUMED)

    source_name: Mapped[str] = mapped_column(String(160), nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)

    locality_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("localities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    confidence: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    raw_text: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    is_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )
    # Provenance status: verified, unverified, assumed
    provenance_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="assumed",
        server_default=text("'assumed'"),
        index=True,
    )

    # Route points for linear projects (metro corridors, ring roads, expressways)
    route_points: Mapped[List["ProjectPoint"]] = relationship(
        "ProjectPoint",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ProjectPoint.seq",
    )

    # Effective-dated stage history transitions
    stage_history: Mapped[List["ProjectStageHistory"]] = relationship(
        "ProjectStageHistory",
        back_populates="project",
        cascade="all, delete-orphan",
        order_by="ProjectStageHistory.effective_from",
    )

    @validates("status")
    def validate_status(self, key: str, value: str) -> str:
        if value not in VALID_STAGES:
            raise ValueError(f"Invalid status '{value}'. Must be one of {VALID_STAGES}")
        return value

    @validates("provenance_status")
    def validate_provenance_status(self, key: str, value: str) -> str:
        if value not in VALID_PROVENANCE_STATUSES:
            raise ValueError(
                f"Invalid provenance_status '{value}'. Must be one of {VALID_PROVENANCE_STATUSES}"
            )
        return value

    def record_stage_transition(
        self,
        stage: str,
        effective_from: datetime.date,
        provenance_status: str = "assumed",
        source_name: Optional[str] = None,
        source_url: Optional[str] = None,
        source_ref: Optional[str] = None,
        notes: Optional[str] = None,
        recorded_at: Optional[datetime.datetime] = None,
        current_date: Optional[datetime.date] = None,
    ) -> ProjectStageHistory:
        """Record an effective-dated stage transition and update the current status consistently."""
        if stage not in VALID_STAGES:
            raise ValueError(f"Invalid stage '{stage}'. Must be one of {VALID_STAGES}")
        if provenance_status not in VALID_PROVENANCE_STATUSES:
            raise ValueError(
                f"Invalid provenance_status '{provenance_status}'. Must be one of {VALID_PROVENANCE_STATUSES}"
            )

        for existing in self.stage_history:
            if existing.effective_from == effective_from:
                raise ValueError(
                    f"Conflicting stage transition for project '{self.name}' on {effective_from}: "
                    f"existing='{existing.stage}', new='{stage}'"
                )

        transition = ProjectStageHistory(
            project_id=self.id,
            stage=stage,
            effective_from=effective_from,
            recorded_at=recorded_at or datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
            provenance_status=provenance_status,
            source_name=source_name or self.source_name,
            source_url=source_url,
            source_ref=source_ref,
            notes=notes,
        )
        self.stage_history.append(transition)

        # Update current-state convenience field only if transition is active as of current_date (default today)
        eval_today = current_date or datetime.date.today()
        eligible_past = [t for t in self.stage_history if t.effective_from <= eval_today]
        if eligible_past:
            latest_past = max(
                eligible_past,
                key=lambda t: (t.effective_from, STAGE_PRECEDENCE.get(t.stage, 0), t.id or 0),
            )
            self.status = latest_past.stage

        return transition

    def resolve_stage_as_of(
        self,
        as_of_date: datetime.date,
        policy: str = "verified_only",
    ) -> Optional[ProjectStageHistory]:
        """Resolve the effective stage as of `as_of_date` under `policy`.

        Returns None if no eligible stage transition exists on or before as_of_date.
        Future transitions never affect a past query.
        """
        if policy not in VALID_PROVENANCE_POLICIES:
            raise ValueError(
                f"Invalid policy '{policy}'. Must be one of {VALID_PROVENANCE_POLICIES}"
            )

        # Check project-level provenance eligibility
        if policy == "verified_only" and self.provenance_status != "verified":
            return None
        if policy == "include_unverified" and self.provenance_status == "assumed":
            return None

        eligible_transitions: List[ProjectStageHistory] = []
        for t in self.stage_history:
            if t.effective_from <= as_of_date:
                if policy == "verified_only" and t.provenance_status != "verified":
                    continue
                if policy == "include_unverified" and t.provenance_status == "assumed":
                    continue
                eligible_transitions.append(t)

        if not eligible_transitions:
            return None

        return max(
            eligible_transitions,
            key=lambda t: (t.effective_from, STAGE_PRECEDENCE.get(t.stage, 0), t.id or 0),
        )

    def __repr__(self) -> str:
        return (
            f"<InfrastructureProject(id={self.id!r}, name={self.name!r}, "
            f"type={self.project_type!r}, status={self.status!r}, provenance={self.provenance_status!r})>"
        )


class ProjectStageHistory(Base):
    """Effective-dated lifecycle stage transition history for an infrastructure project."""

    __tablename__ = "project_stage_histories"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("infrastructure_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Stage vocabulary: announced, tendered, under_construction, completed, cancelled, on_hold
    stage: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    effective_from: Mapped[datetime.date] = mapped_column(Date, nullable=False, index=True)
    recorded_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        server_default=func.now(),
    )
    # Transition provenance status: verified, unverified, assumed
    provenance_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="assumed",
        server_default=text("'assumed'"),
        index=True,
    )

    source_name: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    source_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True)
    source_ref: Mapped[Optional[str]] = mapped_column(String(160), nullable=True)
    notes: Mapped[Optional[str]] = mapped_column(Text, nullable=True)

    __table_args__ = (
        UniqueConstraint("project_id", "effective_from", name="uq_project_stage_effective_date"),
    )

    project: Mapped["InfrastructureProject"] = relationship(
        "app.models.infrastructure_project.InfrastructureProject",
        back_populates="stage_history",
    )

    @validates("stage")
    def validate_stage(self, key: str, value: str) -> str:
        if value not in VALID_STAGES:
            raise ValueError(f"Invalid stage '{value}'. Must be one of {VALID_STAGES}")
        return value

    @validates("provenance_status")
    def validate_provenance_status(self, key: str, value: str) -> str:
        if value not in VALID_PROVENANCE_STATUSES:
            raise ValueError(
                f"Invalid provenance_status '{value}'. Must be one of {VALID_PROVENANCE_STATUSES}"
            )
        return value

    def __repr__(self) -> str:
        return (
            f"<ProjectStageHistory(project_id={self.project_id!r}, stage={self.stage!r}, "
            f"effective_from={self.effective_from!r}, provenance={self.provenance_status!r})>"
        )


class ProjectPoint(Base):
    """Child route waypoint for linear infrastructure projects (e.g. metro lines, ring roads)."""

    __tablename__ = "project_points"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    project_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("infrastructure_projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)

    project: Mapped["InfrastructureProject"] = relationship(
        "app.models.infrastructure_project.InfrastructureProject",
        back_populates="route_points",
    )

    def __repr__(self) -> str:
        return (
            f"<ProjectPoint(project_id={self.project_id!r}, seq={self.seq!r}, "
            f"lat={self.latitude!r}, lon={self.longitude!r})>"
        )
