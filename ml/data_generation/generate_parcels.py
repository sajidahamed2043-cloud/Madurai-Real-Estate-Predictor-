"""Synthetic parcel-level dataset generator for Madurai Land Price Intelligence.

IMPORTANT: All records produced by this module are 100% SYNTHETIC (`is_synthetic=True`)
and designed for academic ML experimentation, explainability (SHAP), and simulation.

CLI Usage:
    python -m ml.data_generation.generate_parcels --n 6000 --seed 42
    python -m ml.data_generation.generate_parcels --n 6000 --seed 42 --to-db
"""

from __future__ import annotations

import argparse
import logging
import math
import sys
from pathlib import Path
from typing import Dict, Iterable, List, Sequence, Tuple

import numpy as np
import pandas as pd
from sqlalchemy import delete

# Ensure backend directory is on sys.path when invoked from project root
ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.db.session import SessionLocal  # noqa: E402
from app.models.parcel import Parcel  # noqa: E402
from ml.data_generation.constants import (  # noqa: E402
    ALLOWED_AGRI_LOCALITIES,
    BUS_STAND_POINTS,
    CITY_CENTRE_POINT,
    COMMERCIAL_HUB_POINTS,
    EARTH_RADIUS_KM,
    HOSPITAL_POINTS,
    KM_PER_DEG_LAT,
    KM_PER_DEG_LON,
    LAND_TYPE_PRICE_MULTIPLIERS,
    MAIN_ROAD_NODES,
    RAILWAY_POINTS,
    ROAD_WIDTH_OPTIONS_FT,
    SCHOOL_POINTS,
    ZONE_JITTER_STD_KM,
    ZONE_PRICE_MODIFIER,
    ZONE_ROAD_WIDTH_WEIGHTS,
)
from ml.data_generation.localities import MADURAI_LOCALITIES  # noqa: E402
from ml.data_generation.seed_localities import seed_localities  # noqa: E402

logger = logging.getLogger("madurai_land_intelligence.generate_parcels")

DEFAULT_CSV_PATH = ROOT_DIR / "data" / "raw" / "parcels_synthetic.csv"


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Compute great-circle distance in kilometres between two (lat, lon) points."""
    phi1 = math.radians(lat1)
    phi2 = math.radians(lat2)
    d_phi = math.radians(lat2 - lat1)
    d_lambda = math.radians(lon2 - lon1)

    a = (
        math.sin(d_phi / 2.0) ** 2
        + math.cos(phi1) * math.cos(phi2) * math.sin(d_lambda / 2.0) ** 2
    )
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(max(0.0, 1.0 - a)))
    return EARTH_RADIUS_KM * c


def min_haversine_km(
    lat: float, lon: float, reference_points: Sequence[Tuple[float, float]]
) -> float:
    """Return minimum Haversine distance in km from (lat, lon) to a set of reference points."""
    return min(haversine_km(lat, lon, ref_lat, ref_lon) for ref_lat, ref_lon in reference_points)


def _sample_area_sqft(rng: np.random.Generator, land_type: str) -> float:
    """Sample realistic parcel area in sq.ft bounded strictly within [250, 19500]."""
    if land_type == "residential":
        # Typical Madurai residential plot sizes: ~600 to 3,600 sq.ft (1.5 to 8 cents)
        raw = rng.lognormal(mean=math.log(1500.0), sigma=0.42)
        return float(np.clip(raw, 350.0, 6000.0))
    if land_type == "commercial":
        # Commercial plots: ~800 to 9,000 sq.ft
        raw = rng.lognormal(mean=math.log(2400.0), sigma=0.50)
        return float(np.clip(raw, 400.0, 12000.0))
    # Agricultural parcels: larger plots up to ~19,000 sq.ft (strictly inside 200-20000 validation bounds)
    raw = rng.lognormal(mean=math.log(6500.0), sigma=0.45)
    return float(np.clip(raw, 1800.0, 19000.0))


def _get_land_type_probabilities(locality_name: str, zone_type: str) -> Tuple[float, float, float]:
    """Return (residential, commercial, agricultural) sampling probabilities.

    Zero agricultural in core zones and inner developed localities.
    Agricultural restricted strictly to ALLOWED_AGRI_LOCALITIES.
    Commercial share is highest in core localities.
    """
    if locality_name in ALLOWED_AGRI_LOCALITIES:
        if zone_type == "peripheral":
            # 58% residential, 8% commercial, 34% agricultural
            return (0.58, 0.08, 0.34)
        # Developing with agricultural (Pasumalai, Vilangudi, Villapuram, Vandiyur)
        return (0.70, 0.12, 0.18)

    # Localities where agricultural is strictly ZERO
    if zone_type == "core":
        # Commercial share highest in core localities
        return (0.55, 0.45, 0.00)
    if zone_type == "developed":
        if locality_name == "Mattuthavani":
            return (0.65, 0.35, 0.00)
        return (0.72, 0.28, 0.00)
    # Inner developing without agricultural (Iyer Bungalow, Thirunagar)
    return (0.82, 0.18, 0.00)


def generate_synthetic_parcels_df(n: int = 6000, seed: int = 42) -> pd.DataFrame:
    """Generate a reproducible DataFrame of `n` synthetic land parcels across 18 Madurai localities."""
    if n <= 0:
        raise ValueError("Number of parcels --n must be positive.")

    rng = np.random.default_rng(seed)
    num_localities = len(MADURAI_LOCALITIES)
    base_count = n // num_localities
    remainder = n % num_localities

    records: List[Dict[str, object]] = []
    land_types = ["residential", "commercial", "agricultural"]

    for idx, loc in enumerate(MADURAI_LOCALITIES):
        locality_id = idx + 1
        locality_name = str(loc["name"])
        zone_type = str(loc["zone_type"])
        center_lat = float(loc["latitude"])
        center_lon = float(loc["longitude"])
        # Base price per sqft is explicit per locality; zone acts only as a minor modifier
        base_price = float(loc.get("base_price_per_sqft", loc.get("base_price_sqft", 5000.0)))
        zone_modifier = ZONE_PRICE_MODIFIER.get(zone_type, 1.0)

        count_for_loc = base_count + (1 if idx < remainder else 0)
        jitter_km = ZONE_JITTER_STD_KM[zone_type]
        lat_std = jitter_km / KM_PER_DEG_LAT
        lon_std = jitter_km / KM_PER_DEG_LON

        land_probs = _get_land_type_probabilities(locality_name, zone_type)
        road_weights = ZONE_ROAD_WIDTH_WEIGHTS[zone_type]

        for _ in range(count_for_loc):
            # Scatter around locality centroid with Gaussian jitter (clipped to 2.5 std devs)
            d_lat = float(np.clip(rng.normal(0.0, lat_std), -2.5 * lat_std, 2.5 * lat_std))
            d_lon = float(np.clip(rng.normal(0.0, lon_std), -2.5 * lon_std, 2.5 * lon_std))
            lat = round(center_lat + d_lat, 6)
            lon = round(center_lon + d_lon, 6)

            land_type = str(rng.choice(land_types, p=land_probs))
            road_width_ft = float(rng.choice(ROAD_WIDTH_OPTIONS_FT, p=road_weights))
            area_sqft = round(_sample_area_sqft(rng, land_type), 1)

            # Compute Haversine distances (in km) to reference points
            dist_main_road_km = round(min_haversine_km(lat, lon, MAIN_ROAD_NODES), 4)
            dist_bus_stand_km = round(min_haversine_km(lat, lon, BUS_STAND_POINTS), 4)
            dist_railway_km = round(min_haversine_km(lat, lon, RAILWAY_POINTS), 4)
            dist_hospital_km = round(min_haversine_km(lat, lon, HOSPITAL_POINTS), 4)
            dist_school_km = round(min_haversine_km(lat, lon, SCHOOL_POINTS), 4)
            dist_commercial_hub_km = round(min_haversine_km(lat, lon, COMMERCIAL_HUB_POINTS), 4)
            dist_city_centre_km = round(
                haversine_km(lat, lon, CITY_CENTRE_POINT[0], CITY_CENTRE_POINT[1]), 4
            )

            # Explainable multiplicative valuation model:
            # 1) Land type multiplier (commercial > residential > agricultural)
            land_mult = LAND_TYPE_PRICE_MULTIPLIERS[land_type]

            # 2) Road width multiplier (wider road => higher price)
            road_mult = 0.88 + 0.30 * (math.log(road_width_ft / 15.0) / math.log(100.0 / 15.0))

            # 3) Proximity multipliers (closer to city centre, commercial hubs, transit, healthcare, schools, main roads => higher price)
            proximity_mult = (
                1.0
                + 0.12 * math.exp(-dist_city_centre_km / 5.0)
                + 0.10 * math.exp(-dist_commercial_hub_km / 3.0)
                + 0.08 * math.exp(-dist_main_road_km / 1.5)
                + 0.07 * math.exp(-dist_bus_stand_km / 4.0)
                + 0.06 * math.exp(-dist_railway_km / 4.5)
                + 0.06 * math.exp(-dist_hospital_km / 3.0)
                + 0.05 * math.exp(-dist_school_km / 2.5)
            ) / 1.25

            # 4) Lognormal market noise (~9.5% sigma, mean-centered near 1.0)
            noise_sigma = 0.095
            lognormal_noise = float(rng.lognormal(mean=-0.5 * (noise_sigma ** 2), sigma=noise_sigma))

            raw_price = (
                base_price
                * zone_modifier
                * land_mult
                * road_mult
                * proximity_mult
                * lognormal_noise
            )
            price_per_sqft = round(max(250.0, raw_price), 2)

            # 5) Guideline value per sq.ft: ~40% to 70% of market price with noise, strictly < price_per_sqft
            guideline_ratio = float(np.clip(rng.normal(loc=0.55, scale=0.06), 0.40, 0.70))
            guideline_value_per_sqft = round(price_per_sqft * guideline_ratio, 2)
            if guideline_value_per_sqft >= price_per_sqft:
                guideline_value_per_sqft = round(price_per_sqft * 0.65, 2)

            records.append(
                {
                    "locality_id": locality_id,
                    "locality_name": locality_name,
                    "zone_type": zone_type,
                    "latitude": lat,
                    "longitude": lon,
                    "area_sqft": area_sqft,
                    "land_type": land_type,
                    "road_width_ft": road_width_ft,
                    "dist_main_road_km": dist_main_road_km,
                    "dist_bus_stand_km": dist_bus_stand_km,
                    "dist_railway_km": dist_railway_km,
                    "dist_hospital_km": dist_hospital_km,
                    "dist_school_km": dist_school_km,
                    "dist_commercial_hub_km": dist_commercial_hub_km,
                    "dist_city_centre_km": dist_city_centre_km,
                    "guideline_value_per_sqft": guideline_value_per_sqft,
                    "price_per_sqft": price_per_sqft,
                    "is_synthetic": True,
                }
            )

    df = pd.DataFrame(records)
    return df


def save_parcels_to_db(df: pd.DataFrame) -> int:
    """Seed localities if needed, clear existing synthetic parcels, and bulk-insert generated parcels."""
    name_to_id = seed_localities()
    session = SessionLocal()
    try:
        # Remove previously generated synthetic rows so repeated runs stay clean and exact
        session.execute(delete(Parcel).where(Parcel.is_synthetic.is_(True)))

        parcel_mappings: List[Dict[str, object]] = []
        for row in df.to_dict(orient="records"):
            loc_name = str(row["locality_name"])
            resolved_loc_id = name_to_id.get(loc_name, int(row["locality_id"]))
            parcel_mappings.append(
                {
                    "locality_id": resolved_loc_id,
                    "latitude": float(row["latitude"]),
                    "longitude": float(row["longitude"]),
                    "area_sqft": float(row["area_sqft"]),
                    "land_type": str(row["land_type"]),
                    "road_width_ft": float(row["road_width_ft"]),
                    "dist_main_road_km": float(row["dist_main_road_km"]),
                    "dist_bus_stand_km": float(row["dist_bus_stand_km"]),
                    "dist_railway_km": float(row["dist_railway_km"]),
                    "dist_hospital_km": float(row["dist_hospital_km"]),
                    "dist_school_km": float(row["dist_school_km"]),
                    "dist_commercial_hub_km": float(row["dist_commercial_hub_km"]),
                    "dist_city_centre_km": float(row["dist_city_centre_km"]),
                    "guideline_value_per_sqft": float(row["guideline_value_per_sqft"]),
                    "price_per_sqft": float(row["price_per_sqft"]),
                    "is_synthetic": True,
                }
            )

        session.bulk_insert_mappings(Parcel, parcel_mappings)
        session.commit()
        logger.info("Inserted %d synthetic parcels into database.", len(parcel_mappings))
        return len(parcel_mappings)
    finally:
        session.close()


def main(argv: Iterable[str] | None = None) -> None:
    """CLI entrypoint for generating synthetic Madurai land parcels."""
    parser = argparse.ArgumentParser(
        description="Generate synthetic Madurai land parcel data (CSV + optional DB insert)."
    )
    parser.add_argument(
        "--n",
        type=int,
        default=6000,
        help="Total number of synthetic parcels to generate (default: 6000).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible generation (default: 42).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_CSV_PATH,
        help=f"Output CSV file path (default: {DEFAULT_CSV_PATH}).",
    )
    parser.add_argument(
        "--to-db",
        action="store_true",
        help="Also insert generated synthetic parcels into the Parcel database table.",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    df = generate_synthetic_parcels_df(n=args.n, seed=args.seed)

    output_path: Path = args.output
    output_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(output_path, index=False)
    print(f"[SYNTHETIC DATA] Wrote {len(df)} rows to {output_path}")

    if args.to_db:
        inserted = save_parcels_to_db(df)
        print(f"[SYNTHETIC DATA] Inserted {inserted} rows into the 'parcels' database table.")


if __name__ == "__main__":
    main()
