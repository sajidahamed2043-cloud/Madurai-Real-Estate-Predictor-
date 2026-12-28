"""SQLAlchemy ORM model for Madurai micro-market localities."""

from __future__ import annotations

from typing import TYPE_CHECKING, List

from sqlalchemy import Boolean, Float, Integer, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.db.city_scope import CityScoped

if TYPE_CHECKING:
    from app.models.parcel import Parcel


class Locality(CityScoped, Base):
    """Represents one of the Madurai micro-markets / localities."""

    __tablename__ = "localities"
    __table_args__ = (UniqueConstraint("city_id", "name", name="uq_locality_city_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    # Allowed values: "core", "developed", "developing", "peripheral"
    zone_type: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    coords_verified: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=False,
        server_default=text("0"),
    )

    parcels: Mapped[List["Parcel"]] = relationship(
        "Parcel",
        back_populates="locality",
        cascade="all, delete-orphan",
    )

    def __repr__(self) -> str:
        return (
            f"<Locality(id={self.id!r}, name={self.name!r}, "
            f"zone_type={self.zone_type!r}, coords_verified={self.coords_verified!r})>"
        )
