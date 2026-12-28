"""SQLAlchemy 2.x staging model (NoticeRecord) and enums for Module 3 notice ingestion.

Canonical approved projects live in ``app.models.infrastructure_project.InfrastructureProject``
(table ``infrastructure_projects``). This module defines ONLY the staging review-queue model
``NoticeRecord`` mapped to ``infrastructure_notices`` on the shared ``Base``.
"""

from __future__ import annotations

import datetime
import sys
from enum import Enum
from pathlib import Path
from typing import Optional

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
from sqlalchemy.orm import Mapped, mapped_column, relationship

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.db.city_scope import CityScoped
from app.models.infrastructure_project import VALID_STAGES  # noqa: E402
from app.models.locality import Locality  # noqa: E402


class ProjectType(str, Enum):
    """Union of canonical infrastructure_projects types and Module 3 extractor extras."""

    # Canonical app model types (unchanged)
    METRO = "metro"
    RING_ROAD = "ring_road"
    HIGHWAY = "highway"
    IT_PARK = "it_park"
    HOSPITAL = "hospital"
    AIRPORT = "airport"
    BUS_TERMINUS = "bus_terminus"
    INDUSTRIAL_CORRIDOR = "industrial_corridor"
    EDUCATION = "education"
    CIVIC = "civic"
    # Module 3 extractor extras
    FLYOVER = "flyover"
    ROAD_WIDENING = "road_widening"
    RAILWAY = "railway"
    WATER_SUPPLY = "water_supply"
    DRAINAGE = "drainage"
    OTHER = "other"


class ProjectStatus(str, Enum):
    """Canonical stage vocabulary matching app.models.infrastructure_project.VALID_STAGES."""

    ANNOUNCED = "announced"
    TENDERED = "tendered"
    UNDER_CONSTRUCTION = "under_construction"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    ON_HOLD = "on_hold"


assert tuple(s.value for s in ProjectStatus) == VALID_STAGES


class ReviewStatus(str, Enum):
    """Human-in-the-loop review state for staged notices."""

    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class NoticeRecord(CityScoped, Base):
    """Staged infrastructure notice awaiting human review in ``infrastructure_notices``."""

    __tablename__ = "infrastructure_notices"
    __table_args__ = (
        UniqueConstraint(
            "city_id",
            "source_url",
            "title",
            name="uq_infrastructure_notices_source_url_title",
        ),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    title: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    project_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    status: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    locality_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("localities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    source_name: Mapped[str] = mapped_column(String(160), nullable=False, default="fixture")
    source_url: Mapped[Optional[str]] = mapped_column(String(255), nullable=True, index=True)
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    confidence: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    review_status: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default=ReviewStatus.PENDING.value,
        server_default=text("'pending'"),
        index=True,
    )
    extracted_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        server_default=func.now(),
    )
    published_date: Mapped[Optional[datetime.date]] = mapped_column(
        Date,
        nullable=True,
    )
    is_sample: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )

    locality: Mapped[Optional[Locality]] = relationship("Locality")

    def __repr__(self) -> str:
        return (
            f"<NoticeRecord(id={self.id!r}, title={self.title!r}, "
            f"type={self.project_type!r}, status={self.status!r}, "
            f"locality_id={self.locality_id!r}, review_status={self.review_status!r})>"
        )


class ScrapeRun(CityScoped, Base):
    """Persisted audit record for every live portal scrape run (including dry runs and failures)."""

    __tablename__ = "scrape_runs"
    __table_args__ = {"extend_existing": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    started_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        index=True,
    )
    finished_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
    )
    source_name: Mapped[str] = mapped_column(String(160), nullable=False, default="madurai.nic.in")
    category_urls_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    dry_run: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )
    urls_requested: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    urls_blocked_by_robots: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    urls_failed: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    rows_fetched: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    rows_kept: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    rows_skipped_irrelevant: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    rows_skipped_no_url: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    rows_staged: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default=text("0"))
    skipped_duplicates: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default=text("0")
    )
    errors_json: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    trigger: Mapped[str] = mapped_column(
        String(16),
        nullable=False,
        default="cli",
        server_default=text("'cli'"),
        index=True,
    )

    def __repr__(self) -> str:
        return (
            f"<ScrapeRun(id={self.id!r}, source_name={self.source_name!r}, "
            f"trigger={self.trigger!r}, dry_run={self.dry_run!r}, "
            f"rows_fetched={self.rows_fetched!r}, rows_staged={self.rows_staged!r})>"
        )
