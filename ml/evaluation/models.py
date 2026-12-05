"""Model builders for evaluation benchmarks A (Naive), B (Ridge), C (LGBM full), D (LGBM no locality)."""

from __future__ import annotations

from typing import Dict, Tuple

import lightgbm as lgb
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from ml.preprocessing.pipeline import ParcelPreprocessor
from ml.training.config import (
    CATEGORICAL_FEATURES,
    DEFAULT_RANDOM_SEED,
    LIGHTGBM_PARAMS,
    NUMERIC_FEATURES,
)
from ml.training.train import NaiveMedianBaseline

MODEL_KEYS: Tuple[str, ...] = (
    "A_naive_median",
    "B_ridge",
    "C_lgbm_full",
    "D_lgbm_no_locality",
)

MODEL_LABELS: Dict[str, str] = {
    "A_naive_median": "A: Naive Median",
    "B_ridge": "B: Ridge (OneHot + StandardScaler)",
    "C_lgbm_full": "C: LightGBM (Full 29 features)",
    "D_lgbm_no_locality": "D: LightGBM (No locality_name, 28 features)",
}


def fit_and_predict_model(
    model_key: str,
    X_train: pd.DataFrame,
    y_train: np.ndarray,
    X_eval: pd.DataFrame,
    *,
    random_state: int = DEFAULT_RANDOM_SEED,
) -> np.ndarray:
    """Fit ``model_key`` strictly on ``(X_train, y_train)`` and predict on ``X_eval``."""
    if model_key == "A_naive_median":
        baseline = NaiveMedianBaseline(train_median=float(np.median(y_train)))
        return baseline.predict(X_eval)

    if model_key == "B_ridge":
        pre = ColumnTransformer(
            transformers=[
                (
                    "cat",
                    OneHotEncoder(handle_unknown="ignore", sparse_output=False),
                    list(CATEGORICAL_FEATURES),
                ),
                ("num", StandardScaler(), list(NUMERIC_FEATURES)),
            ],
            remainder="drop",
        )
        pipe = Pipeline(
            steps=[
                ("preprocess", pre),
                ("model", Ridge(alpha=1.0, random_state=random_state)),
            ]
        )
        pipe.fit(X_train, y_train)
        return np.asarray(pipe.predict(X_eval), dtype=np.float64)

    if model_key == "C_lgbm_full":
        prep = ParcelPreprocessor(
            categorical_features=list(CATEGORICAL_FEATURES),
            numeric_features=list(NUMERIC_FEATURES),
        )
        X_tr_p = prep.fit_transform(X_train)
        X_ev_p = prep.transform(X_eval)
        params = {**LIGHTGBM_PARAMS, "random_state": random_state}
        model = lgb.LGBMRegressor(**params)
        model.fit(X_tr_p, y_train, categorical_feature=list(CATEGORICAL_FEATURES))
        return np.asarray(model.predict(X_ev_p), dtype=np.float64)

    if model_key == "D_lgbm_no_locality":
        cat_no_loc = [c for c in CATEGORICAL_FEATURES if c != "locality_name"]
        prep = ParcelPreprocessor(
            categorical_features=cat_no_loc,
            numeric_features=list(NUMERIC_FEATURES),
        )
        X_tr_p = prep.fit_transform(X_train.drop(columns=["locality_name"]))
        X_ev_p = prep.transform(X_eval.drop(columns=["locality_name"]))
        params = {**LIGHTGBM_PARAMS, "random_state": random_state}
        model = lgb.LGBMRegressor(**params)
        model.fit(X_tr_p, y_train, categorical_feature=cat_no_loc)
        return np.asarray(model.predict(X_ev_p), dtype=np.float64)

    raise ValueError(f"Unknown model_key={model_key!r}. Expected one of {MODEL_KEYS}.")
