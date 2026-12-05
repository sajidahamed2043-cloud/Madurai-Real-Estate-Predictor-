"""Split conformal prediction helpers using relative nonconformity scores |y - yhat| / yhat."""

from __future__ import annotations

import math
from typing import Dict, Sequence, Tuple, Union

import numpy as np


def conformal_quantile_index(n_cal: int, alpha: float) -> int:
    """Return the 1-based finite-sample conformal rank ``ceil((n_cal + 1) * (1 - alpha))``.

    Clamped to ``[1, n_cal]`` so indexing ``sorted_scores[k - 1]`` is always valid.
    """
    if not isinstance(n_cal, (int, np.integer)) or int(n_cal) < 1:
        raise ValueError(f"n_cal must be an integer >= 1; got {n_cal!r}.")
    if not isinstance(alpha, (int, float, np.floating)) or not (0.0 < float(alpha) < 1.0):
        raise ValueError(f"alpha must be strictly in (0, 1); got {alpha!r}.")

    rank = int(math.ceil((int(n_cal) + 1) * (1.0 - float(alpha))))
    return max(1, min(int(n_cal), rank))


def relative_nonconformity_scores(
    y_true: Union[np.ndarray, Sequence[float]],
    y_pred: Union[np.ndarray, Sequence[float]],
) -> np.ndarray:
    """Compute relative nonconformity scores ``|y_true - y_pred| / y_pred``."""
    y_t = np.asarray(y_true, dtype=np.float64)
    y_p = np.asarray(y_pred, dtype=np.float64)
    if y_t.ndim != 1 or y_p.ndim != 1 or len(y_t) != len(y_p) or len(y_t) == 0:
        raise ValueError("y_true and y_pred must be non-empty 1D arrays of equal length.")
    if np.any(y_p <= 0.0):
        raise ValueError("y_pred must be strictly positive for relative nonconformity scores.")
    return np.abs(y_t - y_p) / y_p


def fit_split_conformal_relative(
    y_cal: Union[np.ndarray, Sequence[float]],
    y_cal_pred: Union[np.ndarray, Sequence[float]],
    coverage: float,
) -> Dict[str, float]:
    """Fit split conformal relative radius ``q_hat`` for target ``coverage`` in (0, 1)."""
    if not (0.0 < float(coverage) < 1.0):
        raise ValueError(f"coverage must be strictly in (0, 1); got {coverage!r}.")
    alpha = 1.0 - float(coverage)
    scores = relative_nonconformity_scores(y_cal, y_cal_pred)
    sorted_scores = np.sort(scores)
    n_cal = len(sorted_scores)
    rank_1based = conformal_quantile_index(n_cal=n_cal, alpha=alpha)
    q_hat = float(sorted_scores[rank_1based - 1])
    return {
        "target_coverage": float(coverage),
        "alpha": round(alpha, 6),
        "n_cal": int(n_cal),
        "quantile_rank_1based": int(rank_1based),
        "q_hat_relative": round(q_hat, 6),
    }


def predict_conformal_intervals(
    y_pred: Union[np.ndarray, Sequence[float]],
    q_hat_relative: float,
) -> Tuple[np.ndarray, np.ndarray]:
    """Return ``(lower, upper)`` intervals ``[yhat * max(0, 1 - q), yhat * (1 + q)]``."""
    y_p = np.asarray(y_pred, dtype=np.float64)
    q = float(q_hat_relative)
    if q < 0.0:
        raise ValueError(f"q_hat_relative must be >= 0; got {q!r}.")
    lower = y_p * max(0.0, 1.0 - q)
    upper = y_p * (1.0 + q)
    return lower, upper


def evaluate_conformal_coverage(
    y_true: Union[np.ndarray, Sequence[float]],
    lower: Union[np.ndarray, Sequence[float]],
    upper: Union[np.ndarray, Sequence[float]],
) -> Dict[str, float]:
    """Compute empirical coverage (inclusive) and mean/median interval width in INR/sqft."""
    y_t = np.asarray(y_true, dtype=np.float64)
    lo = np.asarray(lower, dtype=np.float64)
    hi = np.asarray(upper, dtype=np.float64)
    if not (len(y_t) == len(lo) == len(hi)) or len(y_t) == 0:
        raise ValueError("y_true, lower, and upper must be non-empty arrays of equal length.")

    covered = (y_t >= lo) & (y_t <= hi)
    widths = hi - lo
    return {
        "sample_count": int(len(y_t)),
        "empirical_coverage": round(float(np.mean(covered)), 4),
        "mean_width_inr": round(float(np.mean(widths)), 2),
        "median_width_inr": round(float(np.median(widths)), 2),
    }
