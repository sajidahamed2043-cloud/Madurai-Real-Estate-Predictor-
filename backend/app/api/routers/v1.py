"""Version 1 API endpoints exposing valuation, fair-price, simulation, and seed data."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Optional

import pandas as pd
from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import select
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session

from app.api.schemas import (
    FAIR_PRICE_SCOPE,
    FairPriceRequest,
    FairPriceResponse,
    InfrastructureProjectItem,
    InfrastructureProjectsResponse,
    InfraUpliftRequest,
    InfraUpliftResponse,
    LocalitiesResponse,
    LocalityContextResponse,
    LocalityItem,
    ParcelFeaturesRequest,
    PredictResponse,
)
from app.db.session import get_db
from app.models.infrastructure_project import InfrastructureProject
from app.models.locality import Locality
from app.services.location_context import build_locality_context
from backend.guideline.service import query_locality_guideline_summary
from backend.infrastructure.simulator_mapping import map_project_to_simulator
from ml.data_generation.localities import MADURAI_LOCALITIES, derive_urban_rural
from ml.simulation.infra_impact import simulate_infra_uplift
from ml.valuation.fair_price import check_fair_price
from src.infrastructure.geo import haversine_km

_LOCALITY_CENTROIDS: dict[str, tuple[float, float]] = {
    str(loc["name"]): (float(loc["latitude"]), float(loc["longitude"]))
    for loc in MADURAI_LOCALITIES
}


def _nearest_locality(
    lat: Optional[float],
    lon: Optional[float],
    locality_points: list[tuple[int, str, float, float]],
) -> tuple[Optional[int], Optional[str], Optional[float]]:
    if lat is None or lon is None or not locality_points:
        return None, None, None
    best_id: Optional[int] = None
    best_name: Optional[str] = None
    best_dist: Optional[float] = None
    for lid, lname, clat, clon in locality_points:
        dist = haversine_km(lat, lon, clat, clon)
        if best_dist is None or dist < best_dist:
            best_id = lid
            best_name = lname
            best_dist = dist
    return best_id, best_name, (round(best_dist, 2) if best_dist is not None else None)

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


@router.get("/localities/{locality_id}/context", response_model=LocalityContextResponse)
def get_locality_context(locality_id: int, request: Request) -> LocalityContextResponse:
    """Return auto-derived location/infrastructure features and reference landmarks for a locality."""
    parcels_df: pd.DataFrame = request.app.state.parcels_df
    try:
        ctx = build_locality_context(locality_id, parcels_df)
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Locality #{locality_id} not found.",
        ) from exc
    return LocalityContextResponse(**ctx)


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
    payload: FairPriceRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> FairPriceResponse:
    """Compare asking price against model estimate with SHAP breakdown and guideline summary."""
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
            calibration=getattr(request.app.state, "calibration", None),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    guideline_summary = query_locality_guideline_summary(
        db,
        locality_name=str(raw.get("locality_name", "")),
        land_type=raw.get("land_type"),
        asking_price_per_sqft=asking_price,
        predicted_price_per_sqft=result["predicted_price_per_sqft"],
    )

    return FairPriceResponse(**result, guideline=guideline_summary, scope=FAIR_PRICE_SCOPE)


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
def list_seeded_infrastructure_projects(
    request: Request,
    locality_id: Optional[int] = Query(default=None),
    db: Session = Depends(get_db),
) -> InfrastructureProjectsResponse:
    """Return merged seeded JSON projects and approved non-synthetic DB projects with provenance."""
    if not SEED_PROJECTS_PATH.is_file():
        raise HTTPException(
            status_code=500,
            detail=f"Seed file not found: {SEED_PROJECTS_PATH}",
        )

    parcels_df: pd.DataFrame = request.app.state.parcels_df
    pairs = (
        parcels_df[["locality_id", "locality_name"]]
        .drop_duplicates()
        .sort_values("locality_id")
    )
    locality_name_by_id: dict[int, str] = {}
    locality_points: list[tuple[int, str, float, float]] = []
    for row in pairs.itertuples(index=False):
        lid = int(row.locality_id)
        lname = str(row.locality_name)
        locality_name_by_id[lid] = lname
        if lname in _LOCALITY_CENTROIDS:
            lat, lon = _LOCALITY_CENTROIDS[lname]
            locality_points.append((lid, lname, lat, lon))

    # 1. Seeded JSON rows (synthetic / assumed provenance)
    payload = json.loads(SEED_PROJECTS_PATH.read_text(encoding="utf-8"))
    raw_projects = payload.get("projects", []) if isinstance(payload, dict) else payload
    items: list[InfrastructureProjectItem] = []
    for item in raw_projects:
        lat = float(item["latitude"]) if item.get("latitude") is not None else None
        lon = float(item["longitude"]) if item.get("longitude") is not None else None
        seed_lid, seed_lname, seed_dist_km = _nearest_locality(lat, lon, locality_points)
        sim_type, sim_status = map_project_to_simulator(
            str(item["project_type"]), str(item["status"])
        )
        items.append(
            InfrastructureProjectItem(
                name=str(item["name"]),
                project_type=str(item["project_type"]),
                status=str(item["status"]),
                source_authority=str(item["source_authority"]),
                verified=bool(item["verified"]),
                note=item.get("note"),
                locality_id=seed_lid,
                locality_name=seed_lname,
                is_synthetic=True,
                provenance_status="assumed",
                source_url=item.get("source_url"),
                source_kind="seed",
                distance_km_to_locality=seed_dist_km,
                simulator_project_type=sim_type,
                simulator_status=sim_status,
            )
        )

    # 2. Approved, non-synthetic DB rows promoted via review_cli.py approve
    try:
        db_localities = {
            loc.id: loc.name for loc in db.scalars(select(Locality)).all()
        }
        approved_stmt = (
            select(InfrastructureProject)
            .where(InfrastructureProject.is_synthetic.is_(False))
            .order_by(InfrastructureProject.id)
        )
        approved_rows = list(db.scalars(approved_stmt).all())
    except OperationalError:
        db_localities = {}
        approved_rows = []

    for row in approved_rows:
        row_lid = int(row.locality_id) if row.locality_id is not None else None
        row_lname = (
            db_localities.get(row_lid) or locality_name_by_id.get(row_lid)
            if row_lid is not None
            else None
        )
        sim_type, sim_status = map_project_to_simulator(row.project_type, row.status)
        items.append(
            InfrastructureProjectItem(
                name=str(row.name),
                project_type=str(row.project_type),
                status=str(row.status),
                source_authority=str(row.source_name),
                verified=bool(row.is_verified),
                note=None,
                locality_id=row_lid,
                locality_name=row_lname,
                is_synthetic=False,
                provenance_status=str(row.provenance_status),
                source_url=row.source_url,
                source_kind="approved_notice",
                distance_km_to_locality=0.0,
                simulator_project_type=sim_type,
                simulator_status=sim_status,
            )
        )

    if locality_id is not None:
        items = [it for it in items if it.locality_id == locality_id]

    return InfrastructureProjectsResponse(count=len(items), projects=items)
