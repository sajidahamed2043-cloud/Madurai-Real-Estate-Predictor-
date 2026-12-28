"""SQLAlchemy 2.x ORM model for document-assisted validation submissions.

IMPORTANT DISCLAIMER:
``document_verified=True`` indicates ONLY that a user reviewed and explicitly confirmed
extracted fields for input consistency. It does NOT represent official verification or
authenticity against Tamil Nadu government land records.
"""

from __future__ import annotations

import datetime
import sys
from pathlib import Path

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func, text
from sqlalchemy.orm import Mapped, mapped_column

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.db.city_scope import CityScoped


class DocumentSubmission(CityScoped, Base):
    """Persisted patta/chitta OCR submission, consistency checks, and user confirmation state."""

    __tablename__ = "document_submissions"
    __table_args__ = {"extend_existing": True}

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    source_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    redacted_ocr_text: Mapped[str] = mapped_column(Text, nullable=False)
    extracted_json: Mapped[str] = mapped_column(Text, nullable=False)
    user_entries_json: Mapped[str] = mapped_column(Text, nullable=False)
    final_fields_json: Mapped[str] = mapped_column(Text, nullable=False)
    checks_json: Mapped[str] = mapped_column(Text, nullable=False)
    document_verified: Mapped[bool] = mapped_column(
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

    def __repr__(self) -> str:
        return (
            f"<DocumentSubmission(id={self.id!r}, source_filename={self.source_filename!r}, "
            f"document_verified={self.document_verified!r})>"
        )
