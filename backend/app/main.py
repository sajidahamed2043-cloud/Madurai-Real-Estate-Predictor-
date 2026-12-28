"""FastAPI application entrypoint for Madurai Land Price Intelligence."""

from __future__ import annotations

import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import joblib
import pandas as pd
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sklearn.model_selection import train_test_split

# Ensure project root is importable for ml.* and src.* modules regardless of CWD.
ROOT_DIR = Path(__file__).resolve().parents[2]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.api.routers import documents, guideline, health, infrastructure, plan, v1  # noqa: E402
from app.api.routers import city_model
from app.core.config import settings
from app.db.session import engine
from app.db.schema_check import check_city_schema
from city_packs.scope import scope_request  # noqa: E402
from backend.reliability.config import load_reliability_config  # noqa: E402
from backend.reliability.scoring import compute_training_range_bounds  # noqa: E402
from ml.explainability.explain import build_explainer, sample_background_matrix  # noqa: E402
from ml.preprocessing.pipeline import ParcelPreprocessor  # noqa: E402
from ml.valuation.fair_price import load_calibration  # noqa: E402
from ml.training.config import (  # noqa: E402
    DEFAULT_DATA_PATH,
    DEFAULT_RANDOM_SEED,
    DEFAULT_TEST_SIZE,
    load_model_variant,
    resolve_model_dir,
)


@asynccontextmanager
async def lifespan(application: FastAPI) -> AsyncIterator[None]:
    """Load ML artifacts and build the SHAP TreeExplainer once at startup."""
    check_city_schema(getattr(application.state, "schema_engine", engine))
    config_path = ROOT_DIR / "config.yaml"
    model_variant = load_model_variant(config_path)
    model_dir = resolve_model_dir(model_variant, config_path)
    model_path = model_dir / "model.joblib"
    preprocessor_path = model_dir / "preprocessor.joblib"
    data_path = DEFAULT_DATA_PATH

    train_cmd = f".\\.venv\\Scripts\\python.exe -m ml.training.train --variant {model_variant}"
    if not model_dir.is_dir():
        raise FileNotFoundError(
            f"Startup failed: configured model directory for variant '{model_variant}' not found at "
            f"{model_dir}. Create it by running: {train_cmd} (or `npm run train:model`)."
        )

    for label, path in (
        ("Saved model", model_path),
        ("Saved preprocessor", preprocessor_path),
    ):
        if not path.is_file():
            raise FileNotFoundError(
                f"Startup failed: {label} for variant '{model_variant}' not found at {path}. "
                f"Create it by running: {train_cmd} (or `npm run train:model`)."
            )

    for label, path in (
        ("Processed parcel CSV", data_path),
        ("Configuration file", config_path),
    ):
        if not path.is_file():
            raise FileNotFoundError(f"Startup failed: {label} not found at {path}")

    model = joblib.load(model_path)
    preprocessor = ParcelPreprocessor.load(preprocessor_path)
    calibration = load_calibration(model_dir)
    parcels_df = pd.read_csv(data_path)

    train_df, _ = train_test_split(
        parcels_df, test_size=DEFAULT_TEST_SIZE, random_state=DEFAULT_RANDOM_SEED
    )
    bg_matrix = sample_background_matrix(preprocessor.transform(train_df))
    explainer = build_explainer(model, bg_matrix)
    reliability_config = load_reliability_config(config_path)
    training_range_bounds = compute_training_range_bounds(
        train_df, config=reliability_config.scoring
    )

    application.state.model = model
    application.state.model_variant = model_variant
    application.state.preprocessor = preprocessor
    application.state.calibration = calibration
    application.state.parcels_df = parcels_df
    application.state.explainer = explainer
    application.state.reliability_config = reliability_config
    application.state.training_range_bounds = training_range_bounds

    yield


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.APP_NAME,
        description=(
            "Explainable land valuation, infrastructure impact simulation, and "
            "government plan intelligence for Madurai, Tamil Nadu."
        ),
        version="0.1.0",
        lifespan=lifespan,
    )

    application.middleware("http")(scope_request)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["X-Request-Id", "Retry-After"],
    )

    application.include_router(health.router, prefix="/api")
    application.include_router(v1.router, prefix="/api/v1")
    application.include_router(guideline.router, prefix="/api/v1")
    application.include_router(documents.router, prefix="/api/v1")
    application.include_router(infrastructure.router, prefix="/api/v1")
    application.include_router(plan.router, prefix="/api/v1")
    application.include_router(city_model.router, prefix="/api/v1")

    return application


app = create_app()
