"""Pure-function pin bounding-box validation and nearest-locality assignment.

Privacy: raw coordinates are never persisted or logged; only rounded coordinates
(``coord_round_decimals`` from ``config.yaml``) are returned in responses.
"""

from __future__ import annotations

import math
from typing import Any, Optional, Sequence

from backend.pin_valuation.config import PinValuationConfig, load_pin_valuation_config
from ml.data_generation.generate_parcels import haversine_km
from ml.data_generation.localities import MADURAI_LOCALITIES


class PinOutOfAreaError(ValueError):
    """Typed error raised when a pin falls outside the supported Madurai bounding box."""

    code: str = "out_of_area"


class PinOutOfCoverageError(ValueError):
    """Typed error raised when a pin is too far from all covered localities."""

    code: str = "out_of_coverage"


def _default_locality_points() -> list[tuple[int, str, str, float, float]]:
    return [
        (
            idx + 1,
            str(loc["name"]),
            str(loc["zone_type"]),
            float(loc["latitude"]),
            float(loc["longitude"]),
        )
        for idx, loc in enumerate(MADURAI_LOCALITIES)
    ]


def resolve_pin(
    lat: float,
    lng: float,
    *,
    config: Optional[PinValuationConfig] = None,
    locality_points: Optional[Sequence[tuple[int, str, str, float, float]]] = None,
) -> dict[str, Any]:
    """Validate ``(lat, lng)`` within the Madurai bbox and assign the nearest locality centroid.

    Raises:
        ValueError: If coordinates are non-finite.
        PinOutOfAreaError: If coordinates fall outside ``config.bbox``.
    """
    if isinstance(lat, bool) or isinstance(lng, bool):
        raise ValueError("Coordinates must be finite numbers.")
    lat_f = float(lat)
    lng_f = float(lng)
    if not (math.isfinite(lat_f) and math.isfinite(lng_f)):
        raise ValueError("Coordinates must be finite numbers.")

    cfg = config if config is not None else load_pin_valuation_config()
    bbox = cfg.bbox
    if not (bbox.lat_min <= lat_f <= bbox.lat_max and bbox.lng_min <= lng_f <= bbox.lng_max):
        raise PinOutOfAreaError(
            "Selected point is outside the supported Madurai coverage area."
        )

    points = list(locality_points) if locality_points is not None else _default_locality_points()
    if not points:
        raise ValueError("No locality centroids available for nearest-locality assignment.")

    best_lid, best_name, best_zone, best_dist = None, None, None, None
    for lid, lname, ztype, clat, clon in points:
        dist = haversine_km(lat_f, lng_f, clat, clon)
        if best_dist is None or dist < best_dist:
            best_lid = int(lid)
            best_name = str(lname)
            best_zone = str(ztype)
            best_dist = float(dist)

    assert best_lid is not None and best_name is not None and best_zone is not None and best_dist is not None
    if best_dist > cfg.max_value_km:
        raise PinOutOfCoverageError(
            "This point is too far from the localities the model covers to give a meaningful estimate."
        )

    dist_rounded = round(best_dist, 2)
    far_flag = best_dist > cfg.max_assign_km

    return {
        "lat_rounded": round(lat_f, cfg.coord_round_decimals),
        "lng_rounded": round(lng_f, cfg.coord_round_decimals),
        "locality_id": best_lid,
        "assigned_locality": best_name,
        "zone_type": best_zone,
        "distance_km": dist_rounded,
        "far_from_known_localities": far_flag,
    }
