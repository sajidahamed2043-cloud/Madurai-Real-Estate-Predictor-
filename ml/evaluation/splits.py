"""Deterministic split helpers for Leave-One-Locality-Out CV and stratified calibration."""

from __future__ import annotations

from typing import Iterator, Tuple

import numpy as np
import pandas as pd
from sklearn.model_selection import train_test_split


def iter_leave_one_locality_out(
    df: pd.DataFrame,
    locality_col: str = "locality_name",
) -> Iterator[Tuple[str, np.ndarray, np.ndarray]]:
    """Yield ``(locality_name, train_pos_idx, test_pos_idx)`` for every unique locality in sorted order."""
    if locality_col not in df.columns:
        raise ValueError(f"Column '{locality_col}' not found in DataFrame.")
    localities = sorted(str(loc) for loc in df[locality_col].dropna().unique())
    if len(localities) < 2:
        raise ValueError(f"Leave-one-locality-out requires >= 2 localities; found {len(localities)}.")

    col_vals = df[locality_col].astype(str).to_numpy()
    all_idx = np.arange(len(df), dtype=np.int64)
    for loc in localities:
        test_mask = col_vals == loc
        test_idx = all_idx[test_mask]
        train_idx = all_idx[~test_mask]
        yield loc, train_idx, test_idx


def split_train_calibration(
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    *,
    stratify_col: str = "locality_name",
    cal_size: float = 0.20,
    random_state: int = 42,
) -> Tuple[pd.DataFrame, pd.DataFrame, np.ndarray, np.ndarray]:
    """Split training rows into proper-training and calibration subsets, stratified by locality."""
    if stratify_col not in X_train.columns:
        raise ValueError(f"Stratify column '{stratify_col}' not found in X_train.")
    X_prop, X_cal, y_prop, y_cal = train_test_split(
        X_train,
        y_train,
        test_size=cal_size,
        random_state=random_state,
        stratify=X_train[stratify_col],
    )
    return X_prop, X_cal, np.asarray(y_prop, dtype=np.float64), np.asarray(y_cal, dtype=np.float64)
