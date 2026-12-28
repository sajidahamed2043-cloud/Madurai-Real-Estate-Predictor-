"""Fixed spatial reference points and synthetic generation constants for Madurai.

NOTE: Reference coordinates are approximate landmarks used exclusively for
synthetic dataset generation and distance calculations via the Haversine formula.
"""

from typing import Dict, List, Tuple

# Earth radius in kilometres for Haversine distance calculations
EARTH_RADIUS_KM: float = 6371.0088

# Approximate degree-to-km conversion around Madurai latitude (~9.92° N)
KM_PER_DEG_LAT: float = 110.6
KM_PER_DEG_LON: float = 109.6

# Reference coordinates come from the same records as their display names.
from city_packs.loader import madurai_pack

_pack = madurai_pack()
CITY_CENTRE_POINT = _pack.landmark_points("city_centre")[0]
BUS_STAND_POINTS = _pack.landmark_points("bus_stand")
RAILWAY_POINTS = _pack.landmark_points("railway")
COMMERCIAL_HUB_POINTS = _pack.landmark_points("commercial_hub")
HOSPITAL_POINTS = _pack.landmark_points("hospital")
SCHOOL_POINTS = _pack.landmark_points("school")
MAIN_ROAD_NODES = _pack.landmark_points("main_road")
PERIYAR_BUS_STAND, MATTUTHAVANI_BUS_TERMINUS, ARAPALAYAM_BUS_STAND, THIRUNAGAR_BUS_TERMINUS = BUS_STAND_POINTS
MADURAI_JUNCTION_RAILWAY, MADURAI_EAST_RAILWAY, THIRUPARANKUNDRAM_RAILWAY = RAILWAY_POINTS

# ---------------------------------------------------------------------------
# Spatial Jitter & Land Use Restrictions
# ---------------------------------------------------------------------------
# Gaussian spatial jitter standard deviation (km) by locality zone_type
ZONE_JITTER_STD_KM: Dict[str, float] = {
    "core": 0.60,
    "developed": 0.80,
    "developing": 1.10,
    "peripheral": 1.50,
}

# Agricultural land is restricted strictly to peripheral and outer developing localities:
# Thiruparankundram, Othakadai, Avaniyapuram, Pasumalai, Vilangudi, Villapuram, Vandiyur.
# Zero agricultural in core zones and inner developed localities.
ALLOWED_AGRI_LOCALITIES = {
    "Thiruparankundram",
    "Othakadai",
    "Avaniyapuram",
    "Pasumalai",
    "Vilangudi",
    "Villapuram",
    "Vandiyur",
}

# Land type valuation multipliers (commercial > residential > agricultural)
LAND_TYPE_PRICE_MULTIPLIERS: Dict[str, float] = {
    "commercial": 1.45,
    "residential": 1.00,
    "agricultural": 0.42,
}

# Small zone modifier (base price is driven primarily by per-locality base_price_per_sqft)
ZONE_PRICE_MODIFIER: Dict[str, float] = {
    "core": 1.04,
    "developed": 1.02,
    "developing": 1.00,
    "peripheral": 0.97,
}

# Candidate road widths (in feet) and sampling weights by zone_type
ROAD_WIDTH_OPTIONS_FT: List[float] = [15.0, 20.0, 24.0, 30.0, 40.0, 60.0, 80.0, 100.0]
ZONE_ROAD_WIDTH_WEIGHTS: Dict[str, List[float]] = {
    "core": [0.05, 0.12, 0.15, 0.24, 0.20, 0.14, 0.07, 0.03],
    "developed": [0.03, 0.08, 0.14, 0.28, 0.23, 0.14, 0.07, 0.03],
    "developing": [0.10, 0.22, 0.24, 0.22, 0.12, 0.06, 0.03, 0.01],
    "peripheral": [0.22, 0.28, 0.22, 0.15, 0.08, 0.03, 0.01, 0.01],
}
