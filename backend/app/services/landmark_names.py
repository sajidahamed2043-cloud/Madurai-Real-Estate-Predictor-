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


CITY_CENTRE_NAMED: tuple[NamedLandmark, ...] = (
    NamedLandmark("Meenakshi Amman Temple (City Centre)", 9.9195, 78.1193),
)

BUS_STAND_NAMED: tuple[NamedLandmark, ...] = (
    NamedLandmark("Periyar Bus Stand", 9.9160, 78.1115),
    NamedLandmark("Mattuthavani (MGR) Bus Terminus", 9.9445, 78.1565),
    NamedLandmark("Arapalayam Bus Stand", 9.9280, 78.1025),
    NamedLandmark("Thirunagar Bus Terminus", 9.8840, 78.0650),
)

RAILWAY_NAMED: tuple[NamedLandmark, ...] = (
    NamedLandmark("Madurai Junction Railway Station", 9.9145, 78.1100),
    NamedLandmark("Madurai East Railway Station", 9.9240, 78.1340),
    NamedLandmark("Thiruparankundram Railway Station", 9.8770, 78.0720),
)

COMMERCIAL_HUB_NAMED: tuple[NamedLandmark, ...] = (
    NamedLandmark("Meenakshi Temple / Masi Streets Core", 9.9195, 78.1193),
    NamedLandmark("Goripalayam Commercial Junction", 9.9320, 78.1310),
    NamedLandmark("Anna Nagar 80ft Road Hub", 9.9235, 78.1465),
    NamedLandmark("Mattuthavani Commercial & IT Zone", 9.9460, 78.1585),
    NamedLandmark("S.S. Colony / Bypass Road Corridor", 9.9285, 78.0960),
    NamedLandmark("Iyer Bungalow Commercial Junction", 9.9635, 78.1365),
    NamedLandmark("Thirunagar Commercial Centre", 9.8865, 78.0675),
    NamedLandmark("Avaniyapuram Market Junction", 9.8810, 78.1195),
    NamedLandmark("Othakadai High Court Commercial Strip", 9.9575, 78.1870),
    NamedLandmark("Vilangudi Highway Commercial Strip", 9.9515, 78.0985),
)

HOSPITAL_NAMED: tuple[NamedLandmark, ...] = (
    NamedLandmark("Government Rajaji Hospital", 9.9310, 78.1325),
    NamedLandmark("Apollo Specialty Hospital (K.K. Nagar)", 9.9335, 78.1475),
    NamedLandmark("Meenakshi Mission Hospital", 9.9495, 78.1615),
    NamedLandmark("Vadamalayan Hospital (Tallakulam)", 9.9360, 78.1335),
    NamedLandmark("Devadoss Multi-Speciality Hospital", 9.9520, 78.1480),
    NamedLandmark("Velammal Medical College Hospital", 9.9050, 78.1560),
    NamedLandmark("AIIMS Madurai / Thoppur Govt Hospital", 9.8450, 78.0450),
    NamedLandmark("Preethi Hospital & Trauma Centre", 9.9610, 78.1710),
    NamedLandmark("Bose Hospital (Simmakkal)", 9.9230, 78.1240),
    NamedLandmark("Railway Hospital (Kalavasal)", 9.9270, 78.0970),
    NamedLandmark("Avaniyapuram Community Health Centre", 9.8820, 78.1180),
    NamedLandmark("Thiruparankundram Govt Hospital", 9.8780, 78.0710),
)

SCHOOL_NAMED: tuple[NamedLandmark, ...] = (
    NamedLandmark("TVS Higher Secondary School", 9.9180, 78.0920),
    NamedLandmark("Setupati Higher Secondary School", 9.9215, 78.1170),
    NamedLandmark("Kendriya Vidyalaya (Thiruparankundram)", 9.8820, 78.0750),
    NamedLandmark("Mahatma Montessori CBSE School", 9.9395, 78.1450),
    NamedLandmark("Velammal Memorial School & College", 9.9040, 78.1650),
    NamedLandmark("Dolphin Public School (Vilangudi)", 9.9540, 78.0950),
    NamedLandmark("Queen Mira International School", 9.9420, 78.0720),
    NamedLandmark("Lady Doak & American College Cluster", 9.9330, 78.1340),
    NamedLandmark("Vikasa School (Ponmeni)", 9.9120, 78.0940),
    NamedLandmark("SBOA Matriculation Higher Sec. School", 9.9050, 78.0350),
    NamedLandmark("Kendriya Vidyalaya No. 2 (Narayanapuram)", 9.9660, 78.1380),
    NamedLandmark("Othakadai Govt Higher Secondary School", 9.9580, 78.1880),
)

MAIN_ROAD_NAMED: tuple[NamedLandmark, ...] = (
    NamedLandmark("Town Hall / Masi Streets (major junction)", 9.9195, 78.1193),
    NamedLandmark("Kalavasal / Bypass Road (major junction)", 9.9295, 78.0950),
    NamedLandmark("Goripalayam & AV Bridge (major junction)", 9.9315, 78.1310),
    NamedLandmark("Mattuthavani / Melur Highway (major junction)", 9.9460, 78.1585),
    NamedLandmark("Avaniyapuram Ring Road / Airport (major junction)", 9.8780, 78.1210),
    NamedLandmark("Viraganur Ring Road (major junction)", 9.9060, 78.1690),
    NamedLandmark("New Natham Elevated Highway / Iyer Bungalow (major junction)", 9.9650, 78.1370),
    NamedLandmark("Vilangudi NH-44 Dindigul Highway (major junction)", 9.9530, 78.0960),
    NamedLandmark("Kappalur / Thirumangalam NH-44 (major junction)", 9.8350, 78.0380),
    NamedLandmark("Vandiyur Ring Road (major junction)", 9.9180, 78.1650),
)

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
