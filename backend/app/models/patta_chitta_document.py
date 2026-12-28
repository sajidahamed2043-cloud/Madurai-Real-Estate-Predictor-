"""SQLAlchemy 2.x ORM model for typed patta/chitta OCR documents.

Owner/pattadar names are intentionally NOT modeled, extracted, or stored.
``redacted_ocr_text`` stores OCR text only after ``redact_owner_lines()`` has
stripped any owner/pattadar/name lines.
"""

from __future__ import annotations

import datetime
from typing import TYPE_CHECKING, Optional

from sqlalchemy import DateTime, Float, ForeignKey, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.city_scope import CityScoped

if TYPE_CHECKING:
    from app.models.locality import Locality

ALLOWED_REVIEW_STATUSES: tuple[str, ...] = ("pending", "confirmed", "rejected")


class PattaChittaDocument(CityScoped, Base):
    """Typed patta/chitta OCR extraction record with human-in-the-loop review status."""

    __tablename__ = "patta_chitta_documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    locality_id: Mapped[Optional[int]] = mapped_column(
        Integer,
        ForeignKey("localities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    survey_number: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    extracted_area_value: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    extracted_area_unit: Mapped[Optional[str]] = mapped_column(String(32), nullable=True)
    land_classification: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    upload_timestamp: Mapped[datetime.datetime] = mapped_column(
        DateTime,
        nullable=False,
        default=lambda: datetime.datetime.now(datetime.timezone.utc).replace(tzinfo=None),
        server_default=func.now(),
    )
    redacted_ocr_text: Mapped[str] = mapped_column(Text, nullable=False)
    extraction_confidence: Mapped[float] = mapped_column(
        Float,
        nullable=False,
        default=0.0,
        server_default=text("0.0"),
    )
    review_status: Mapped[str] = mapped_column(
        String(32),
        nullable=False,
        default="pending",
        server_default=text("'pending'"),
        index=True,
    )

    locality: Mapped[Optional["Locality"]] = relationship("Locality")

    def __repr__(self) -> str:
        return (
            f"<PattaChittaDocument(id={self.id!r}, locality_id={self.locality_id!r}, "
            f"survey_number={self.survey_number!r}, review_status={self.review_status!r})>"
        )
