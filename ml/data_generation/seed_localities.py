"""Seed script to populate the 18 Madurai micro-market localities into the database."""

import logging
import sys
from pathlib import Path
from typing import Dict

from sqlalchemy import select
from sqlalchemy.orm import Session

# Ensure backend directory is on sys.path when invoked from project root
ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.base import Base  # noqa: E402
from app.db.session import SessionLocal, engine  # noqa: E402
from app.models.locality import Locality  # noqa: E402
from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402

logger = logging.getLogger("madurai_land_intelligence.seed_localities")


def seed_localities(session: Session | None = None) -> Dict[str, int]:
    """Idempotently insert or update the 18 Madurai localities in the database.

    Returns a mapping of {locality_name: locality_id}.
    """
    # Ensure tables exist if migrations haven't been run on an in-memory/fresh DB
    Base.metadata.create_all(bind=engine)

    owns_session = session is None
    db = session or SessionLocal()
    inserted_count = 0
    updated_count = 0

    try:
        for item in MADURAI_LOCALITIES:
            existing = db.execute(
                select(Locality).where(Locality.name == item["name"])
            ).scalar_one_or_none()

            if existing is None:
                loc = Locality(
                    name=item["name"],
                    latitude=float(item["latitude"]),
                    longitude=float(item["longitude"]),
                    zone_type=str(item["zone_type"]),
                    coords_verified=bool(item.get("coords_verified", False)),
                )
                db.add(loc)
                inserted_count += 1
            else:
                existing.latitude = float(item["latitude"])
                existing.longitude = float(item["longitude"])
                existing.zone_type = str(item["zone_type"])
                existing.coords_verified = bool(item.get("coords_verified", False))
                updated_count += 1

        db.commit()

        all_rows = db.execute(select(Locality).order_by(Locality.id)).scalars().all()
        name_to_id = {row.name: row.id for row in all_rows}
        logger.info(
            "Seeded Madurai localities complete: %d inserted, %d updated, %d total in DB.",
            inserted_count,
            updated_count,
            len(name_to_id),
        )
        return name_to_id
    finally:
        if owns_session:
            db.close()


if __name__ == "__main__":
    mapping = seed_localities()
    print(f"Successfully seeded {len(mapping)} Madurai localities into database.")
