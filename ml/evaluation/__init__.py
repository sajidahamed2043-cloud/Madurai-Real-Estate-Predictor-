"""Model evaluation, residual analysis, LOLO CV, and split conformal helpers."""

from ml.evaluation.conformal import (
    conformal_quantile_index,
    evaluate_conformal_coverage,
    fit_split_conformal_relative,
    predict_conformal_intervals,
    relative_nonconformity_scores,
)
from ml.evaluation.metrics import (
    build_predicted_decile_labels,
    compute_eval_metrics,
    compute_residual_table,
)
from ml.evaluation.models import MODEL_KEYS, MODEL_LABELS, fit_and_predict_model
from ml.evaluation.splits import iter_leave_one_locality_out, split_train_calibration

__all__ = [
    "MODEL_KEYS",
    "MODEL_LABELS",
    "build_predicted_decile_labels",
    "compute_eval_metrics",
    "compute_residual_table",
    "conformal_quantile_index",
    "evaluate_conformal_coverage",
    "fit_and_predict_model",
    "fit_split_conformal_relative",
    "iter_leave_one_locality_out",
    "predict_conformal_intervals",
    "relative_nonconformity_scores",
    "split_train_calibration",
]
