"""SHAP explainability for the Madurai Real Estate Predictor LightGBM model.

Provides:
- ``sample_background_matrix``: reproducible background sampling using the configured seed.
- ``build_explainer``: ``shap.TreeExplainer`` with a LightGBM-regressor guard.
- ``explain_parcel``: single-parcel SHAP breakdown (top 10 + ``other_features``) with
  a strict additivity assertion (tolerance 1e-6).
- ``global_importance``: mean |SHAP| per original feature, aggregating any one-hot
  encoded columns back to their source feature name.
- ``save_global_importance_csv``: optional CSV export to
  ``reports/explainability/global_importance.csv``.
"""

from __future__ import annotations

from pathlib import Path
import threading
from typing import Any, Mapping, Optional, Union

import lightgbm as lgb
import numpy as np
import pandas as pd
import shap

from ml.preprocessing.pipeline import ParcelPreprocessor
from ml.training.config import DEFAULT_RANDOM_SEED, PROJECT_ROOT

DEFAULT_BACKGROUND_SAMPLES = 200
ADDITIVITY_TOLERANCE = 1e-6
DEFAULT_GLOBAL_IMPORTANCE_PATH = (
    PROJECT_ROOT / "reports" / "explainability" / "global_importance.csv"
)
_EXPLAINER_LOCK = threading.Lock()


def _validate_lightgbm_regressor(model: Any) -> None:
    """Refuse non-LightGBM models with a clear TypeError."""
    if not isinstance(model, lgb.LGBMRegressor):
        raise TypeError(
            f"SHAP TreeExplainer in this module only supports lightgbm.LGBMRegressor; "
            f"got {type(model).__name__}."
        )


def sample_background_matrix(
    training_matrix: pd.DataFrame,
    n_samples: int = DEFAULT_BACKGROUND_SAMPLES,
    random_seed: Optional[int] = None,
) -> pd.DataFrame:
    """Draw a reproducible background sample from the encoded training split.

    Reads ``DEFAULT_RANDOM_SEED`` from ``ml.training.config`` when ``random_seed``
    is not explicitly supplied.
    """
    if training_matrix.empty:
        raise ValueError("training_matrix must not be empty.")
    if n_samples <= 0:
        raise ValueError(f"n_samples must be positive, got {n_samples}.")

    seed = DEFAULT_RANDOM_SEED if random_seed is None else int(random_seed)
    sample_size = min(int(n_samples), len(training_matrix))
    return training_matrix.sample(n=sample_size, random_state=seed)


def build_explainer(
    model: lgb.LGBMRegressor,
    background_matrix: pd.DataFrame,
) -> shap.TreeExplainer:
    """Build a ``shap.TreeExplainer`` for a fitted ``LGBMRegressor``.

    Uses ``feature_perturbation="tree_path_dependent"`` because ``LGBMRegressor``
    is trained with native ``categorical_feature`` splits: in ``shap==0.54.1``,
    interventional ``TreeExplainer(model, data=...)`` treats encoded categoricals
    as numeric thresholds and breaks additivity, whereas ``tree_path_dependent``
    uses LightGBM's exact tree-path SHAP values (additive to ~1e-12).
    """
    _validate_lightgbm_regressor(model)
    if background_matrix.empty:
        raise ValueError("background_matrix must not be empty.")

    expected_n_features = getattr(model, "n_features_in_", None)
    if expected_n_features is not None and background_matrix.shape[1] != expected_n_features:
        raise ValueError(
            f"background_matrix has {background_matrix.shape[1]} columns, "
            f"expected {expected_n_features}."
        )

    explainer = shap.TreeExplainer(model, feature_perturbation="tree_path_dependent")
    # Warm up once on a single background row so expected_value is populated
    # before concurrent requests arrive (when shap._cext is unavailable or
    # LightGBM uses native categorical splits, TreeExplainer.__init__ can
    # leave expected_value as None until the first shap_values() call).
    with _EXPLAINER_LOCK:
        explainer.shap_values(background_matrix.iloc[[0]])
    return explainer


def _to_single_row_df(
    parcel_row: Union[pd.DataFrame, pd.Series, Mapping[str, Any]],
) -> pd.DataFrame:
    """Normalize a single parcel input into a 1-row DataFrame."""
    if isinstance(parcel_row, pd.DataFrame):
        if len(parcel_row) != 1:
            raise ValueError(f"parcel_row DataFrame must have exactly 1 row, got {len(parcel_row)}.")
        return parcel_row.copy()
    if isinstance(parcel_row, pd.Series):
        return parcel_row.to_frame().T
    if isinstance(parcel_row, Mapping):
        return pd.DataFrame([dict(parcel_row)])
    raise TypeError(
        f"parcel_row must be a 1-row DataFrame, Series, or Mapping; got {type(parcel_row).__name__}."
    )


def _extract_scalar_expected_value(explainer: shap.TreeExplainer) -> float:
    """Convert ``explainer.expected_value`` (scalar, list, or 1-element array) to float."""
    raw = getattr(explainer, "expected_value", None)
    if raw is None:
        raise RuntimeError(
            "SHAP TreeExplainer.expected_value is None; run shap_values() before reading it."
        )
    arr = np.asarray(raw, dtype=np.float64).reshape(-1)
    if arr.size == 0:
        raise RuntimeError("SHAP TreeExplainer.expected_value is empty.")
    return float(arr[0])


def explain_parcel(
    model: lgb.LGBMRegressor,
    preprocessor: ParcelPreprocessor,
    parcel_row: Union[pd.DataFrame, pd.Series, Mapping[str, Any]],
    explainer: Optional[shap.TreeExplainer] = None,
    top_k: int = 10,
) -> dict[str, Any]:
    """Produce a top-K SHAP breakdown for a single parcel prediction.

    Returns a dictionary containing ``predicted_price_per_sqft``,
    ``base_value_per_sqft``, ``contributions`` (list of
    ``(feature_name, feature_value, shap_value)`` sorted by ``abs(shap_value)``
    descending, at most 10 entries), and ``other_features``.
    Asserts additivity within ``1e-6``.
    """
    _validate_lightgbm_regressor(model)
    if top_k <= 0:
        raise ValueError(f"top_k must be positive, got {top_k}.")

    raw_df = _to_single_row_df(parcel_row)
    encoded_df = preprocessor.transform(raw_df)

    active_explainer = (
        explainer
        if explainer is not None
        else build_explainer(model, encoded_df)
    )

    predicted_price = float(model.predict(encoded_df)[0])
    with _EXPLAINER_LOCK:
        shap_row = np.asarray(active_explainer.shap_values(encoded_df), dtype=np.float64).reshape(-1)
        base_value = _extract_scalar_expected_value(active_explainer)

    feature_names = list(encoded_df.columns)
    all_items: list[tuple[str, Any, float]] = []
    for col_name, shap_val in zip(feature_names, shap_row):
        raw_val = raw_df.iloc[0][col_name] if col_name in raw_df.columns else encoded_df.iloc[0][col_name]
        if isinstance(raw_val, np.generic):
            raw_val = raw_val.item()
        all_items.append((col_name, raw_val, float(shap_val)))

    all_items.sort(key=lambda item: abs(item[2]), reverse=True)
    top_contributions = all_items[:top_k]
    other_features = float(sum(item[2] for item in all_items[top_k:]))

    reconstructed = base_value + sum(item[2] for item in top_contributions) + other_features
    diff = abs(reconstructed - predicted_price)
    if diff > ADDITIVITY_TOLERANCE:
        raise AssertionError(
            f"SHAP additivity check failed: base ({base_value:.6f}) + "
            f"contributions + other ({other_features:.6f}) = {reconstructed:.6f}, "
            f"but model predicted {predicted_price:.6f} (diff={diff:.3e} > {ADDITIVITY_TOLERANCE})."
        )

    return {
        "predicted_price_per_sqft": predicted_price,
        "base_value_per_sqft": base_value,
        "contributions": top_contributions,
        "other_features": other_features,
    }


def _map_encoded_col_to_original(
    encoded_col: str,
    original_features: list[str],
) -> str:
    """Map an encoded column name back to its source feature name.

    ``ParcelPreprocessor`` uses ``OrdinalEncoder``, so every encoded column name
    is identical to its original feature name (1:1 mapping). If an encoder
    produces one-hot columns (e.g. ``<feature>_<category>`` or
    ``<feature>__<category>``), this matches the longest original feature prefix
    followed by ``_`` so dummy columns aggregate back to one source feature.
    """
    if encoded_col in original_features:
        return encoded_col

    candidates = [
        orig
        for orig in original_features
        if encoded_col.startswith(f"{orig}__") or encoded_col.startswith(f"{orig}_")
    ]
    if candidates:
        return max(candidates, key=len)
    return encoded_col


def global_importance(
    model: lgb.LGBMRegressor,
    preprocessor: ParcelPreprocessor,
    sample_df: pd.DataFrame,
    explainer: Optional[shap.TreeExplainer] = None,
) -> pd.DataFrame:
    """Compute mean absolute SHAP value per original feature on ``sample_df``.

    How encoded columns are aggregated back to source features:
    - ``ParcelPreprocessor`` applies ``OrdinalEncoder``, so columns are already
      1:1 with ``preprocessor.numeric_features + preprocessor.categorical_features``.
    - To also support one-hot encoded columns if a one-hot preprocessor is used,
      each encoded column is mapped to its source feature via
      ``_map_encoded_col_to_original``, per-sample SHAP values belonging to the
      same source feature are summed (SHAP additivity across dummy columns of one
      categorical variable), and ``mean(abs(...))`` is taken per source feature.
    """
    _validate_lightgbm_regressor(model)
    if sample_df.empty:
        raise ValueError("sample_df must not be empty.")

    encoded_df = preprocessor.transform(sample_df)
    active_explainer = (
        explainer
        if explainer is not None
        else build_explainer(model, encoded_df)
    )

    with _EXPLAINER_LOCK:
        shap_matrix = np.asarray(active_explainer.shap_values(encoded_df), dtype=np.float64)
    if shap_matrix.ndim == 1:
        shap_matrix = shap_matrix.reshape(1, -1)

    original_features = list(preprocessor.numeric_features) + list(preprocessor.categorical_features)
    shap_df = pd.DataFrame(shap_matrix, columns=list(encoded_df.columns))

    # Group encoded columns by their original source feature and sum per sample
    # before taking the mean absolute value across samples.
    col_mapping = {
        col: _map_encoded_col_to_original(col, original_features)
        for col in shap_df.columns
    }
    grouped_shap = shap_df.T.groupby(col_mapping).sum().T
    mean_abs = grouped_shap.abs().mean(axis=0)

    importance_df = (
        pd.DataFrame(
            {
                "feature": mean_abs.index.astype(str),
                "mean_abs_shap": mean_abs.to_numpy(dtype=np.float64),
            }
        )
        .sort_values("mean_abs_shap", ascending=False)
        .reset_index(drop=True)
    )
    return importance_df


def save_global_importance_csv(
    df: pd.DataFrame,
    path: Union[str, Path] = DEFAULT_GLOBAL_IMPORTANCE_PATH,
) -> Path:
    """Write global SHAP importance DataFrame to CSV, creating parent folders if needed."""
    out_path = Path(path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out_path, index=False)
    return out_path
