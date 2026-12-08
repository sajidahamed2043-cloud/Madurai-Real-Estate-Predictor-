"""SQLAlchemy 2.x model for official/manual TNREGINET guideline values.

Stores street/zone-level guideline rates normalised to INR per sq ft.
No owner names or personal data columns exist in this schema.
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
from app.models.locality import Locality  # noqa: E402


class RateUnit(str, Enum):
    """Supported input rate units for guideline values."""

    PER_SQFT = "per_sqft"
    PER_SQM = "per_sqm"
    PER_CENT = "per_cent"
    PER_ACRE = "per_acre"


VALID_LAND_TYPES = ("residential", "commercial", "agricultural")


class GuidelineValue(Base):
    """Official or manually collected street-level guideline rate for a Madurai locality."""

    __tablename__ = "guideline_values"
    __table_args__ = (
        UniqueConstraint(
            "locality_id",
            "street_name",
            "land_type",
            "as_of_date",
            name="uq_guideline_values_loc_street_lt_date",
        ),
        {"extend_existing": True},
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    locality_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("localities.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    street_name: Mapped[str] = mapped_column(String(255), nullable=False)
    land_type: Mapped[Optional[str]] = mapped_column(String(32), nullable=True, index=True)
    rate_value: Mapped[float] = mapped_column(Float, nullable=False)
    rate_unit: Mapped[str] = mapped_column(String(16), nullable=False)
    rate_per_sqft: Mapped[float] = mapped_column(Float, nullable=False)
    source_url: Mapped[Optional[str]] = mapped_column(String(512), nullable=True)
    source_note: Mapped[str] = mapped_column(Text, nullable=False)
    as_of_date: Mapped[datetime.date] = mapped_column(Date, nullable=False)
    is_sample: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
        index=True,
    )
    created_at: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        server_default=func.now(),
    )

    locality: Mapped[Locality] = relationship("Locality")

    def __repr__(self) -> str:
        return (
            f"<GuidelineValue(id={self.id!r}, locality_id={self.locality_id!r}, "
            f"street={self.street_name!r}, rate_per_sqft={self.rate_per_sqft!r}, "
            f"is_sample={self.is_sample!r})>"
        )
