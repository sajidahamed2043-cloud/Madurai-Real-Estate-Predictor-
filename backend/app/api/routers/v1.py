"""Version 1 API endpoints exposing valuation, fair-price, simulation, and seed data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd
from fastapi import APIRouter, HTTPException, Request

from app.api.schemas import (
    FAIR_PRICE_SCOPE,
    FairPriceRequest,
    FairPriceResponse,
    InfrastructureProjectItem,
    InfrastructureProjectsResponse,
    InfraUpliftRequest,
    InfraUpliftResponse,
    LocalitiesResponse,
    LocalityItem,
    ParcelFeaturesRequest,
    PredictResponse,
)
from ml.data_generation.localities import MADURAI_LOCALITIES, derive_urban_rural
from ml.simulation.infra_impact import simulate_infra_uplift
from ml.valuation.fair_price import check_fair_price

_LOCALITY_CENTROIDS: dict[str, tuple[float, float]] = {
    str(loc["name"]): (float(loc["latitude"]), float(loc["longitude"]))
    for loc in MADURAI_LOCALITIES
}

ROOT_DIR = Path(__file__).resolve().parents[4]
SEED_PROJECTS_PATH = ROOT_DIR / "data" / "seed" / "infrastructure_projects.json"

router = APIRouter(tags=["v1"])


@router.get("/localities", response_model=LocalitiesResponse)
def list_localities(request: Request) -> LocalitiesResponse:
    """Return the 18 Madurai localities with coordinates, zone, derived urban/rural, and avg rate."""
    parcels_df: pd.DataFrame = request.app.state.parcels_df
    grouped = (
        parcels_df.groupby(["locality_id", "locality_name", "zone_type"], as_index=False)
        .agg(
            avg_price_per_sqft=("price_per_sqft", "mean"),
            mean_lat=("latitude", "mean"),
            mean_lon=("longitude", "mean"),
        )
        .sort_values("locality_id")
    )
    items: list[LocalityItem] = []
    for row in grouped.itertuples(index=False):
        name = str(row.locality_name)
        zone_type = str(row.zone_type)
        lat, lon = _LOCALITY_CENTROIDS.get(name, (float(row.mean_lat), float(row.mean_lon)))
        items.append(
            LocalityItem(
                locality_id=int(row.locality_id),
                locality_name=name,
                latitude=lat,
                longitude=lon,
                zone_type=zone_type,
                urban_rural=derive_urban_rural(zone_type),
                avg_price_per_sqft=round(float(row.avg_price_per_sqft), 2),
            )
        )
    return LocalitiesResponse(localities=items)


@router.post("/valuation/predict", response_model=PredictResponse)
def predict_parcel_price(
    payload: ParcelFeaturesRequest, request: Request
) -> PredictResponse:
    """Predict price per sq ft for a single parcel using startup-loaded artifacts."""
    model = request.app.state.model
    preprocessor = request.app.state.preprocessor
    parcel_df = pd.DataFrame([payload.model_dump()])
    encoded = preprocessor.transform(parcel_df)
    predicted = float(model.predict(encoded)[0])
    return PredictResponse(predicted_price_per_sqft=predicted)


@router.post("/valuation/fair-price", response_model=FairPriceResponse)
def check_parcel_fair_price(
    payload: FairPriceRequest, request: Request
) -> FairPriceResponse:
    """Compare asking price against model estimate with SHAP breakdown."""
    raw = payload.model_dump()
    asking_price = raw.pop("asking_price_per_sqft")
    tolerance_pct = raw.pop("tolerance_pct")

    try:
        result: dict[str, Any] = check_fair_price(
            model=request.app.state.model,
            preprocessor=request.app.state.preprocessor,
            parcel_row=raw,
            asking_price_per_sqft=asking_price,
            tolerance_pct=tolerance_pct,
            explainer=request.app.state.explainer,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return FairPriceResponse(**result, scope=FAIR_PRICE_SCOPE)


@router.post("/simulation/infra-uplift", response_model=InfraUpliftResponse)
def simulate_infrastructure_uplift(
    payload: InfraUpliftRequest, request: Request
) -> InfraUpliftResponse:
    """Simulate rule-based infrastructure uplift for a locality without per-parcel rows."""
    project_spec = {
        "project_type": payload.project_type,
        "status": payload.status,
        "distance_km": payload.distance_km,
    }
    try:
        result = simulate_infra_uplift(
            model=request.app.state.model,
            preprocessor=request.app.state.preprocessor,
            parcels_df=request.app.state.parcels_df,
            locality_id=payload.locality_id,
            project_spec=project_spec,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    # Return summary fields + assumption_note only (omit per_parcel DataFrame).
    return InfraUpliftResponse(
        locality_id=int(result["locality_id"]),
        project_spec=result["project_spec"],
        uplift_fraction=float(result["uplift_fraction"]),
        baseline_mean_price=float(result["baseline_mean_price"]),
        uplift_mean_amount=float(result["uplift_mean_amount"]),
        combined_mean_price=float(result["combined_mean_price"]),
        assumption_note=str(result["assumption_note"]),
    )


@router.get("/infrastructure/projects", response_model=InfrastructureProjectsResponse)
def list_seeded_infrastructure_projects() -> InfrastructureProjectsResponse:
    """Return seeded infrastructure projects directly from the JSON seed file."""
    if not SEED_PROJECTS_PATH.is_file():
        raise HTTPException(
            status_code=500,
            detail=f"Seed file not found: {SEED_PROJECTS_PATH}",
        )

    payload = json.loads(SEED_PROJECTS_PATH.read_text(encoding="utf-8"))
    raw_projects = payload.get("projects", []) if isinstance(payload, dict) else payload
    items = [
        InfrastructureProjectItem(
            name=str(item["name"]),
            project_type=str(item["project_type"]),
            status=str(item["status"]),
            source_authority=str(item["source_authority"]),
            verified=bool(item["verified"]),
            note=item.get("note"),
        )
        for item in raw_projects
    ]
    return InfrastructureProjectsResponse(count=len(items), projects=items)
