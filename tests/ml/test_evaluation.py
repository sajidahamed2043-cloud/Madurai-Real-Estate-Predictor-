"""Unit tests for ml/evaluation helpers (conformal quantile, coverage, LOLO splits, metrics)."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from ml.evaluation.conformal import (
    conformal_quantile_index,
    evaluate_conformal_coverage,
    fit_split_conformal_relative,
    predict_conformal_intervals,
    relative_nonconformity_scores,
)
from ml.evaluation.metrics import compute_eval_metrics, compute_residual_table
from ml.evaluation.splits import iter_leave_one_locality_out, split_train_calibration


def test_conformal_quantile_index_finite_sample_formula() -> None:
    # ceil((n_cal + 1) * (1 - alpha))
    assert conformal_quantile_index(n_cal=9, alpha=0.10) == 9  # ceil(10 * 0.9) = 9
    assert conformal_quantile_index(n_cal=10, alpha=0.10) == 10  # ceil(11 * 0.9) = ceil(9.9) = 10
    assert conformal_quantile_index(n_cal=99, alpha=0.10) == 90  # ceil(100 * 0.9) = 90
    assert conformal_quantile_index(n_cal=100, alpha=0.20) == 81  # ceil(101 * 0.8) = ceil(80.8) = 81
    assert conformal_quantile_index(n_cal=960, alpha=0.10) == 865  # ceil(961 * 0.9) = ceil(864.9) = 865
    # Clamped to n_cal when ceil((n_cal + 1) * (1 - alpha)) > n_cal
    assert conformal_quantile_index(n_cal=5, alpha=0.05) == 5

    with pytest.raises(ValueError):
        conformal_quantile_index(n_cal=0, alpha=0.10)
    with pytest.raises(ValueError):
        conformal_quantile_index(n_cal=10, alpha=0.0)
    with pytest.raises(ValueError):
        conformal_quantile_index(n_cal=10, alpha=1.0)


def test_split_conformal_relative_fit_predict_and_coverage() -> None:
    # Calibration relative scores: [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45]
    y_cal_pred = np.full(9, 1000.0)
    y_cal = y_cal_pred * (1.0 + np.array([0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45]))
    scores = relative_nonconformity_scores(y_cal, y_cal_pred)
    assert np.allclose(scores, [0.05, 0.10, 0.15, 0.20, 0.25, 0.30, 0.35, 0.40, 0.45])

    # For n_cal=9, coverage=0.80 -> alpha=0.20 -> ceil(10 * 0.8) = 8 -> 8th sorted score = 0.40
    fit = fit_split_conformal_relative(y_cal, y_cal_pred, coverage=0.80)
    assert fit["n_cal"] == 9
    assert fit["quantile_rank_1based"] == 8
    assert fit["q_hat_relative"] == pytest.approx(0.40, abs=1e-6)

    y_pred_test = np.array([1000.0, 2000.0, 1000.0, 1000.0])
    lo, hi = predict_conformal_intervals(y_pred_test, fit["q_hat_relative"])
    assert np.allclose(lo, [600.0, 1200.0, 600.0, 600.0])
    assert np.allclose(hi, [1400.0, 2800.0, 1400.0, 1400.0])

    # 3 of 4 covered (including exact boundary 1400.0), 1 outside (1500.0)
    y_true_test = np.array([1000.0, 2500.0, 1400.0, 1500.0])
    cov = evaluate_conformal_coverage(y_true_test, lo, hi)
    assert cov["sample_count"] == 4
    assert cov["empirical_coverage"] == pytest.approx(0.75, abs=1e-4)
    # Widths: [800, 1600, 800, 800] -> mean 1000.0, median 800.0
    assert cov["mean_width_inr"] == pytest.approx(1000.0, abs=1e-2)
    assert cov["median_width_inr"] == pytest.approx(800.0, abs=1e-2)


def test_leave_one_locality_out_split_disjoint_and_complete() -> None:
    df = pd.DataFrame(
        {
            "locality_name": ["B", "A", "C", "A", "B", "C", "A"],
            "x": [1, 2, 3, 4, 5, 6, 7],
        }
    )
    folds = list(iter_leave_one_locality_out(df, locality_col="locality_name"))
    assert [loc for loc, _, _ in folds] == ["A", "B", "C"]

    all_test_indices = []
    for loc, tr_idx, te_idx in folds:
        assert len(tr_idx) + len(te_idx) == len(df)
        assert set(tr_idx).isdisjoint(set(te_idx))
        assert set(df.iloc[te_idx]["locality_name"]) == {loc}
        assert loc not in set(df.iloc[tr_idx]["locality_name"])
        all_test_indices.extend(te_idx.tolist())

    assert sorted(all_test_indices) == list(range(len(df)))


def test_split_train_calibration_preserves_all_localities() -> None:
    X = pd.DataFrame(
        {
            "locality_name": ["Loc1"] * 20 + ["Loc2"] * 20 + ["Loc3"] * 20,
            "val": np.arange(60, dtype=float),
        }
    )
    y = np.linspace(1000.0, 5000.0, 60)
    X_prop, X_cal, y_prop, y_cal = split_train_calibration(
        X, y, stratify_col="locality_name", cal_size=0.20, random_state=42
    )
    assert len(X_prop) == 48
    assert len(X_cal) == 12
    assert set(X_cal["locality_name"].unique()) == {"Loc1", "Loc2", "Loc3"}
    assert len(y_prop) == 48 and len(y_cal) == 12


def test_compute_eval_metrics_and_residual_table() -> None:
    y_true = np.array([1000.0, 2000.0, 4000.0, 5000.0])
    y_pred = np.array([1100.0, 1800.0, 4000.0, 4500.0])
    m = compute_eval_metrics(y_true, y_pred)
    # Abs pct errors: 10%, 10%, 0%, 10% -> MAPE = 7.5%
    assert m["mape"] == pytest.approx(7.5, abs=1e-4)
    assert m["sample_count"] == 4

    tbl = compute_residual_table(["core", "core", "rural", "rural"], y_true, y_pred, "zone_type")
    assert list(tbl["zone_type"]) == ["core", "rural"]
    assert int(tbl.loc[tbl["zone_type"] == "core", "sample_count"].iloc[0]) == 2
