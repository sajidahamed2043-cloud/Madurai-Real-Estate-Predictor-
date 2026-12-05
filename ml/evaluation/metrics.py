"""Regression evaluation metrics (MAE, RMSE, MAPE, R2) and grouped residual tables."""

from __future__ import annotations

from typing import Dict, Sequence, Union

import numpy as np
import pandas as pd

from ml.training.metrics import compute_regression_metrics


def compute_eval_metrics(
    y_true: Union[np.ndarray, Sequence[float]],
    y_pred: Union[np.ndarray, Sequence[float]],
) -> Dict[str, float]:
    """Compute MAE, RMSE, MAPE (%), R2, and sample_count."""
    base = compute_regression_metrics(y_true, y_pred)
    y_t = np.asarray(y_true, dtype=np.float64)
    y_p = np.asarray(y_pred, dtype=np.float64)

    if np.any(y_t <= 0.0):
        raise ValueError("MAPE requires strictly positive y_true values.")

    mape = float(np.mean(np.abs((y_t - y_p) / y_t)) * 100.0)
    return {
        "mae": base["mae"],
        "rmse": base["rmse"],
        "mape": round(mape, 4),
        "r2": base["r2"],
        "sample_count": int(base["sample_count"]),
    }


def build_predicted_decile_labels(
    y_pred: Union[np.ndarray, Sequence[float]],
    n_bins: int = 10,
) -> pd.Series:
    """Assign ordered predicted-price decile labels (D01..D10) with INR/sqft ranges."""
    s = pd.Series(np.asarray(y_pred, dtype=np.float64))
    bins = pd.qcut(s, q=n_bins, duplicates="drop")
    categories = list(bins.cat.categories)
    label_map = {
        cat: f"D{idx + 1:02d} ({cat.left:,.0f}-{cat.right:,.0f})"
        for idx, cat in enumerate(categories)
    }
    return bins.map(label_map).astype(str)


def compute_residual_table(
    group_values: Sequence[str],
    y_true: Union[np.ndarray, Sequence[float]],
    y_pred: Union[np.ndarray, Sequence[float]],
    group_name: str,
) -> pd.DataFrame:
    """Compute signed and percentage residual summary statistics grouped by ``group_values``.

    Signed residual is ``y_true - y_pred`` (positive = model under-predicted;
    negative = model over-predicted).
    """
    y_t = np.asarray(y_true, dtype=np.float64)
    y_p = np.asarray(y_pred, dtype=np.float64)
    signed = y_t - y_p
    pct_signed = (signed / y_t) * 100.0
    abs_pct = np.abs(pct_signed)

    df = pd.DataFrame(
        {
            group_name: list(group_values),
            "y_true": y_t,
            "y_pred": y_p,
            "signed_err": signed,
            "abs_err": np.abs(signed),
            "pct_signed_err": pct_signed,
            "abs_pct_err": abs_pct,
        }
    )

    rows = []
    for key, grp in df.groupby(group_name, sort=True):
        rows.append(
            {
                group_name: str(key),
                "sample_count": int(len(grp)),
                "mean_actual": round(float(grp["y_true"].mean()), 2),
                "mean_predicted": round(float(grp["y_pred"].mean()), 2),
                "mean_signed_err": round(float(grp["signed_err"].mean()), 2),
                "median_signed_err": round(float(grp["signed_err"].median()), 2),
                "mae": round(float(grp["abs_err"].mean()), 2),
                "mean_pct_err": round(float(grp["pct_signed_err"].mean()), 2),
                "median_abs_pct_err": round(float(grp["abs_pct_err"].median()), 2),
                "mape": round(float(grp["abs_pct_err"].mean()), 2),
                "p90_abs_pct_err": round(float(np.quantile(grp["abs_pct_err"], 0.90)), 2),
            }
        )
    return pd.DataFrame(rows)
