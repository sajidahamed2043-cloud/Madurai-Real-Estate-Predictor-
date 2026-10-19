"""Dataset enrichment script to compute and attach infrastructure project proximity features.

Reads data/raw/parcels_synthetic.csv, computes features as of 2026-10-01 under the
'include_assumed' provenance policy, and writes data/processed/parcels_with_projects.csv.

CLI Usage:
    python -m ml.data_generation.add_project_features
    python -m ml.data_generation.add_project_features --as-of 2026-10-01 --policy include_assumed
"""

from __future__ import annotations

import argparse
import logging
from pathlib import Path

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_CSV_PATH = ROOT_DIR / "data" / "raw" / "parcels_synthetic.csv"
PROCESSED_CSV_PATH = ROOT_DIR / "data" / "processed" / "parcels_with_projects.csv"

from ml.data_generation.projects import MADURAI_INFRASTRUCTURE_PROJECTS  # noqa: E402
from ml.features.config import DEFAULT_DECAY_DISTANCE_M  # noqa: E402
from ml.features.project_proximity import compute_project_features  # noqa: E402

logger = logging.getLogger("madurai_land_intelligence.add_project_features")


def add_project_features(
    raw_csv_path: Path = RAW_CSV_PATH,
    output_csv_path: Path = PROCESSED_CSV_PATH,
    as_of_date: str = "2026-10-01",
    provenance_policy: str = "include_assumed",
    decay_distance_m: float = DEFAULT_DECAY_DISTANCE_M,
) -> pd.DataFrame:
    """Read raw synthetic parcels, attach infrastructure project features, and save processed CSV."""
    if not raw_csv_path.exists():
        raise FileNotFoundError(f"Raw parcels CSV not found at {raw_csv_path}")

    print(f"Reading raw synthetic parcels from {raw_csv_path}...")
    parcels_df = pd.read_csv(raw_csv_path)

    print(
        f"Computing infrastructure proximity features for {len(parcels_df)} parcels "
        f"across {len(MADURAI_INFRASTRUCTURE_PROJECTS)} candidate projects:\n"
        f"  - as_of_date: {as_of_date}\n"
        f"  - provenance_policy: {provenance_policy}\n"
        f"  - decay_distance_m: {decay_distance_m} m\n"
        f"  - formula: stage_weight * exp(-dist_m / decay_m)"
    )
    features_df = compute_project_features(
        parcels_df=parcels_df,
        projects=MADURAI_INFRASTRUCTURE_PROJECTS,
        as_of_date=as_of_date,
        provenance_policy=provenance_policy,
        decay_distance_m=decay_distance_m,
    )

    # Join horizontally without altering raw parcels data
    enriched_df = pd.concat([parcels_df, features_df], axis=1)

    output_csv_path.parent.mkdir(parents=True, exist_ok=True)
    enriched_df.to_csv(output_csv_path, index=False)
    print(
        f"[SUCCESS] Wrote enriched dataset ({len(enriched_df)} rows, {len(enriched_df.columns)} columns) to {output_csv_path}"
    )
    print("[NOTICE] Raw CSV data/raw/parcels_synthetic.csv and database Parcel table were NOT altered.")

    return enriched_df


def main() -> None:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(
        description="Compute and attach infrastructure proximity features to the synthetic parcels dataset."
    )
    parser.add_argument(
        "--raw-csv",
        type=Path,
        default=RAW_CSV_PATH,
        help=f"Path to input raw parcels CSV (default: {RAW_CSV_PATH}).",
    )
    parser.add_argument(
        "--output-csv",
        type=Path,
        default=PROCESSED_CSV_PATH,
        help=f"Path to output processed parcels CSV (default: {PROCESSED_CSV_PATH}).",
    )
    parser.add_argument(
        "--as-of",
        type=str,
        default="2026-10-01",
        help="Evaluation reference date in YYYY-MM-DD format (default: 2026-10-01).",
    )
    parser.add_argument(
        "--policy",
        type=str,
        default="include_assumed",
        help="Provenance policy (default: include_assumed for candidate benchmarks).",
    )
    parser.add_argument(
        "--decay-m",
        type=float,
        default=DEFAULT_DECAY_DISTANCE_M,
        help=f"Decay distance in metres (default: {DEFAULT_DECAY_DISTANCE_M}).",
    )
    args = parser.parse_args()

    add_project_features(
        raw_csv_path=args.raw_csv,
        output_csv_path=args.output_csv,
        as_of_date=args.as_of,
        provenance_policy=args.policy,
        decay_distance_m=args.decay_m,
    )


if __name__ == "__main__":
    main()
