"""Preprocessing pipeline and target validation for parcel land price modeling.

Enforces strict separation between training and test sets: encoders are fitted
exclusively on training parcels, preventing any data leakage into held-out sets.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union

import joblib
import numpy as np
import pandas as pd
from sklearn.preprocessing import OrdinalEncoder

from ml.training.config import (
    ALL_FEATURE_COLUMNS,
    CATEGORICAL_FEATURES,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    EXCLUDED_COLUMNS_WITH_REASONS,
    MIN_VALID_PRICE,
    NUMERIC_FEATURES,
    TARGET_COLUMN,
)


def validate_target(
    data: Union[pd.DataFrame, pd.Series],
    target_col: str = TARGET_COLUMN,
    min_valid: float = MIN_VALID_PRICE,
) -> np.ndarray:
    """Validate that the target column exists and contains valid, finite, positive values.

    Parameters
    ----------
    data : Union[pd.DataFrame, pd.Series]
        Input DataFrame or Series containing target values.
    target_col : str
        Target column name (default: 'price_per_sqft').
    min_valid : float
        Minimum realistic price threshold (default: 250.0).

    Returns
    -------
    np.ndarray
        Clean 1D numpy float64 array of target values.

    Raises
    ------
    ValueError
        If the target column is missing, contains NaNs, infinities, or values <= 0.
    """
    if isinstance(data, pd.DataFrame):
        if data.empty:
            raise ValueError(f"Target DataFrame cannot be empty.")
        if target_col not in data.columns:
            raise ValueError(f"Target column '{target_col}' not found in DataFrame.")
        raw = data[target_col]
    elif isinstance(data, pd.Series):
        if data.empty:
            raise ValueError("Target data cannot be empty.")
        raw = data
    else:
        raise TypeError(f"Expected DataFrame or Series for target validation, got {type(data)}.")

    # Type validation
    if not pd.api.types.is_numeric_dtype(raw):
        raise ValueError(f"Target column '{target_col}' must be numeric, got dtype {raw.dtype}.")

    values = raw.to_numpy(dtype=np.float64)

    # Missing value check
    nan_count = int(np.isnan(values).sum())
    if nan_count > 0:
        raise ValueError(
            f"Target column '{target_col}' contains {nan_count} missing (NaN) values. "
            f"Missing target rows must be investigated, not silently imputed."
        )

    # Non-finite check
    inf_count = int(np.isinf(values).sum())
    if inf_count > 0:
        raise ValueError(f"Target column '{target_col}' contains {inf_count} non-finite (Inf) values.")

    # Non-positive check
    non_pos_count = int((values <= 0.0).sum())
    if non_pos_count > 0:
        raise ValueError(
            f"Target column '{target_col}' contains {non_pos_count} zero or negative values. "
            f"Land price per sqft must be strictly positive."
        )

    # Lower bound check
    below_min_count = int((values < min_valid).sum())
    if below_min_count > 0:
        raise ValueError(
            f"Target column '{target_col}' contains {below_min_count} values below the minimum realistic bound of {min_valid} (INR/sqft)."
        )

    return values


def prepare_feature_matrix(
    df: pd.DataFrame,
    approved_features: Optional[List[str]] = None,
    excluded_columns: Optional[Dict[str, str]] = None,
    require_target: Optional[bool] = None,
) -> Union[pd.DataFrame, Tuple[pd.DataFrame, Optional[np.ndarray]]]:
    """Extract approved feature matrix while verifying strict exclusion of leakage columns.

    Parameters
    ----------
    df : pd.DataFrame
        Raw dataset.
    approved_features : Optional[List[str]]
        List of approved feature columns. Defaults to ALL_FEATURE_COLUMNS.
    excluded_columns : Optional[Dict[str, str]]
        Dictionary of columns to exclude with rationales. Defaults to EXCLUDED_COLUMNS_WITH_REASONS.
    require_target : Optional[bool]
        If True or False, returns tuple (X, y). If True, raises ValueError if target missing.
        If None, returns X DataFrame directly.

    Returns
    -------
    Union[pd.DataFrame, Tuple[pd.DataFrame, Optional[np.ndarray]]]
        Clean feature DataFrame containing only approved predictors, or (X, y) tuple.
    """
    features = approved_features or ALL_FEATURE_COLUMNS
    exclusions = excluded_columns or EXCLUDED_COLUMNS_WITH_REASONS

    # Check that no leakage or excluded column is present in approved features
    for col in features:
        if col in exclusions:
            raise ValueError(
                f"Approved feature list illegally contains excluded/leaking column '{col}': {exclusions[col]}"
            )

    # Check that all approved features exist in input DataFrame
    missing_numeric = [col for col in NUMERIC_FEATURES if col in features and col not in df.columns]
    if missing_numeric:
        raise ValueError(f"Missing required numeric feature columns: {missing_numeric}")

    missing_cat = [col for col in CATEGORICAL_FEATURES if col in features and col not in df.columns]
    if missing_cat:
        raise ValueError(f"Missing required categorical feature columns: {missing_cat}")

    missing_features = [col for col in features if col not in df.columns]
    if missing_features:
        raise ValueError(f"Input DataFrame is missing required feature columns: {missing_features}")

    # Extract feature matrix
    X = df[features].copy()

    # Verify no accidental inclusion of target or guideline value
    if TARGET_COLUMN in X.columns:
        raise ValueError(f"Target column '{TARGET_COLUMN}' found inside predictor feature matrix!")
    if "guideline_value_per_sqft" in X.columns:
        raise ValueError("Leaking column 'guideline_value_per_sqft' found inside predictor feature matrix!")

    if require_target is None:
        return X

    y: Optional[np.ndarray] = None
    if require_target:
        if TARGET_COLUMN not in df.columns:
            raise ValueError(f"Target column '{TARGET_COLUMN}' is required when require_target=True.")
        y = validate_target(df, target_col=TARGET_COLUMN)
    else:
        if TARGET_COLUMN in df.columns:
            y = validate_target(df, target_col=TARGET_COLUMN)

    return X, y


def split_dataset(
    df: pd.DataFrame,
    test_size: float = DEFAULT_TEST_SIZE,
    random_seed: int = DEFAULT_RANDOM_SEED,
) -> Tuple[pd.DataFrame, pd.DataFrame]:
    """Deterministically split DataFrame into train and test splits."""
    from sklearn.model_selection import train_test_split
    train_df, test_df = train_test_split(
        df, test_size=test_size, random_state=random_seed
    )
    return train_df, test_df


class ParcelPreprocessor:
    """Fitted feature preprocessor for Madurai parcel land intelligence data.

    Learns categorical encodings strictly on training data and applies them
    deterministically to test and inference datasets. Unseen test categories
    are safely assigned -1.
    """

    def __init__(
        self,
        categorical_features: Optional[List[str]] = None,
        numeric_features: Optional[List[str]] = None,
    ) -> None:
        self.categorical_features = categorical_features or list(CATEGORICAL_FEATURES)
        self.numeric_features = numeric_features or list(NUMERIC_FEATURES)
        self.encoder = OrdinalEncoder(
            handle_unknown="use_encoded_value",
            unknown_value=-1,
            dtype=np.int32,
        )
        self.is_fitted: bool = False
        self.categories_: Dict[str, List[Any]] = {}

    def fit(self, X: pd.DataFrame, y: Optional[Any] = None) -> "ParcelPreprocessor":
        """Fit categorical encoders strictly on training features.

        Parameters
        ----------
        X : pd.DataFrame
            Training feature DataFrame.
        y : Optional[Any]
            Ignored (unsupervised preprocessing).

        Returns
        -------
        ParcelPreprocessor
            Fitted instance.
        """
        # Validate categorical columns
        for col in self.categorical_features:
            if col not in X.columns:
                raise ValueError(f"Required categorical feature '{col}' missing from training DataFrame.")

        # Validate numeric columns
        for col in self.numeric_features:
            if col not in X.columns:
                raise ValueError(f"Required numeric feature '{col}' missing from training DataFrame.")
            num_vals = X[col].to_numpy(dtype=np.float64)
            if not np.all(np.isfinite(num_vals)):
                raise ValueError(f"Numeric feature '{col}' contains NaN or infinite values in training data.")

        # Fit ordinal encoder on categorical columns
        cat_df = X[self.categorical_features].astype(str)
        self.encoder.fit(cat_df)

        # Store category names for auditing and inspection
        for idx, col in enumerate(self.categorical_features):
            self.categories_[col] = list(self.encoder.categories_[idx])

        self.is_fitted = True
        return self

    def transform(self, X: pd.DataFrame) -> pd.DataFrame:
        """Transform features using training-fitted categories.

        Unseen categories in test/evaluation parcels are converted to -1.
        """
        if not self.is_fitted:
            raise RuntimeError("ParcelPreprocessor must be fitted on training data before transform().")

        X_out = X[self.numeric_features + self.categorical_features].copy()

        # Transform categoricals
        cat_df = X_out[self.categorical_features].astype(str)
        encoded_cats = self.encoder.transform(cat_df)
        X_out[self.categorical_features] = encoded_cats

        return X_out

    def fit_transform(self, X: pd.DataFrame, y: Optional[Any] = None) -> pd.DataFrame:
        """Fit on training data and transform in a single call."""
        return self.fit(X, y).transform(X)

    def save(self, filepath: Union[str, Path]) -> Path:
        """Save fitted preprocessor to disk using joblib."""
        if not self.is_fitted:
            raise RuntimeError("Cannot save an unfitted preprocessor.")
        p = Path(filepath)
        p.parent.mkdir(parents=True, exist_ok=True)
        joblib.dump(self, p)
        return p

    @classmethod
    def load(cls, filepath: Union[str, Path]) -> "ParcelPreprocessor":
        """Load fitted preprocessor from disk."""
        p = Path(filepath)
        if not p.is_file():
            raise FileNotFoundError(f"Preprocessor artifact not found at {p}")
        obj = joblib.load(p)
        if not isinstance(obj, cls):
            raise TypeError(f"Loaded artifact is {type(obj)}, expected {cls.__name__}")
        return obj
