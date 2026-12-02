"""Single source of truth for the 18 Madurai micro-market localities.

NOTE: Coordinates below are approximate locality reference centres (~4 decimal places)
for synthetic dataset generation. All records have coords_verified=False.
TODO: Verify exact locality centroid coordinates on an interactive map before production use.

PER-LOCALITY BASE PRICES:
The `base_price_per_sqft` values below are ASSUMED benchmark values (residential, ₹/sqft)
with realistic spread inside each zone (~25-50% spread). These are intended to be
replaced with real transaction abstracts / registration guideline data / verified listings later.
"""

from typing import Any, Dict, List, Literal

URBAN_ZONE_TYPES: frozenset[str] = frozenset({"core", "developed"})
RURAL_ZONE_TYPES: frozenset[str] = frozenset({"developing", "peripheral"})


def derive_urban_rural(zone_type: str) -> Literal["urban", "rural"]:
    """Derive urban/rural classification from canonical ``zone_type``.

    Single source of truth shared across backend and API responses:
    - ``core``, ``developed`` -> ``"urban"``
    - ``developing``, ``peripheral`` -> ``"rural"``
    """
    normalized = (zone_type or "").strip().lower()
    if normalized in URBAN_ZONE_TYPES:
        return "urban"
    if normalized in RURAL_ZONE_TYPES:
        return "rural"
    raise ValueError(
        f"Unknown zone_type {zone_type!r}; expected one of "
        f"{sorted(URBAN_ZONE_TYPES | RURAL_ZONE_TYPES)}."
    )

# 18 Madurai micro-markets (Single Source of Truth)
# ASSUMED base prices per sqft (residential benchmark); to be replaced with real listing/guideline data.
MADURAI_LOCALITIES: List[Dict[str, Any]] = [
    # --- Core Zone (Driven by commercial density and central historic land scarcity) ---
    {
        "name": "Simmakkal",
        "latitude": 9.9260,
        "longitude": 78.1215,
        "zone_type": "core",
        "coords_verified": False,
        "base_price_per_sqft": 8400.0,
        "base_price_sqft": 8400.0,
    },
    {
        "name": "Goripalayam",
        "latitude": 9.9315,
        "longitude": 78.1310,
        "zone_type": "core",
        "coords_verified": False,
        "base_price_per_sqft": 7900.0,
        "base_price_sqft": 7900.0,
    },
    {
        "name": "Arapalayam",
        "latitude": 9.9275,
        "longitude": 78.1035,
        "zone_type": "core",
        "coords_verified": False,
        "base_price_per_sqft": 7000.0,
        "base_price_sqft": 7000.0,
    },
    {
        "name": "Sellur",
        "latitude": 9.9355,
        "longitude": 78.1170,
        "zone_type": "core",
        "coords_verified": False,
        "base_price_per_sqft": 5900.0,
        "base_price_sqft": 5900.0,
    },
    # --- Developed Zone (Premium residential colonies & major planned hubs) ---
    {
        "name": "K.K. Nagar",
        "latitude": 9.9340,
        "longitude": 78.1460,
        "zone_type": "developed",
        "coords_verified": False,
        "base_price_per_sqft": 8600.0,
        "base_price_sqft": 8600.0,
    },
    {
        "name": "Anna Nagar",
        "latitude": 9.9225,
        "longitude": 78.1480,
        "zone_type": "developed",
        "coords_verified": False,
        "base_price_per_sqft": 8300.0,
        "base_price_sqft": 8300.0,
    },
    {
        "name": "Tallakulam",
        "latitude": 9.9365,
        "longitude": 78.1345,
        "zone_type": "developed",
        "coords_verified": False,
        "base_price_per_sqft": 7800.0,
        "base_price_sqft": 7800.0,
    },
    {
        "name": "S.S. Colony",
        "latitude": 9.9295,
        "longitude": 78.0950,
        "zone_type": "developed",
        "coords_verified": False,
        "base_price_per_sqft": 7400.0,
        "base_price_sqft": 7400.0,
    },
    {
        "name": "Mattuthavani",
        "latitude": 9.9460,
        "longitude": 78.1585,
        "zone_type": "developed",
        "coords_verified": False,
        "base_price_per_sqft": 6100.0,
        "base_price_sqft": 6100.0,
    },
    # --- Developing Zone (Growth corridors; Iyer Bungalow & Vandiyur above Pasumalai/Thirunagar) ---
    {
        "name": "Iyer Bungalow",
        "latitude": 9.9635,
        "longitude": 78.1365,
        "zone_type": "developing",
        "coords_verified": False,
        "base_price_per_sqft": 5400.0,
        "base_price_sqft": 5400.0,
    },
    {
        "name": "Vandiyur",
        "latitude": 9.9180,
        "longitude": 78.1635,
        "zone_type": "developing",
        "coords_verified": False,
        "base_price_per_sqft": 4900.0,
        "base_price_sqft": 4900.0,
    },
    {
        "name": "Vilangudi",
        "latitude": 9.9510,
        "longitude": 78.0980,
        "zone_type": "developing",
        "coords_verified": False,
        "base_price_per_sqft": 4300.0,
        "base_price_sqft": 4300.0,
    },
    {
        "name": "Villapuram",
        "latitude": 9.8980,
        "longitude": 78.1235,
        "zone_type": "developing",
        "coords_verified": False,
        "base_price_per_sqft": 4000.0,
        "base_price_sqft": 4000.0,
    },
    {
        "name": "Pasumalai",
        "latitude": 9.8990,
        "longitude": 78.0885,
        "zone_type": "developing",
        "coords_verified": False,
        "base_price_per_sqft": 3600.0,
        "base_price_sqft": 3600.0,
    },
    {
        "name": "Thirunagar",
        "latitude": 9.8860,
        "longitude": 78.0670,
        "zone_type": "developing",
        "coords_verified": False,
        "base_price_per_sqft": 3300.0,
        "base_price_sqft": 3300.0,
    },
    # --- Peripheral Zone (Outer sub-urban and agrarian transition corridors) ---
    {
        "name": "Avaniyapuram",
        "latitude": 9.8805,
        "longitude": 78.1190,
        "zone_type": "peripheral",
        "coords_verified": False,
        "base_price_per_sqft": 2900.0,
        "base_price_sqft": 2900.0,
    },
    {
        "name": "Thiruparankundram",
        "latitude": 9.8790,
        "longitude": 78.0715,
        "zone_type": "peripheral",
        "coords_verified": False,
        "base_price_per_sqft": 2400.0,
        "base_price_sqft": 2400.0,
    },
    {
        "name": "Othakadai",
        "latitude": 9.9570,
        "longitude": 78.1875,
        "zone_type": "peripheral",
        "coords_verified": False,
        "base_price_per_sqft": 2000.0,
        "base_price_sqft": 2000.0,
    },
]
