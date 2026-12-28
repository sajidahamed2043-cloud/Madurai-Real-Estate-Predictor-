"""Parallel human-readable landmark names aligned 1-to-1 with ml/data_generation/constants.py.

Does NOT modify any array or coordinate in ``ml/data_generation/constants.py``.
Main-road reference points are explicitly labeled as ``major junction`` to reflect
that training distances measure proximity to major arterial nodes rather than every
road segment.
"""

from __future__ import annotations

from dataclasses import dataclass

from ml.data_generation.constants import (
    BUS_STAND_POINTS,
    CITY_CENTRE_POINT,
    COMMERCIAL_HUB_POINTS,
    HOSPITAL_POINTS,
    MAIN_ROAD_NODES,
    RAILWAY_POINTS,
    SCHOOL_POINTS,
)


@dataclass(frozen=True)
class NamedLandmark:
    """Single reference landmark paired with its exact training coordinate."""

    name: str
    latitude: float
    longitude: float


from city_packs.loader import madurai_pack

def _named(category):
    return tuple(NamedLandmark(r.name, r.latitude, r.longitude)
                 for r in getattr(madurai_pack().landmarks, category))

CITY_CENTRE_NAMED = _named("city_centre")
BUS_STAND_NAMED = _named("bus_stand")
RAILWAY_NAMED = _named("railway")
COMMERCIAL_HUB_NAMED = _named("commercial_hub")
HOSPITAL_NAMED = _named("hospital")
SCHOOL_NAMED = _named("school")
MAIN_ROAD_NAMED = _named("main_road")

LANDMARK_REGISTRY: dict[str, tuple[tuple[NamedLandmark, ...], list[tuple[float, float]]]] = {
    "city_centre": (CITY_CENTRE_NAMED, [CITY_CENTRE_POINT]),
    "bus_stand": (BUS_STAND_NAMED, BUS_STAND_POINTS),
    "railway": (RAILWAY_NAMED, RAILWAY_POINTS),
    "commercial_hub": (COMMERCIAL_HUB_NAMED, COMMERCIAL_HUB_POINTS),
    "hospital": (HOSPITAL_NAMED, HOSPITAL_POINTS),
    "school": (SCHOOL_NAMED, SCHOOL_POINTS),
    "main_road": (MAIN_ROAD_NAMED, MAIN_ROAD_NODES),
}


def verify_landmark_alignment() -> None:
    """Assert every parallel landmark name tuple matches constants.py in length and coordinates."""
    for category, (named_items, raw_points) in LANDMARK_REGISTRY.items():
        if len(named_items) != len(raw_points):
            raise AssertionError(
                f"Landmark alignment mismatch for {category!r}: "
                f"{len(named_items)} names vs {len(raw_points)} points."
            )
        for idx, (named, raw_pt) in enumerate(zip(named_items, raw_points)):
            if (named.latitude, named.longitude) != (float(raw_pt[0]), float(raw_pt[1])):
                raise AssertionError(
                    f"Coordinate mismatch in {category!r}[{idx}] ({named.name!r}): "
                    f"({named.latitude}, {named.longitude}) != {raw_pt}"
                )
