"""Validation and sanity-check script for the synthetic Madurai land parcel dataset.

CLI Usage:
    python -m ml.data_generation.validate
    python -m ml.data_generation.validate --csv data/raw/parcels_synthetic.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import Iterable, List

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_CSV_PATH = ROOT_DIR / "data" / "raw" / "parcels_synthetic.csv"

DISTANCE_COLUMNS: List[str] = [
    "dist_main_road_km",
    "dist_bus_stand_km",
    "dist_railway_km",
    "dist_hospital_km",
    "dist_school_km",
    "dist_commercial_hub_km",
    "dist_city_centre_km",
]


def validate_parcels_df(df: pd.DataFrame) -> None:
    """Print summary statistics and raise ValueError with a clear message if any sanity rule fails."""
    print("=" * 82)
    print("MADURAI LAND PRICE INTELLIGENCE -- SYNTHETIC DATASET VALIDATION REPORT")
    print("NOTICE: All records validated below are SYNTHETIC (is_synthetic=True).")
    print("=" * 82)
    print(f"\nTotal rows: {len(df)}")

    loc_col = "locality_name" if "locality_name" in df.columns else "locality_id"

    # 1. land_type x zone_type crosstab
    print("\n--- 1. Land Type x Zone Type Crosstab ---")
    if "zone_type" in df.columns:
        crosstab = pd.crosstab(df["land_type"], df["zone_type"], margins=True)
        print(crosstab.to_string())
    else:
        print("zone_type column not present in DataFrame.")

    # 2. Mean price per locality sorted
    print("\n--- 2. Mean price_per_sqft per Locality (Sorted Descending) ---")
    if "zone_type" in df.columns:
        loc_means_sorted = (
            df.groupby([loc_col, "zone_type"])["price_per_sqft"]
            .agg(mean="mean", std="std", min="min", median="median", max="max", count="count")
            .reset_index()
            .sort_values(by="mean", ascending=False)
            .round(2)
        )
        print(loc_means_sorted.to_string(index=False))
    else:
        loc_means_sorted = (
            df.groupby(loc_col)["price_per_sqft"]
            .agg(mean="mean", std="std", min="min", median="median", max="max", count="count")
            .reset_index()
            .sort_values(by="mean", ascending=False)
            .round(2)
        )
        print(loc_means_sorted.to_string(index=False))

    # 3. Check within-zone locality means differ by at least 15%
    print("\n--- 3. Within-Zone Locality Mean Spread Check (Min 15% Spread Required) ---")
    zone_spread_errors: List[str] = []
    if "zone_type" in df.columns:
        for zone in ["core", "developed", "developing", "peripheral"]:
            zone_subset = df[df["zone_type"] == zone]
            if zone_subset.empty:
                continue
            z_means = zone_subset.groupby(loc_col)["price_per_sqft"].mean()
            min_mean = float(z_means.min())
            max_mean = float(z_means.max())
            spread_pct = ((max_mean - min_mean) / min_mean) * 100.0
            print(
                f"  Zone '{zone:<10}': min={min_mean:8.2f}, max={max_mean:8.2f}, "
                f"spread={spread_pct:6.2f}% (required >= 15.0%)"
            )
            if spread_pct < 15.0:
                zone_spread_errors.append(
                    f"Zone '{zone}' within-zone locality mean spread is only {spread_pct:.2f}% (< 15.0%)."
                )

    # 4. price_per_sqft describe() per land_type
    print("\n--- 4. price_per_sqft describe() per land_type ---")
    land_type_desc = df.groupby("land_type")["price_per_sqft"].describe().round(2)
    print(land_type_desc.to_string())

    # 5. Null check
    print("\n--- 5. Null Check per Column ---")
    null_counts = df.isnull().sum()
    print(null_counts.to_string())
    total_nulls = int(null_counts.sum())
    print(f"Total null values across dataset: {total_nulls}")

    # 6. Pearson Correlation of price_per_sqft with each distance feature
    print("\n--- 6. Pearson Correlation of price_per_sqft with Distance Features ---")
    correlations = {}
    for col in DISTANCE_COLUMNS:
        if col in df.columns:
            corr_val = float(df["price_per_sqft"].corr(df[col]))
            correlations[col] = corr_val
            print(f"  corr(price_per_sqft, {col:<24}) = {corr_val:+.4f}")

    # 7. Correlation matrix between distance features (flag pairs above 0.85)
    print("\n--- 7. Distance Features Correlation Matrix & Collinearity Check ---")
    dist_df = df[[c for c in DISTANCE_COLUMNS if c in df.columns]]
    dist_corr_matrix = dist_df.corr().round(4)
    print(dist_corr_matrix.to_string())

    flagged_pairs: List[str] = []
    cols = list(dist_df.columns)
    for i in range(len(cols)):
        for j in range(i + 1, len(cols)):
            col1 = cols[i]
            col2 = cols[j]
            r = abs(float(dist_corr_matrix.loc[col1, col2]))
            if r > 0.85:
                flag_msg = f"HIGH COLLINEARITY (|r| > 0.85): {col1} <-> {col2} (r = {r:.4f})"
                flagged_pairs.append(flag_msg)
                print(f"  [FLAG] {flag_msg}")

    if not flagged_pairs:
        print("  [OK] No distance feature pair exceeds 0.85 correlation threshold.")

    # 8. Enforce sanity rules
    errors: List[str] = []

    if total_nulls > 0:
        errors.append(f"Dataset contains {total_nulls} null values (expected 0).")

    unique_localities = int(df[loc_col].nunique())
    if unique_localities != 18:
        errors.append(f"Expected 18 unique localities, found {unique_localities}.")

    non_positive_prices = int((df["price_per_sqft"] <= 0).sum())
    if non_positive_prices > 0:
        errors.append(
            f"Sanity rule broken: {non_positive_prices} rows have price_per_sqft <= 0."
        )

    guideline_exceeds_price = int(
        (df["guideline_value_per_sqft"] > df["price_per_sqft"]).sum()
    )
    if guideline_exceeds_price > 0:
        errors.append(
            f"Sanity rule broken: {guideline_exceeds_price} rows have guideline_value_per_sqft > price_per_sqft."
        )

    area_out_of_bounds = int(
        ((df["area_sqft"] < 200.0) | (df["area_sqft"] > 20000.0)).sum()
    )
    if area_out_of_bounds > 0:
        errors.append(
            f"Sanity rule broken: {area_out_of_bounds} rows have area_sqft outside [200, 20000] sq.ft."
        )

    if "is_synthetic" in df.columns:
        non_synthetic = int((~df["is_synthetic"].astype(bool)).sum())
        if non_synthetic > 0:
            errors.append(
                f"Sanity rule broken: {non_synthetic} rows do not have is_synthetic=True."
            )

    for col, corr_val in correlations.items():
        if corr_val >= 0.0:
            errors.append(
                f"Sanity rule broken: correlation between price_per_sqft and {col} is {corr_val:+.4f} (expected negative)."
            )

    # Check agricultural restriction
    if "zone_type" in df.columns:
        core_agri = int(((df["zone_type"] == "core") & (df["land_type"] == "agricultural")).sum())
        if core_agri > 0:
            errors.append(f"Sanity rule broken: found {core_agri} agricultural parcels in core zone (expected 0).")

    if zone_spread_errors:
        errors.extend(zone_spread_errors)

    if errors:
        print("\n[VALIDATION FAILED]")
        for err in errors:
            print(f"  - {err}")
        raise ValueError("Synthetic dataset validation failed: " + "; ".join(errors))

    print("\n[VALIDATION PASSED] All sanity rules, bounds, and negative distance correlations verified.")


def main(argv: Iterable[str] | None = None) -> None:
    """CLI entrypoint for dataset validation."""
    parser = argparse.ArgumentParser(
        description="Validate the generated synthetic Madurai land parcel CSV."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_CSV_PATH,
        help=f"Path to synthetic parcels CSV (default: {DEFAULT_CSV_PATH}).",
    )
    args = parser.parse_args(list(argv) if argv is not None else None)

    if not args.csv.exists():
        print(f"[ERROR] CSV file not found at {args.csv}", file=sys.stderr)
        sys.exit(1)

    df = pd.read_csv(args.csv)
    try:
        validate_parcels_df(df)
    except ValueError as exc:
        print(f"\nFATAL: {exc}", file=sys.stderr)
        sys.exit(1)

    # Validate infrastructure projects and enriched dataset if available
    try:
        from ml.data_generation.projects import MADURAI_INFRASTRUCTURE_PROJECTS
        from ml.data_generation.validate_projects import (
            DEFAULT_PROCESSED_CSV,
            validate_enriched_parcels,
            validate_projects_metadata,
        )

        validate_projects_metadata(MADURAI_INFRASTRUCTURE_PROJECTS)
        if DEFAULT_PROCESSED_CSV.exists():
            validate_enriched_parcels(DEFAULT_PROCESSED_CSV)
    except Exception as exc:
        print(f"\n[PROJECT VALIDATION WARNING]: {exc}", file=sys.stderr)


if __name__ == "__main__":
    main()
