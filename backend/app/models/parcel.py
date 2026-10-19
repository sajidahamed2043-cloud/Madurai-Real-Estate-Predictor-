"""SQLAlchemy ORM model for land parcels (synthetic and future verified records)."""

from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Float, ForeignKey, Integer, String, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

if TYPE_CHECKING:
    from app.models.locality import Locality


class Parcel(Base):
    """Represents a land parcel in Madurai with spatial, infrastructure, and valuation attributes."""

    __tablename__ = "parcels"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    locality_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("localities.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    area_sqft: Mapped[float] = mapped_column(Float, nullable=False)
    # Allowed values: "residential", "commercial", "agricultural"
    land_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    road_width_ft: Mapped[float] = mapped_column(Float, nullable=False)

    dist_main_road_km: Mapped[float] = mapped_column(Float, nullable=False)
    dist_bus_stand_km: Mapped[float] = mapped_column(Float, nullable=False)
    dist_railway_km: Mapped[float] = mapped_column(Float, nullable=False)
    dist_hospital_km: Mapped[float] = mapped_column(Float, nullable=False)
    dist_school_km: Mapped[float] = mapped_column(Float, nullable=False)
    dist_commercial_hub_km: Mapped[float] = mapped_column(Float, nullable=False)
    dist_city_centre_km: Mapped[float] = mapped_column(
        Float, nullable=False, server_default=text("0.0")
    )

    guideline_value_per_sqft: Mapped[float] = mapped_column(Float, nullable=False)
    price_per_sqft: Mapped[float] = mapped_column(Float, nullable=False)
    is_synthetic: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=text("1"),
    )

    locality: Mapped["Locality"] = relationship("Locality", back_populates="parcels")

    def __repr__(self) -> str:
        return (
            f"<Parcel(id={self.id!r}, locality_id={self.locality_id!r}, "
            f"land_type={self.land_type!r}, price_per_sqft={self.price_per_sqft!r}, "
            f"is_synthetic={self.is_synthetic!r})>"
        )
