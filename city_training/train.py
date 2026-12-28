"""Train an immutable city model with disjoint test, calibration and locality holdout sets."""
from collections import Counter
from functools import lru_cache
import json
from pathlib import Path
import shutil
import tempfile

import joblib
from lightgbm import LGBMRegressor
import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder

from city_training.pack import (CITY_RE, VERSION_RE, DATA_ROOT, MODEL_ROOT, MIN_PARCELS,
    MIN_LOCALITIES, MIN_PER_LOCALITY, LAND, ZONES)
from ml.evaluation.metrics import compute_eval_metrics

NUMERIC = ["latitude", "longitude", "area_sqft", "road_width_ft"]
CATEGORICAL = ["zone_type", "land_type"]
FEATURES = NUMERIC + CATEGORICAL


def evaluate(y, pred, radius):
    result = compute_eval_metrics(y, pred)
    result["interval_80_coverage"] = float(np.mean(np.abs(y - pred) <= pred * radius))
    return result


def train_city(city, version, *, activate=False, data_root=DATA_ROOT, model_root=MODEL_ROOT):
    if not CITY_RE.fullmatch(city) or city in {"madurai", "test_city"} or not VERSION_RE.fullmatch(version):
        raise ValueError("Invalid or protected city/version.")
    root = Path(model_root) / city
    destination = root / version
    if destination.exists():
        raise ValueError("Model version already exists; versions are immutable.")
    pack = json.loads((Path(data_root) / city / "pack.json").read_text(encoding="utf-8"))
    if pack["manifest"]["city_id"] != city:
        raise ValueError("City pack identity mismatch.")
    df = pd.DataFrame(pack["parcels"])
    counts = Counter(df["locality_id"])
    if len(df) < MIN_PARCELS or len(counts) < MIN_LOCALITIES or min(counts.values(), default=0) < MIN_PER_LOCALITY:
        raise ValueError("Training requires 120 distinct parcels, 4 localities and 20 parcels per locality.")
    # The smallest locality leaves the most data for independent calibration and testing.
    held_id = min(counts, key=lambda key: (counts[key], key))
    held = df[df.locality_id == held_id]
    pool = df[df.locality_id != held_id]
    n_cal = max(15, int(len(pool) * .15))
    n_test = max(15, int(len(pool) * .15))
    if len(pool) - n_cal - n_test < 60:
        raise ValueError("At least 60 training, 15 calibration and 15 test rows must remain after locality holdout.")
    order = np.random.default_rng(42).permutation(len(pool))
    cal = pool.iloc[order[:n_cal]]
    test = pool.iloc[order[n_cal:n_cal+n_test]]
    train = pool.iloc[order[n_cal+n_test:]]
    preprocessing = ColumnTransformer([
        ("numeric", "passthrough", NUMERIC),
        ("categorical", OneHotEncoder(handle_unknown="ignore", sparse_output=False), CATEGORICAL),
    ])
    model = Pipeline([("preprocessing", preprocessing), ("regressor", LGBMRegressor(
        n_estimators=100, num_leaves=15, min_child_samples=5, random_state=42,
        n_jobs=2, verbosity=-1))])
    model.fit(train[FEATURES], train.price_per_sqft)
    cal_pred = np.maximum(model.predict(cal[FEATURES]), 1e-6)
    residuals = np.abs(cal.price_per_sqft.to_numpy() - cal_pred) / cal_pred
    # Finite-sample conformal rank, capped at the largest available residual.
    rank = min(len(residuals), int(np.ceil((len(residuals) + 1) * .8)))
    radius = float(np.sort(residuals)[rank - 1])
    median = float(train.price_per_sqft.median())
    def score(frame):
        pred = np.maximum(model.predict(frame[FEATURES]), 1e-6)
        return evaluate(frame.price_per_sqft.to_numpy(), pred, radius)
    metadata = {
        "city_id": city, "version": version, "data_basis": pack["manifest"]["data_basis"],
        "source": pack["manifest"]["source"], "as_of_date": pack["manifest"]["as_of_date"],
        "split_method": "One locality held out; seeded random train/calibration/test (42)",
        "counts": {"train": len(train), "calibration": len(cal), "test": len(test),
                   "held_out_locality": len(held), "total": len(df)},
        "held_out_locality": str(held.locality.iloc[0]), "test": score(test),
        "held_out": score(held), "median_baseline": compute_eval_metrics(
            test.price_per_sqft.to_numpy(), np.full(len(test), median)),
        "held_out_median_baseline": compute_eval_metrics(
            held.price_per_sqft.to_numpy(), np.full(len(held), median)),
        "interval_nominal": .8, "relative_radius": radius,
        "features": FEATURES,
        "notice": "Synthetic evaluation is not real-world accuracy." if pack["manifest"]["data_basis"] == "synthetic"
            else "Validation metrics do not establish market accuracy.",
    }
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=root, prefix=".training-") as temp:
        stage = Path(temp) / version
        stage.mkdir()
        joblib.dump(model, stage / "model.joblib")
        (stage / "report.json").write_text(json.dumps(metadata, indent=2, allow_nan=False) + "\n", encoding="utf-8")
        stage.rename(destination)
    if activate:
        # Replace only the pointer, never a trained version or the legacy Madurai directory.
        with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=root, delete=False) as pointer:
            json.dump({"version": version}, pointer)
            pointer_path = Path(pointer.name)
        pointer_path.replace(root / "active.json")
    return metadata


def active_version(city, model_root=MODEL_ROOT):
    if not CITY_RE.fullmatch(city) or city in {"madurai", "test_city"}:
        return None
    pointer = Path(model_root) / city / "active.json"
    if not pointer.is_file():
        return None
    version = json.loads(pointer.read_text(encoding="utf-8")).get("version", "")
    if not isinstance(version, str) or not VERSION_RE.fullmatch(version):
        raise ValueError("Invalid active model version.")
    return version


@lru_cache(maxsize=3)
def load_model(city, version, model_root=MODEL_ROOT):
    if not CITY_RE.fullmatch(city) or city in {"madurai", "test_city"} or not VERSION_RE.fullmatch(version):
        raise ValueError("Invalid model identity.")
    directory = Path(model_root) / city / version
    report = json.loads((directory / "report.json").read_text(encoding="utf-8"))
    if report["city_id"] != city or report["version"] != version:
        raise ValueError("Model identity mismatch.")
    return joblib.load(directory / "model.joblib"), report
