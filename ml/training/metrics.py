"""Evaluation metrics and model comparison routines for land valuation regression.

Provides robust calculation of MAE, RMSE, and R2 with explicit validation of
finite values and mathematical edge cases (e.g. constant targets).
"""

from __future__ import annotations

import math
from typing import Any, Dict, Sequence, Union

import numpy as np


def compute_regression_metrics(
    y_true: Union[np.ndarray, Sequence[float]],
    y_pred: Union[np.ndarray, Sequence[float]],
) -> Dict[str, float]:
    """Calculate MAE, RMSE, and R2 on valuation predictions.

    Parameters
    ----------
    y_true : np.ndarray | Sequence[float]
        Ground-truth target values in INR/sqft.
    y_pred : np.ndarray | Sequence[float]
        Model predictions in INR/sqft.

    Returns
    -------
    Dict[str, float]
        Dictionary with keys: 'mae', 'rmse', 'r2', 'sample_count'.

    Raises
    ------
    ValueError
        If inputs have mismatched lengths, zero samples, or contain non-finite numbers.
    """
    y_t = np.asarray(y_true, dtype=np.float64)
    y_p = np.asarray(y_pred, dtype=np.float64)

    if y_t.ndim != 1 or y_p.ndim != 1:
        raise ValueError(f"Inputs must be 1D arrays, got y_true.shape={y_t.shape}, y_pred.shape={y_p.shape}")

    if len(y_t) == 0:
        raise ValueError("Cannot calculate metrics on empty arrays.")

    if len(y_t) != len(y_p):
        raise ValueError(f"Length mismatch: len(y_true)={len(y_t)} != len(y_pred)={len(y_p)}")

    if not np.all(np.isfinite(y_t)):
        raise ValueError("y_true contains NaN or infinite values.")

    if not np.all(np.isfinite(y_p)):
        raise ValueError("y_pred contains NaN or infinite values.")

    n_samples = len(y_t)
    errors = y_t - y_p

    # Mean Absolute Error
    mae = float(np.mean(np.abs(errors)))

    # Root Mean Squared Error
    rmse = float(np.sqrt(np.mean(errors ** 2)))

    # Coefficient of Determination (R2)
    ss_res = float(np.sum(errors ** 2))
    ss_tot = float(np.sum((y_t - np.mean(y_t)) ** 2))

    if ss_tot == 0.0:
        # Undefined R2 when target has zero variance in test set
        r2 = float("nan")
    else:
        r2 = float(1.0 - (ss_res / ss_tot))

    return {
        "mae": round(mae, 4),
        "rmse": round(rmse, 4),
        "r2": round(r2, 6) if math.isfinite(r2) else float("nan"),
        "sample_count": n_samples,
    }


def compare_models(
    baseline_metrics: Dict[str, float],
    model_metrics: Dict[str, float],
) -> Dict[str, Any]:
    """Compute improvements of a candidate model relative to a naive baseline.

    Definitions:
    - delta_mae = baseline_mae - model_mae (positive value indicates error reduction).
    - delta_rmse = baseline_rmse - model_rmse (positive value indicates error reduction).
    - delta_r2 = model_r2 - baseline_r2 (positive value indicates improved variance explained).
    """
    b_mae = baseline_metrics["mae"]
    m_mae = model_metrics["mae"]
    b_rmse = baseline_metrics["rmse"]
    m_rmse = model_metrics["rmse"]
    b_r2 = baseline_metrics["r2"]
    m_r2 = model_metrics["r2"]

    delta_mae = b_mae - m_mae
    pct_mae = (delta_mae / b_mae * 100.0) if b_mae > 0 else 0.0

    delta_rmse = b_rmse - m_rmse
    pct_rmse = (delta_rmse / b_rmse * 100.0) if b_rmse > 0 else 0.0

    delta_r2 = (m_r2 - b_r2) if (math.isfinite(m_r2) and math.isfinite(b_r2)) else float("nan")

    return {
        "delta_mae": round(delta_mae, 4),
        "pct_mae_improvement": round(pct_mae, 2),
        "delta_rmse": round(delta_rmse, 4),
        "pct_rmse_improvement": round(pct_rmse, 2),
        "delta_r2": round(delta_r2, 6) if math.isfinite(delta_r2) else float("nan"),
        "is_improvement": (delta_mae > 0 and delta_rmse > 0),
    }
