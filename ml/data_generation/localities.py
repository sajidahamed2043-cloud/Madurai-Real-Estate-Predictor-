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

from city_packs.loader import madurai_pack

# Compatibility export. The pack is the sole reference-data source.
MADURAI_LOCALITIES: List[Dict[str, Any]] = madurai_pack().legacy_localities()
