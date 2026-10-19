"""Validation script for Madurai candidate infrastructure projects and enriched proximity features.

CLI Usage:
    python -m ml.data_generation.validate_projects
    python -m ml.data_generation.validate_projects --csv data/processed/parcels_with_projects.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path
from typing import Any, Dict, List, Sequence

import pandas as pd

ROOT_DIR = Path(__file__).resolve().parents[2]
DEFAULT_PROCESSED_CSV = ROOT_DIR / "data" / "processed" / "parcels_with_projects.csv"

from ml.data_generation.projects import MADURAI_INFRASTRUCTURE_PROJECTS  # noqa: E402
from ml.features.config import DEFAULT_STAGE_WEIGHTS, VALID_STAGES, validate_stage_weights  # noqa: E402


def validate_projects_metadata(projects: Sequence[Dict[str, Any]]) -> None:
    """Validate project lifecycle rules, date ordering, stage history, and impact attributes."""
    print("=" * 88)
    print("MADURAI CANDIDATE INFRASTRUCTURE PROJECTS -- VALIDATION REPORT")
    print("NOTICE: All records are UNVERIFIED CANDIDATE DATA (is_verified=False, provenance_status='assumed').")
    print("=" * 88)
    print(f"\nTotal candidate projects seeded: {len(projects)}")

    # Validate global stage weights configuration
    validate_stage_weights(DEFAULT_STAGE_WEIGHTS)

    table_rows = []
    errors: List[str] = []

    for p in projects:
        name = p["name"]
        ptype = p["project_type"]
        status = p["status"]
        ann_date = p["announced_date"]
        appr_date = p.get("approval_date")
        const_date = p.get("construction_start_date")
        comp_date = p.get("completed_date")
        radius = float(p["impact_radius_km"])
        strength = float(p["impact_strength"])
        n_pts = len(p.get("route_points", []))
        history = p.get("stage_history", [])

        table_rows.append(
            {
                "Name": name[:38],
                "Type": ptype,
                "CurrentStatus": status,
                "Announced": str(ann_date),
                "Completed": str(comp_date) if comp_date else "-",
                "Radius(km)": radius,
                "Strength": strength,
                "Waypoints": n_pts,
                "Transitions": len(history),
            }
        )

        # Sanity Rule 1: Radius and strength bounds
        if radius <= 0:
            errors.append(f"Project '{name}' has invalid impact_radius_km: {radius} (must be > 0).")
        if strength <= 0.0 or strength > 1.0:
            errors.append(f"Project '{name}' has invalid impact_strength: {strength} (must be in 0.0-1.0).")

        # Sanity Rule 2: Completed projects must have completed_date
        if status == "completed" and comp_date is None:
            errors.append(f"Project '{name}' has status='completed' but completed_date is None.")

        # Sanity Rule 3: Date chronological consistency
        if appr_date and appr_date < ann_date:
            errors.append(f"Project '{name}' has approval_date ({appr_date}) before announced_date ({ann_date}).")
        if const_date and const_date < ann_date:
            errors.append(f"Project '{name}' has construction_start_date ({const_date}) before announced_date ({ann_date}).")
        if comp_date and const_date and comp_date < const_date:
            errors.append(f"Project '{name}' has completed_date ({comp_date}) before construction_start_date ({const_date}).")
        if comp_date and comp_date < ann_date:
            errors.append(f"Project '{name}' has completed_date ({comp_date}) before announced_date ({ann_date}).")

        # Sanity Rule 4: Stage history consistency
        if not history:
            errors.append(f"Project '{name}' has empty stage_history.")
        prev_date = None
        seen_dates = set()
        for t in history:
            stage = t.get("stage")
            eff_date = t.get("effective_from")
            if stage not in VALID_STAGES:
                errors.append(f"Project '{name}' transition has invalid stage: '{stage}'.")
            if eff_date in seen_dates:
                errors.append(f"Project '{name}' has conflicting transitions on same date: {eff_date}.")
            seen_dates.add(eff_date)
            if prev_date and eff_date < prev_date:
                errors.append(f"Project '{name}' stage history is not sorted chronologically: {eff_date} < {prev_date}.")
            prev_date = eff_date

        # Sanity Rule 5: Linear projects must have at least 4 route waypoints
        if ptype in ("metro", "ring_road") and n_pts < 4:
            errors.append(f"Linear project '{name}' has only {n_pts} route waypoints (expected >= 4).")

    proj_df = pd.DataFrame(table_rows)
    print("\n--- 1. Candidate Infrastructure Projects Summary ---")
    print(proj_df.to_string(index=False))

    if errors:
        print("\n[PROJECT METADATA ERRORS DETECTED]")
        for err in errors:
            print(f"  - {err}")
        raise ValueError("Project metadata validation failed: " + "; ".join(errors))

    print("\n[METADATA OK] All candidate projects passed lifecycle, date ordering, stage history, and radius checks.")


def validate_enriched_parcels(csv_path: Path) -> None:
    """Validate enriched parcels dataset with infrastructure proximity features."""
    if not csv_path.exists():
        print(f"\n[INFO] Enriched dataset not found at {csv_path}. Skipping proximity feature check.")
        return

    print("\n" + "=" * 88)
    print(f"ENRICHED PARCELS DATASET VALIDATION ({csv_path.name})")
    print("=" * 88)

    df = pd.read_csv(csv_path)
    print(f"Total rows: {len(df)}")

    # 1. Nearest project distance describe() in km and m
    dist_col = "nearest_project_distance_km" if "nearest_project_distance_km" in df.columns else "dist_nearest_project_km"
    if dist_col in df.columns:
        print(f"\n--- 2. Nearest Infrastructure Project Distance ({dist_col}) describe() ---")
        print(df[dist_col].describe().round(4).to_string())

    if "nearest_project_distance_m" in df.columns:
        print("\n--- 2b. Nearest Project Distance in Metres (describe) ---")
        print(df["nearest_project_distance_m"].describe().round(2).to_string())

    # 2. Project influence score by locality (mean, sorted)
    inf_col = "weighted_influence_within_5km" if "weighted_influence_within_5km" in df.columns else "project_influence_score"
    loc_col = "locality_name" if "locality_name" in df.columns else "locality_id"
    if inf_col in df.columns:
        print(f"\n--- 3. Project Influence Score ({inf_col}) by Locality (Mean, Sorted Descending) ---")
        loc_inf = (
            df.groupby([loc_col, "zone_type"])[inf_col]
            .agg(mean="mean", std="std", min="min", median="median", max="max")
            .reset_index()
            .sort_values(by="mean", ascending=False)
            .round(4)
        )
        print(loc_inf.to_string(index=False))

        # Flag localities with zero (or near-zero < 0.001) mean influence
        zero_inf_locs = loc_inf[loc_inf["mean"] < 0.001]
        print("\n--- 4. Locality Infrastructure Influence Zero / Low Flag ---")
        if not zero_inf_locs.empty:
            for _, row in zero_inf_locs.iterrows():
                print(f"  [FLAG] Locality '{row[loc_col]}' has zero/negligible influence score (mean={row['mean']:.4f}).")
        else:
            print("  [OK] All 18 localities receive positive infrastructure project influence.")

    print("\n[VALIDATION COMPLETE] Candidate projects and enriched dataset verified.")


def main() -> None:
    """CLI entrypoint."""
    parser = argparse.ArgumentParser(
        description="Validate candidate infrastructure projects and enriched proximity features."
    )
    parser.add_argument(
        "--csv",
        type=Path,
        default=DEFAULT_PROCESSED_CSV,
        help=f"Path to processed parcels CSV with project features (default: {DEFAULT_PROCESSED_CSV}).",
    )
    args = parser.parse_args()

    validate_projects_metadata(MADURAI_INFRASTRUCTURE_PROJECTS)
    validate_enriched_parcels(args.csv)


if __name__ == "__main__":
    main()
