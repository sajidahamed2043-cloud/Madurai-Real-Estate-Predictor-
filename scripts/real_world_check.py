"""Read-only evaluation harness comparing ML estimates against hand-collected asking prices.

Does NOT modify models, conformal quantiles, config thresholds, or the database.
Outputs ``docs/evaluation/real_world_check.md`` (plus optional scatter PNG if matplotlib is installed).

Usage:
    python scripts/real_world_check.py --asking path/to/asking_prices.csv
"""

from __future__ import annotations

import argparse
import datetime
import math
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any, Optional

import joblib
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.model_selection import train_test_split
from sqlalchemy.exc import OperationalError

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
for _p in (PROJECT_ROOT, BACKEND_DIR):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

from app.db.session import SessionLocal  # noqa: E402
from app.services.location_context import build_locality_context  # noqa: E402
from backend.evaluation.asking_prices import load_asking_prices_csv  # noqa: E402
from backend.evaluation.config import EvaluationConfig, load_evaluation_config  # noqa: E402
from backend.guideline.service import query_locality_guideline_summary  # noqa: E402
from backend.reliability.comparables import find_comparables  # noqa: E402
from backend.reliability.config import load_reliability_config  # noqa: E402
from backend.reliability.scoring import (  # noqa: E402
    compute_training_range_bounds,
    extract_calibration_slice_n,
    score_reliability,
)
from ml.preprocessing.pipeline import ParcelPreprocessor  # noqa: E402
from ml.training.config import (  # noqa: E402
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    load_model_variant,
    resolve_model_dir,
)
from ml.valuation.fair_price import load_calibration, resolve_conformal_quantiles  # noqa: E402

DEFAULT_OUTPUT_PATH = PROJECT_ROOT / "docs" / "evaluation" / "real_world_check.md"
FIXTURES_DIR = (PROJECT_ROOT / "tests" / "fixtures").resolve()
FIXTURE_BANNER = "> **TEST FIXTURE: NOT REAL DATA**"


def _is_fixture_input(path: str | Path) -> bool:
    try:
        resolved = Path(path).resolve()
        resolved.relative_to(FIXTURES_DIR)
        return True
    except ValueError:
        return False


def compute_group_metrics(df: pd.DataFrame) -> dict[str, Any]:
    """Compute summary metrics for a slice of evaluated asking-price rows."""
    n = len(df)
    if n == 0:
        return {
            "count": 0,
            "ratio_median": None,
            "ratio_iqr": None,
            "mdape_pct": None,
            "spearman_r": None,
            "in_80_pct": None,
            "in_90_pct": None,
            "guideline_count": 0,
            "asking_vs_guideline_median": None,
            "asking_vs_guideline_iqr": None,
        }

    ratios = df["asking_vs_estimate"].to_numpy(dtype=np.float64)
    q25, q75 = np.percentile(ratios, [25.0, 75.0])
    apes = df["ape_pct"].to_numpy(dtype=np.float64)

    spearman_val: Optional[float] = None
    if n >= 2:
        est_arr = df["ml_estimate"].to_numpy(dtype=np.float64)
        ask_arr = df["asking_per_sqft"].to_numpy(dtype=np.float64)
        if np.std(est_arr) > 0.0 and np.std(ask_arr) > 0.0:
            rho, _ = spearmanr(est_arr, ask_arr)
            if rho is not None and math.isfinite(float(rho)):
                spearman_val = round(float(rho), 4)

    g_series = df["asking_vs_guideline"].dropna().to_numpy(dtype=np.float64)
    if len(g_series) > 0:
        gq25, gq75 = np.percentile(g_series, [25.0, 75.0])
        g_med: Optional[float] = round(float(np.median(g_series)), 4)
        g_iqr: Optional[float] = round(float(gq75 - gq25), 4)
    else:
        g_med = None
        g_iqr = None

    return {
        "count": n,
        "ratio_median": round(float(np.median(ratios)), 4),
        "ratio_iqr": round(float(q75 - q25), 4),
        "mdape_pct": round(float(np.median(apes)), 2),
        "spearman_r": spearman_val,
        "in_80_pct": round(float(np.mean(df["in_80"].to_numpy(dtype=bool)) * 100.0), 2),
        "in_90_pct": round(float(np.mean(df["in_90"].to_numpy(dtype=bool)) * 100.0), 2),
        "guideline_count": int(len(g_series)),
        "asking_vs_guideline_median": g_med,
        "asking_vs_guideline_iqr": g_iqr,
    }


def _fmt_num(val: Optional[float], suffix: str = "", decimals: int = 2) -> str:
    if val is None:
        return "n/a"
    return f"{val:.{decimals}f}{suffix}"


def _build_status_line(n_valid: int, min_rows_for_real_claim: int) -> str:
    if n_valid < min_rows_for_real_claim:
        return f"EXPLORATORY: {n_valid} rows is too few to support general claims"
    return f"{n_valid} rows, hand-collected"


def run_real_world_check(
    asking_csv_path: str | Path,
    *,
    output_path: Optional[Path] = None,
    use_guideline_db: bool = True,
    eval_config: Optional[EvaluationConfig] = None,
    title_suffix: str = "",
) -> dict[str, Any]:
    """Run read-only evaluation on ``asking_csv_path`` and write markdown report."""
    is_fixture = _is_fixture_input(asking_csv_path)
    if output_path is None:
        resolved_out = (
            Path(tempfile.gettempdir()) / "real_world_check_fixture.md"
            if is_fixture
            else DEFAULT_OUTPUT_PATH
        )
    else:
        resolved_out = Path(output_path)

    if is_fixture and resolved_out.resolve() == DEFAULT_OUTPUT_PATH.resolve():
        raise ValueError(
            "Refusing to write docs/evaluation/real_world_check.md from a tests/fixtures/ input. "
            "Pass a temporary output path outside the repo or omit --output."
        )

    cfg = eval_config if eval_config is not None else load_evaluation_config()
    load_res = load_asking_prices_csv(asking_csv_path, config=cfg)

    config_path = PROJECT_ROOT / "config.yaml"
    variant = load_model_variant(config_path)
    model_dir = resolve_model_dir(variant, config_path)
    model = joblib.load(model_dir / "model.joblib")
    preprocessor = ParcelPreprocessor.load(model_dir / "preprocessor.joblib")
    calibration = load_calibration(model_dir)
    rel_cfg = load_reliability_config(config_path)

    parcels_df = pd.read_csv(DEFAULT_DATA_PATH)
    train_df, _ = train_test_split(
        parcels_df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    training_bounds = compute_training_range_bounds(train_df, config=rel_cfg.scoring)

    loc_name_to_id = {
        str(row.locality_name): int(row.locality_id)
        for row in parcels_df[["locality_id", "locality_name"]].drop_duplicates().itertuples(index=False)
    }

    evaluated_rows: list[dict[str, Any]] = []
    db_session = SessionLocal() if use_guideline_db else None
    try:
        for row in load_res.valid_rows:
            lid = loc_name_to_id[row.locality_name]
            ctx = build_locality_context(lid, parcels_df)
            parcel_row = {
                **ctx["model_features"],
                "land_type": row.land_type,
                "area_sqft": row.area_sqft,
                "road_width_ft": cfg.default_road_width_ft,
            }
            encoded = preprocessor.transform(pd.DataFrame([parcel_row]))
            ml_est = float(model.predict(encoded)[0])

            if calibration is not None:
                q_80, q_90 = resolve_conformal_quantiles(calibration, land_type=row.land_type)
            else:
                q_80, q_90 = 0.10, 0.15
            lo80 = ml_est * max(0.0, 1.0 - q_80)
            hi80 = ml_est * (1.0 + q_80)
            lo90 = ml_est * max(0.0, 1.0 - q_90)
            hi90 = ml_est * (1.0 + q_90)

            comps = find_comparables(
                parcel_row, parcels_df, k=rel_cfg.comparables.default_k, config=rel_cfg.comparables
            )
            cal_n = extract_calibration_slice_n(calibration, row.land_type)
            rel = score_reliability(
                {
                    "area_sqft": row.area_sqft,
                    "road_width_ft": cfg.default_road_width_ft,
                    "land_type": row.land_type,
                    "ml_estimate": ml_est,
                    "training_bounds": training_bounds,
                    "comparables": comps,
                    "conformal_half_width": float(q_80),
                    "calibration_slice_n": cal_n,
                },
                config=rel_cfg.scoring,
            )

            guideline_med: Optional[float] = None
            asking_vs_guideline: Optional[float] = None
            if db_session is not None:
                try:
                    g_sum = query_locality_guideline_summary(
                        db_session,
                        locality_name=row.locality_name,
                        land_type=row.land_type,
                        asking_price_per_sqft=row.asking_per_sqft,
                        predicted_price_per_sqft=ml_est,
                    )
                    # Strict land_type real rows only
                    if g_sum.get("available") and not g_sum.get("fallback_land_type_used"):
                        guideline_med = float(g_sum["median"])
                        if guideline_med > 0.0:
                            asking_vs_guideline = row.asking_per_sqft / guideline_med
                except OperationalError:
                    guideline_med = None

            ratio = row.asking_per_sqft / ml_est
            ape_pct = abs(ml_est - row.asking_per_sqft) / row.asking_per_sqft * 100.0
            factor = cfg.max_asking_per_sqft_outlier_factor
            is_outlier = bool(ratio > factor or ratio < (1.0 / factor))

            evaluated_rows.append(
                {
                    "row_number": row.row_number,
                    "locality_name": row.locality_name,
                    "land_type": row.land_type,
                    "area_sqft": row.area_sqft,
                    "asking_per_sqft": row.asking_per_sqft,
                    "ml_estimate": round(ml_est, 2),
                    "asking_vs_estimate": ratio,
                    "ape_pct": ape_pct,
                    "in_80": bool(lo80 <= row.asking_per_sqft <= hi80),
                    "in_90": bool(lo90 <= row.asking_per_sqft <= hi90),
                    "reliability_level": str(rel["level"]),
                    "guideline_median": guideline_med,
                    "asking_vs_guideline": asking_vs_guideline,
                    "is_outlier": is_outlier,
                    "source_note": row.source_note,
                }
            )
    finally:
        if db_session is not None:
            db_session.close()

    eval_df = pd.DataFrame(evaluated_rows)
    n_valid = len(eval_df)
    status_line = _build_status_line(n_valid, cfg.min_rows_for_real_claim)
    overall = compute_group_metrics(eval_df) if n_valid > 0 else compute_group_metrics(pd.DataFrame())

    rel_counts = (
        eval_df["reliability_level"].value_counts().to_dict() if n_valid > 0 else {}
    )
    outliers_df = eval_df[eval_df["is_outlier"]] if n_valid > 0 else pd.DataFrame()
    source_counts = Counter(r["source_note"] for r in evaluated_rows)

    # Optional scatter PNG if matplotlib is installed
    plot_note = "Scatter plot skipped (`matplotlib` is not installed in `.venv`)."
    if n_valid >= 2:
        try:
            import matplotlib.pyplot as plt  # type: ignore

            png_path = resolved_out.with_suffix(".png")
            fig, ax = plt.subplots(figsize=(6, 4.5))
            ax.scatter(eval_df["ml_estimate"], eval_df["asking_per_sqft"], alpha=0.8)
            lim = max(eval_df["ml_estimate"].max(), eval_df["asking_per_sqft"].max()) * 1.05
            ax.plot([0, lim], [0, lim], linestyle="--", linewidth=1)
            ax.set_xlabel("ML Estimate (INR / sq ft)")
            ax.set_ylabel("Hand-Collected Asking Price (INR / sq ft)")
            ax.set_title("ML Estimate vs Hand-Collected Asking Price")
            fig.tight_layout()
            fig.savefig(png_path, dpi=120)
            plt.close(fig)
            plot_note = f"Scatter plot written to `{png_path.name}`."
        except ImportError:
            pass

    title = f"# Real-World Asking-Price Check{(' — ' + title_suffix) if title_suffix else ''}"
    lines: list[str] = []
    if is_fixture:
        lines.extend([FIXTURE_BANNER, ""])
    lines.extend([
        f"**Status**: {status_line}",
        "",
        title,
        "",
        f"- **Generated**: {datetime.date.today().isoformat()}",
        f"- **Input file**: `{Path(asking_csv_path).as_posix()}`",
        f"- **Rows**: **{n_valid} valid**, **{len(load_res.rejected_rows)} rejected** (total {load_res.total_rows})",
        f"- **Model**: `{variant}` (`default_road_width_ft={cfg.default_road_width_ft}`)",
        f"- **Plot**: {plot_note}",
        "",
        "## Overall Summary",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Valid rows (N) | {overall['count']} |",
        f"| Asking / Estimate ratio — median (IQR) | {_fmt_num(overall['ratio_median'], 'x')} ({_fmt_num(overall['ratio_iqr'], 'x')}) |",
        f"| MdAPE (estimate vs asking) | {_fmt_num(overall['mdape_pct'], '%')} |",
        f"| Spearman rank correlation (estimate vs asking) | {_fmt_num(overall['spearman_r'], '', 4)} |",
        f"| Asking inside 80% conformal range | {_fmt_num(overall['in_80_pct'], '%')} |",
        f"| Asking inside 90% conformal range | {_fmt_num(overall['in_90_pct'], '%')} |",
        f"| Asking / Guideline ratio — median (IQR, n={overall['guideline_count']}) | {_fmt_num(overall['asking_vs_guideline_median'], 'x')} ({_fmt_num(overall['asking_vs_guideline_iqr'], 'x')}) |",
        f"| Reliability levels (High / Medium / Low) | {rel_counts.get('High', 0)} / {rel_counts.get('Medium', 0)} / {rel_counts.get('Low', 0)} |",
        f"| Flagged outliers (ratio > {cfg.max_asking_per_sqft_outlier_factor:g}x or < {1.0/cfg.max_asking_per_sqft_outlier_factor:.2f}x, retained in metrics) | {len(outliers_df)} |",
        "",
        "## Breakdown by Land Type",
        "",
        "| Land Type | N | Ratio Median (IQR) | MdAPE | Spearman r | In 80% | In 90% |",
        "| --- | ---: | --- | ---: | ---: | ---: | ---: |",
    ])

    if n_valid > 0:
        for lt in sorted(eval_df["land_type"].unique()):
            st = compute_group_metrics(eval_df[eval_df["land_type"] == lt])
            lines.append(
                f"| {lt} | {st['count']} | {_fmt_num(st['ratio_median'], 'x')} ({_fmt_num(st['ratio_iqr'], 'x')}) | "
                f"{_fmt_num(st['mdape_pct'], '%')} | {_fmt_num(st['spearman_r'], '', 4)} | "
                f"{_fmt_num(st['in_80_pct'], '%')} | {_fmt_num(st['in_90_pct'], '%')} |"
            )

    lines.extend(
        [
            "",
            f"## Breakdown by Locality (n >= {cfg.min_rows_per_group}; smaller groups pooled)",
            "",
            "| Locality | N | Ratio Median (IQR) | MdAPE | Spearman r | In 80% | In 90% |",
            "| --- | ---: | --- | ---: | ---: | ---: | ---: |",
        ]
    )

    if n_valid > 0:
        loc_counts = eval_df["locality_name"].value_counts()
        big_locs = sorted([loc for loc, cnt in loc_counts.items() if cnt >= cfg.min_rows_per_group])
        small_locs = [loc for loc, cnt in loc_counts.items() if cnt < cfg.min_rows_per_group]

        for loc in big_locs:
            st = compute_group_metrics(eval_df[eval_df["locality_name"] == loc])
            lines.append(
                f"| {loc} | {st['count']} | {_fmt_num(st['ratio_median'], 'x')} ({_fmt_num(st['ratio_iqr'], 'x')}) | "
                f"{_fmt_num(st['mdape_pct'], '%')} | {_fmt_num(st['spearman_r'], '', 4)} | "
                f"{_fmt_num(st['in_80_pct'], '%')} | {_fmt_num(st['in_90_pct'], '%')} |"
            )
        if small_locs:
            pooled_df = eval_df[eval_df["locality_name"].isin(small_locs)]
            st = compute_group_metrics(pooled_df)
            lines.append(
                f"| Other localities (pooled, n < {cfg.min_rows_per_group} each) | {st['count']} | "
                f"{_fmt_num(st['ratio_median'], 'x')} ({_fmt_num(st['ratio_iqr'], 'x')}) | "
                f"{_fmt_num(st['mdape_pct'], '%')} | {_fmt_num(st['spearman_r'], '', 4)} | "
                f"{_fmt_num(st['in_80_pct'], '%')} | {_fmt_num(st['in_90_pct'], '%')} |"
            )

    if len(outliers_df) > 0:
        lines.extend(
            [
                "",
                "## Flagged Outliers (retained in metrics)",
                "",
                "| Row | Locality | Land Type | Asking (₹/sq ft) | ML Estimate (₹/sq ft) | Ratio |",
                "| ---: | --- | --- | ---: | ---: | ---: |",
            ]
        )
        for r in outliers_df.itertuples(index=False):
            lines.append(
                f"| {r.row_number} | {r.locality_name} | {r.land_type} | "
                f"₹{r.asking_per_sqft:,.2f} | ₹{r.ml_estimate:,.2f} | {r.asking_vs_estimate:.2f}x |"
            )

    if load_res.rejected_rows:
        lines.extend(["", "## Rejected Rows", ""])
        for rej in load_res.rejected_rows:
            lines.append(f"- Row {rej.row_number} (`{rej.locality_raw or '<empty>'}`): {rej.reason}")

    lines.extend(
        [
            "",
            "## Caveats",
            "",
            "- **Asking prices are not transaction prices**: Listed asking prices include negotiation margin and may differ substantially from closed sale deeds.",
            "- **Hand-collected small sample**: Figures reflect manually noted public listings rather than a comprehensive market census.",
            "- **Synthetic training data**: The LightGBM model and split conformal intervals were trained on synthetic demo parcels, so divergence from real asking prices is expected and informative rather than an error in the harness.",
            "- **No accuracy claim**: These summary statistics describe alignment on this sample only and do not establish general real-world valuation accuracy.",
            "- **No post-hoc tuning**: Results from this check are read-only and were not used to tune the model, conformal quantiles, or any threshold.",
            "- **Sources noted (`source_note`)**:",
        ]
    )
    if source_counts:
        for src, cnt in source_counts.most_common():
            lines.append(f"  - {src}: {cnt} row(s)")
    else:
        lines.append("  - None (0 valid rows).")

    out_path = resolved_out
    out_path.parent.mkdir(parents=True, exist_ok=True)
    md_text = "\n".join(lines) + "\n"
    out_path.write_text(md_text, encoding="utf-8")

    return {
        "output_path": out_path,
        "status_line": status_line,
        "overall": overall,
        "n_valid": n_valid,
        "n_rejected": len(load_res.rejected_rows),
        "n_outliers": len(outliers_df),
        "markdown": md_text,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Read-only evaluation of ML estimates vs hand-collected asking prices."
    )
    parser.add_argument("--asking", type=Path, required=True, help="Path to asking_prices CSV.")
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help=(
            f"Output markdown path (default: {DEFAULT_OUTPUT_PATH}, "
            "or OS temp dir when input is under tests/fixtures/)."
        ),
    )
    parser.add_argument(
        "--no-guideline",
        action="store_true",
        help="Skip querying real guideline values from the local database.",
    )
    args = parser.parse_args()
    res = run_real_world_check(
        args.asking,
        output_path=args.output,
        use_guideline_db=not args.no_guideline,
    )
    print(f"Wrote {res['output_path']} ({res['status_line']})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
