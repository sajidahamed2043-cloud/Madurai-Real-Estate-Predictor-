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

# ---------------------------------------------------------------------------
# City Centre Reference Point (Madurai historic landmark: Meenakshi Amman Temple)
# ---------------------------------------------------------------------------
CITY_CENTRE_POINT: Tuple[float, float] = (9.9195, 78.1193)

# ---------------------------------------------------------------------------
# Bus Stands (Central, West, East, South)
# ---------------------------------------------------------------------------
PERIYAR_BUS_STAND: Tuple[float, float] = (9.9160, 78.1115)
MATTUTHAVANI_BUS_TERMINUS: Tuple[float, float] = (9.9445, 78.1565)
ARAPALAYAM_BUS_STAND: Tuple[float, float] = (9.9280, 78.1025)
THIRUNAGAR_BUS_TERMINUS: Tuple[float, float] = (9.8840, 78.0650)

BUS_STAND_POINTS: List[Tuple[float, float]] = [
    PERIYAR_BUS_STAND,
    MATTUTHAVANI_BUS_TERMINUS,
    ARAPALAYAM_BUS_STAND,
    THIRUNAGAR_BUS_TERMINUS,
]

# ---------------------------------------------------------------------------
# Railway Stations (Central, East, South)
# ---------------------------------------------------------------------------
MADURAI_JUNCTION_RAILWAY: Tuple[float, float] = (9.9145, 78.1100)
MADURAI_EAST_RAILWAY: Tuple[float, float] = (9.9240, 78.1340)
THIRUPARANKUNDRAM_RAILWAY: Tuple[float, float] = (9.8770, 78.0720)

RAILWAY_POINTS: List[Tuple[float, float]] = [
    MADURAI_JUNCTION_RAILWAY,
    MADURAI_EAST_RAILWAY,
    THIRUPARANKUNDRAM_RAILWAY,
]

# ---------------------------------------------------------------------------
# Commercial Hubs (Central, East, North, West)
# ---------------------------------------------------------------------------
COMMERCIAL_HUB_POINTS: List[Tuple[float, float]] = [
    (9.9195, 78.1193),  # Meenakshi Temple / Masi Streets Central Commercial Core
    (9.9320, 78.1310),  # Goripalayam Commercial Junction
    (9.9235, 78.1465),  # Anna Nagar Commercial Hub (80ft Road)
    (9.9460, 78.1585),  # Mattuthavani Commercial & Wholesale IT Zone
    (9.9285, 78.0960),  # S.S. Colony / Bypass Road Commercial Corridor
    (9.9635, 78.1365),  # Iyer Bungalow Commercial Junction (North)
    (9.8865, 78.0675),  # Thirunagar Commercial Centre (Southwest)
    (9.8810, 78.1195),  # Avaniyapuram Market Junction (South)
    (9.9575, 78.1870),  # Othakadai High Court Commercial Strip (Northeast)
    (9.9515, 78.0985),  # Vilangudi Highway Commercial Strip (Northwest)
]

# ---------------------------------------------------------------------------
# Major Hospitals & Healthcare (>= 8 points, well-spread across central and outer corridors)
# ---------------------------------------------------------------------------
HOSPITAL_POINTS: List[Tuple[float, float]] = [
    (9.9310, 78.1325),  # Govt Rajaji Hospital (Goripalayam / Central)
    (9.9335, 78.1475),  # Apollo Specialty Hospital (K.K. Nagar / East)
    (9.9495, 78.1615),  # Meenakshi Mission Hospital (Mattuthavani / Melur Highway)
    (9.9360, 78.1335),  # Vadamalayan Hospital (Tallakulam / Chokkikulam)
    (9.9520, 78.1480),  # Devadoss Multi-Speciality Hospital (Surveyor Colony / North-East)
    (9.9050, 78.1560),  # Velammal Medical College Hospital (Anuppanadi / Ring Road - Southeast)
    (9.8450, 78.0450),  # AIIMS Madurai Site / Govt Hospital (Austinpatti / Thoppur - Southwest outer)
    (9.9610, 78.1710),  # Preethi Hospital & Trauma Centre (Uthangudi / Outer East)
    (9.9230, 78.1240),  # Bose Hospital (Simmakkal / Central Core)
    (9.9270, 78.0970),  # Railway Hospital & Specialty Clinics (Kalavasal / West)
    (9.8820, 78.1180),  # Avaniyapuram Community Health Centre (South)
    (9.8780, 78.0710),  # Thiruparankundram / Thirunagar Govt Hospital (Southwest)
]

# ---------------------------------------------------------------------------
# Major Schools & Institutions (>= 10 points, well-spread across central and outer corridors)
# ---------------------------------------------------------------------------
SCHOOL_POINTS: List[Tuple[float, float]] = [
    (9.9180, 78.0920),  # TVS Higher Secondary School (Madakkulam / S.S. Colony / West)
    (9.9215, 78.1170),  # Setupati Higher Secondary School (Town Hall / Core)
    (9.8820, 78.0750),  # Kendriya Vidyalaya (Thiruparankundram / Southwest)
    (9.9395, 78.1450),  # Mahatma Montessori CBSE School (K.K. Nagar / East)
    (9.9040, 78.1650),  # Velammal Memorial School & College (Viraganur / Ring Road - Southeast)
    (9.9540, 78.0950),  # Dolphin Public School (Vilangudi / Northwest)
    (9.9420, 78.0720),  # Queen Mira International School (Kochadai / Melakkal Rd / Outer West)
    (9.9330, 78.1340),  # Lady Doak & American College Higher Sec Cluster (Tallakulam / North)
    (9.9120, 78.0940),  # Vikasa School (Ponmeni / Bypass Road)
    (9.9050, 78.0350),  # SBOA Matriculation Higher Secondary School (Nagamalai Pudukottai / Outer West)
    (9.9660, 78.1380),  # Kendriya Vidyalaya No. 2 (Narayanapuram / Iyer Bungalow / North)
    (9.9580, 78.1880),  # Othakadai Govt Higher Secondary School (Othakadai / Outer Northeast)
]

# ---------------------------------------------------------------------------
# Major Main Road / Highway Nodes (>= 6 points, central + outer arterial corridors)
# ---------------------------------------------------------------------------
MAIN_ROAD_NODES: List[Tuple[float, float]] = [
    (9.9195, 78.1193),  # Central Town Hall / Masi Streets Core
    (9.9295, 78.0950),  # Kalavasal / Madurai Bypass Road Junction (West)
    (9.9315, 78.1310),  # Goripalayam Junction & AV Bridge (Central/North)
    (9.9460, 78.1585),  # Mattuthavani & Melur Road Highway Junction (East)
    (9.8780, 78.1210),  # Madurai Ring Road / Airport Junction (Avaniyapuram / South)
    (9.9060, 78.1690),  # Madurai Ring Road / Viraganur Junction (Southeast)
    (9.9650, 78.1370),  # New Natham Elevated Highway Junction (Iyer Bungalow / North)
    (9.9530, 78.0960),  # Dindigul Highway NH44 / Vilangudi Junction (Northwest)
    (9.8350, 78.0380),  # Kappalur / Thirumangalam NH44 Junction (Outer Southwest)
    (9.9180, 78.1650),  # Vandiyur / Ring Road Junction (East)
]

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
