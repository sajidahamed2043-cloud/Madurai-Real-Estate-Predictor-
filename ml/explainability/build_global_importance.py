"""CLI script to compute and save global SHAP importance on the test split."""

from __future__ import annotations

import argparse
from pathlib import Path

import joblib
import pandas as pd
from sklearn.model_selection import train_test_split

from ml.explainability.explain import (
    DEFAULT_GLOBAL_IMPORTANCE_PATH,
    global_importance,
    save_global_importance_csv,
)
from ml.preprocessing.pipeline import ParcelPreprocessor
from ml.training.config import (
    DEFAULT_DATA_PATH,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
)


def main(argv: list[str] | None = None) -> int:
    """Load saved artifacts, compute global SHAP importance on test split, and save CSV."""
    parser = argparse.ArgumentParser(
        description="Generate global SHAP feature importance CSV on the held-out test split."
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_GLOBAL_IMPORTANCE_PATH,
        help=f"Output CSV path (default: {DEFAULT_GLOBAL_IMPORTANCE_PATH})",
    )
    args = parser.parse_args(argv)

    model = joblib.load(DEFAULT_OUTPUT_DIR / "model.joblib")
    preprocessor = ParcelPreprocessor.load(DEFAULT_OUTPUT_DIR / "preprocessor.joblib")
    df = pd.read_csv(DEFAULT_DATA_PATH)
    _, test_df = train_test_split(
        df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )

    importance_df = global_importance(model, preprocessor, test_df)
    out_path = save_global_importance_csv(importance_df, args.output)
    print(f"Wrote {len(importance_df)} rows to {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
