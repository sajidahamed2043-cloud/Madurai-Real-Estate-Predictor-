"""City model metadata and isolated imported-city prediction."""
import json

import numpy as np
import pandas as pd
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from city_packs.scope import city_context, resolve_city
from city_training.train import active_version, load_model, FEATURES, LAND
from ml.training.config import resolve_model_dir

router = APIRouter(prefix="/city-model", tags=["city-model"])


@router.get("")
def model_info():
    city = city_context.get()
    if city == "madurai":
        directory = resolve_model_dir()
        meta = json.loads((directory / "metadata.json").read_text(encoding="utf-8"))
        metrics = json.loads((directory / "metrics.json").read_text(encoding="utf-8"))["lightgbm_baseline"]
        return {"available": True, "city_id": city, "version": "legacy-" + meta["variant"],
            "data_basis": "synthetic", "counts": {"test": meta["dataset"]["test_count"]},
            "split_method": "Legacy random " + meta["dataset"]["split_ratio"],
            "test": {"mae": metrics["mae"], "r2": metrics["r2"]}}
    version = active_version(city)
    if not version:
        return {"available": False, "city_id": city, "message": "Model unavailable for this city."}
    _, report = load_model(city, version)
    return {"available": True, **report}


class CityValuation(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)
    locality_id: int
    latitude: float = Field(ge=-90, le=90)
    longitude: float = Field(ge=-180, le=180)
    area_sqft: float = Field(gt=0, le=1e12)
    road_width_ft: float = Field(gt=0, le=1e6)
    land_type: str


@router.post("/valuation")
def predict_city(payload: CityValuation):
    city = city_context.get()
    # Legacy Madurai uses its existing valuation endpoints and feature contract.
    version = active_version(city)
    if not version:
        raise HTTPException(503, "Model unavailable for this city.")
    loc = next((r for r in resolve_city(city).localities if r.locality_id == payload.locality_id), None)
    if loc is None:
        raise HTTPException(404, "Locality not found in this city.")
    if payload.land_type not in LAND:
        raise HTTPException(422, "Unsupported land type.")
    model, report = load_model(city, version)
    row = {**payload.model_dump(exclude={"locality_id"}), "zone_type": loc.zone_type}
    pred = float(max(model.predict(pd.DataFrame([row])[FEATURES])[0], 1e-6))
    radius = report["relative_radius"]
    return {"city_id": city, "version": version, "data_basis": report["data_basis"],
        "price_per_sqft": pred, "total_inr": pred * payload.area_sqft,
        "interval_80": [max(0, pred * (1-radius)), pred * (1+radius)]}
