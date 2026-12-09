"""Read-only empirical validation of rule-based reliability levels (v2 structure).

Supports two modes via ``--parcels``:
  1. Fresh validation set (recommended): pass ``--parcels data/processed/validation_fresh.csv``
     (generated with a new seed, e.g. seed 777, never used for training, calibration, or
     threshold selection).
  2. Exploratory fallback: omit ``--parcels`` to evaluate on the existing 2,160 held-out rows
     (960 calibration + 1,200 test from ``scripts/calibrate_conformal.py``, seed=42), labelled
     ``exploratory: structure change was motivated by this same set``.

In both modes, comparables and training-range bounds come strictly from ``train_proper``
(3,840 rows of ``data/processed/parcels_with_projects.csv``) with explicit zero-leakage
assertions. Writes ``docs/evaluation/reliability_validation_v2.md`` without modifying any
model or config.
"""

from __future__ import annotations

import argparse
import datetime
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.reliability.comparables import find_comparables  # noqa: E402
from backend.reliability.config import load_reliability_config  # noqa: E402
from backend.reliability.scoring import (  # noqa: E402
    compute_training_range_bounds,
    extract_calibration_slice_n,
    score_reliability,
)
from ml.evaluation.conformal import predict_conformal_intervals  # noqa: E402
from ml.evaluation.splits import split_train_calibration  # noqa: E402
from ml.preprocessing.pipeline import ParcelPreprocessor  # noqa: E402
from ml.training.config import (  # noqa: E402
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    TARGET_COLUMN,
    load_model_variant,
    resolve_model_dir,
)
from ml.valuation.fair_price import load_calibration, resolve_conformal_quantiles  # noqa: E402

DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "docs" / "evaluation" / "reliability_validation_v2.md"
CAL_FRACTION = 0.20
MIN_LEVEL_ROWS = 30
LEVEL_ORDER = ("High", "Medium", "Low")


def _summarize_slice(df: pd.DataFrame) -> dict[str, Any]:
    n = len(df)
    if n == 0:
        return {
            "count": 0,
            "med_ape": None,
            "p90_ape": None,
            "cov_80": None,
            "cov_90": None,
        }
    apes = df["ape_pct"].to_numpy(dtype=np.float64)
    return {
        "count": n,
        "med_ape": float(np.median(apes)),
        "p90_ape": float(np.percentile(apes, 90.0)),
        "cov_80": float(np.mean(df["covered_80"].to_numpy(dtype=bool)) * 100.0),
        "cov_90": float(np.mean(df["covered_90"].to_numpy(dtype=bool)) * 100.0),
    }


def _fmt_pct(val: float | None) -> str:
    return "n/a" if val is None else f"{val:.2f}%"


def run_validation(
    parcels_path: Optional[Path] = None,
    output_path: Path = DEFAULT_OUTPUT_PATH,
) -> Path:
    config_path = PROJECT_ROOT / "config.yaml"
    rel_cfg = load_reliability_config(config_path)
    variant = load_model_variant(config_path)
    model_dir = resolve_model_dir(variant, config_path)

    model = joblib.load(model_dir / "model.joblib")
    preprocessor = ParcelPreprocessor.load(model_dir / "preprocessor.joblib")
    calibration = load_calibration(model_dir)
    if calibration is None:
        raise FileNotFoundError(f"calibration.json not found in {model_dir}")

    # Load base training/conformal dataset and reproduce exact train_proper split (3,840 rows)
    base_df = pd.read_csv(DEFAULT_DATA_PATH).copy()
    base_df["parcel_id"] = np.arange(1, len(base_df) + 1, dtype=np.int64)

    train_full_df, test_df = train_test_split(
        base_df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    train_proper_df, cal_df, _, _ = split_train_calibration(
        train_full_df,
        train_full_df[TARGET_COLUMN].to_numpy(dtype=np.float64),
        stratify_col="locality_name",
        cal_size=CAL_FRACTION,
        random_state=DEFAULT_RANDOM_SEED,
    )
    assert len(train_proper_df) == 3840 and len(cal_df) == 960 and len(test_df) == 1200

    train_ids = set(int(x) for x in train_proper_df["parcel_id"].tolist())
    # Row fingerprint set (lat, lon, area, price) to assert zero row overlap even across files
    train_fingerprints = set(
        zip(
            train_proper_df["latitude"].round(6),
            train_proper_df["longitude"].round(6),
            train_proper_df["area_sqft"].round(2),
            train_proper_df["price_per_sqft"].round(2),
        )
    )

    if parcels_path is not None:
        eval_path = Path(parcels_path)
        if not eval_path.is_file():
            raise FileNotFoundError(f"Fresh validation parcels CSV not found: {eval_path}")
        eval_df = pd.read_csv(eval_path).copy()
        # Assign disjoint IDs starting well past base_df
        eval_df["parcel_id"] = np.arange(
            len(base_df) + 1, len(base_df) + 1 + len(eval_df), dtype=np.int64
        )
        eval_df["split"] = "fresh"
        dataset_label = (
            f"Fresh synthetic validation set (`{eval_path.as_posix()}`, **{len(eval_df)} rows**, "
            "independent seed; never used for training, calibration, or threshold choice)."
        )
    else:
        eval_df = pd.concat(
            [cal_df.assign(split="calibration"), test_df.assign(split="test")],
            axis=0,
        ).reset_index(drop=True)
        dataset_label = (
            f"Held-out split (**{len(eval_df)} rows** = 960 calibration + 1,200 test, seed=42) — "
            "**exploratory: structure change was motivated by this same set**."
        )

    eval_ids = set(int(x) for x in eval_df["parcel_id"].tolist())
    assert train_ids.isdisjoint(eval_ids), "Leakage detected: train_proper IDs overlap eval set!"
    eval_fingerprints = set(
        zip(
            eval_df["latitude"].round(6),
            eval_df["longitude"].round(6),
            eval_df["area_sqft"].round(2),
            eval_df["price_per_sqft"].round(2),
        )
    )
    assert train_fingerprints.isdisjoint(eval_fingerprints), (
        "Leakage detected: eval set shares exact parcel records with train_proper!"
    )

    # Training-range bounds computed strictly from train_proper
    training_bounds = compute_training_range_bounds(train_proper_df, config=rel_cfg.scoring)

    train_records = [
        {
            "parcel_id": int(r.parcel_id),
            "locality_name": str(r.locality_name),
            "land_type": str(r.land_type),
            "zone_type": str(r.zone_type),
            "area_sqft": float(r.area_sqft),
            "road_width_ft": float(r.road_width_ft),
            "price_per_sqft": float(r.price_per_sqft),
        }
        for r in train_proper_df.itertuples(index=False)
    ]

    y_true = eval_df[TARGET_COLUMN].to_numpy(dtype=np.float64)
    y_pred = np.asarray(model.predict(preprocessor.transform(eval_df)), dtype=np.float64)

    rows_out: list[dict[str, Any]] = []
    failing_reasons_by_level: dict[str, Counter[str]] = {lvl: Counter() for lvl in LEVEL_ORDER}

    for idx, row in enumerate(eval_df.itertuples(index=False)):
        pid = int(row.parcel_id)
        lt = str(row.land_type)
        pred_val = float(y_pred[idx])
        true_val = float(y_true[idx])

        query = {
            "locality_name": str(row.locality_name),
            "land_type": lt,
            "zone_type": str(row.zone_type),
            "area_sqft": float(row.area_sqft),
            "road_width_ft": float(row.road_width_ft),
        }
        comps = find_comparables(
            query,
            train_records,
            k=rel_cfg.comparables.default_k,
            config=rel_cfg.comparables,
        )
        comp_ids = {int(item["parcel_id"]) for item in comps["items"]}
        assert pid not in comp_ids, f"Leakage: query parcel_id={pid} returned as its own comparable!"
        assert comp_ids.issubset(train_ids), "Leakage: comparable drawn outside train_proper!"

        q_80, q_90 = resolve_conformal_quantiles(calibration, land_type=lt)
        lo80, hi80 = predict_conformal_intervals([pred_val], q_80)
        lo90, hi90 = predict_conformal_intervals([pred_val], q_90)
        cov80 = bool(lo80[0] <= true_val <= hi80[0])
        cov90 = bool(lo90[0] <= true_val <= hi90[0])

        cal_slice_n = extract_calibration_slice_n(calibration, lt)
        rel = score_reliability(
            {
                "area_sqft": float(row.area_sqft),
                "road_width_ft": float(row.road_width_ft),
                "land_type": lt,
                "ml_estimate": pred_val,
                "training_bounds": training_bounds,
                "comparables": comps,
                "conformal_half_width": float(q_80),
                "calibration_slice_n": cal_slice_n,
            },
            config=rel_cfg.scoring,
        )
        level = str(rel["level"])
        if level != "High":
            for reason in rel["reasons"]:
                failing_reasons_by_level[level][reason] += 1

        ape_pct = abs(true_val - pred_val) / true_val * 100.0
        rows_out.append(
            {
                "parcel_id": pid,
                "split": str(row.split),
                "land_type": lt,
                "level": level,
                "outside_training_range": bool(rel["outside_training_range"]),
                "ape_pct": ape_pct,
                "covered_80": cov80,
                "covered_90": cov90,
            }
        )

    res_df = pd.DataFrame(rows_out)

    level_stats = {lvl: _summarize_slice(res_df[res_df["level"] == lvl]) for lvl in LEVEL_ORDER}
    overall_stats = _summarize_slice(res_df)
    oor_true_stats = _summarize_slice(res_df[res_df["outside_training_range"]])
    oor_false_stats = _summarize_slice(res_df[~res_df["outside_training_range"]])
    oor_share_pct = (oor_true_stats["count"] / len(res_df) * 100.0) if len(res_df) else 0.0

    # Ordering checks: High <= Medium <= Low (only defined when all 3 levels have rows)
    med_vals = [level_stats[lvl]["med_ape"] for lvl in LEVEL_ORDER]
    p90_vals = [level_stats[lvl]["p90_ape"] for lvl in LEVEL_ORDER]
    med_ordered = (
        all(v is not None for v in med_vals)
        and med_vals[0] <= med_vals[1] <= med_vals[2]
    )
    p90_ordered = (
        all(v is not None for v in p90_vals)
        and p90_vals[0] <= p90_vals[1] <= p90_vals[2]
    )
    small_levels = [lvl for lvl in LEVEL_ORDER if level_stats[lvl]["count"] < MIN_LEVEL_ROWS]

    lines: list[str] = [
        "# Reliability Level Empirical Validation (v2 Structure)",
        "",
        f"- **Generated**: {datetime.date.today().isoformat()}",
        f"- **Model**: `{variant}` (`models_store/{model_dir.name}/`), calibration method `{calibration['method']}` (`q_80={calibration['quantiles']['global']['q_80']}`, `q_90={calibration['quantiles']['global']['q_90']}`)",
        f"- **Evaluation set**: {dataset_label}",
        "- **Comparables & range-bounds pool**: `train_proper` only (**3,840 rows** of `parcels_with_projects.csv`). Runtime assertions verified zero overlap with evaluation rows and zero self-matches.",
        "- **Config policy**: Read-only evaluation using unchanged `config.yaml` thresholds.",
        "",
        "## Ordering & Sample-Size Verdict",
        "",
    ]

    if med_ordered and p90_ordered:
        lines.append(
            "- **Error ordering (High <= Medium <= Low)**: **Holds** for both median APE "
            f"({_fmt_pct(med_vals[0])} <= {_fmt_pct(med_vals[1])} <= {_fmt_pct(med_vals[2])}) "
            f"and 90th-percentile APE ({_fmt_pct(p90_vals[0])} <= {_fmt_pct(p90_vals[1])} <= {_fmt_pct(p90_vals[2])})."
        )
    else:
        lines.append(
            "- **Error ordering (High <= Medium <= Low)**: **VIOLATED** — "
            f"median APE is High={_fmt_pct(med_vals[0])}, Medium={_fmt_pct(med_vals[1])}, Low={_fmt_pct(med_vals[2])} "
            f"({'ordered' if med_ordered else 'NOT ordered'}); "
            f"P90 APE is High={_fmt_pct(p90_vals[0])}, Medium={_fmt_pct(p90_vals[1])}, Low={_fmt_pct(p90_vals[2])} "
            f"({'ordered' if p90_ordered else 'NOT ordered'})."
        )

    if small_levels:
        counts_str = ", ".join(f"{lvl} (n={level_stats[lvl]['count']})" for lvl in small_levels)
        lines.append(f"- **Low-count flag (< {MIN_LEVEL_ROWS} rows)**: **FLAGGED** — {counts_str}.")
    else:
        lines.append(
            f"- **Low-count flag (< {MIN_LEVEL_ROWS} rows)**: None — every level has at least {MIN_LEVEL_ROWS} rows."
        )

    lines.append(
        f"- **Outside training range share**: **{oor_true_stats['count']} / {len(res_df)} rows ({oor_share_pct:.2f}%)**."
    )

    lines.extend(
        [
            "",
            "## Performance by Reliability Level",
            "",
            "| Reliability Level | Rows | Median APE | P90 APE | 80% Conformal Coverage | 90% Conformal Coverage |",
            "| --- | ---: | ---: | ---: | ---: | ---: |",
        ]
    )
    for lvl in LEVEL_ORDER:
        st = level_stats[lvl]
        lines.append(
            f"| {lvl} | {st['count']} | {_fmt_pct(st['med_ape'])} | {_fmt_pct(st['p90_ape'])} | "
            f"{_fmt_pct(st['cov_80'])} | {_fmt_pct(st['cov_90'])} |"
        )
    lines.append(
        f"| **Overall** | **{overall_stats['count']}** | **{_fmt_pct(overall_stats['med_ape'])}** | "
        f"**{_fmt_pct(overall_stats['p90_ape'])}** | **{_fmt_pct(overall_stats['cov_80'])}** | "
        f"**{_fmt_pct(overall_stats['cov_90'])}** |"
    )

    lines.extend(
        [
            "",
            "## Performance by `outside_training_range` Flag",
            "",
            "| `outside_training_range` | Rows | Share | Median APE | P90 APE | 80% Conformal Coverage | 90% Conformal Coverage |",
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
            f"| `false` (in range) | {oor_false_stats['count']} | {100.0 - oor_share_pct:.2f}% | "
            f"{_fmt_pct(oor_false_stats['med_ape'])} | {_fmt_pct(oor_false_stats['p90_ape'])} | "
            f"{_fmt_pct(oor_false_stats['cov_80'])} | {_fmt_pct(oor_false_stats['cov_90'])} |",
            f"| `true` (outside range) | {oor_true_stats['count']} | {oor_share_pct:.2f}% | "
            f"{_fmt_pct(oor_true_stats['med_ape'])} | {_fmt_pct(oor_true_stats['p90_ape'])} | "
            f"{_fmt_pct(oor_true_stats['cov_80'])} | {_fmt_pct(oor_true_stats['cov_90'])} |",
        ]
    )

    lines.extend(
        [
            "",
            "## Performance by Land Type",
            "",
            "| Land Type | Rows | High / Medium / Low | Median APE | P90 APE | 80% Conformal Coverage | 90% Conformal Coverage |",
            "| --- | ---: | --- | ---: | ---: | ---: | ---: |",
        ]
    )
    for lt in sorted(res_df["land_type"].unique()):
        sub = res_df[res_df["land_type"] == lt]
        st = _summarize_slice(sub)
        h_cnt = int((sub["level"] == "High").sum())
        m_cnt = int((sub["level"] == "Medium").sum())
        l_cnt = int((sub["level"] == "Low").sum())
        lines.append(
            f"| {lt} | {st['count']} | {h_cnt} / {m_cnt} / {l_cnt} | {_fmt_pct(st['med_ape'])} | "
            f"{_fmt_pct(st['p90_ape'])} | {_fmt_pct(st['cov_80'])} | {_fmt_pct(st['cov_90'])} |"
        )

    lines.extend(
        [
            "",
            "## Top 3 Most Common Failing Reasons per Level",
            "",
        ]
    )
    for lvl in LEVEL_ORDER:
        lines.append(f"### {lvl} (n={level_stats[lvl]['count']})")
        if lvl == "High":
            lines.append("- None — all reliability signals passed for every High row.")
        else:
            top3 = failing_reasons_by_level[lvl].most_common(3)
            if not top3:
                lines.append("- None recorded (0 rows in this level).")
            else:
                for reason, cnt in top3:
                    pct = (cnt / level_stats[lvl]["count"]) * 100.0 if level_stats[lvl]["count"] else 0.0
                    lines.append(f"- {reason} — **{cnt}** rows ({pct:.1f}%)")
        lines.append("")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
    return output_path


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Validate rule-based reliability levels against held-out or fresh synthetic parcels."
    )
    parser.add_argument(
        "--parcels",
        type=Path,
        default=None,
        help="Optional path to a fresh processed parcels CSV (e.g. data/processed/validation_fresh.csv).",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help=f"Output markdown report path (default: {DEFAULT_OUTPUT_PATH}).",
    )
    args = parser.parse_args()
    out = run_validation(parcels_path=args.parcels, output_path=args.output)
    print(f"Wrote validation report to {out}")


if __name__ == "__main__":
    main()
