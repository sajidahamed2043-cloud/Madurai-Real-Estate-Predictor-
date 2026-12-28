"""Version 1 API endpoints exposing valuation, fair-price, simulation, and seed data."""

from __future__ import annotations

from city_packs.loader import read_curated_seed
from city_packs.scope import available_cities, city_context, resolve_city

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
    AcquisitionCostRequest,
    AcquisitionCostResponse,
    ComparablesBlock,
    ComparePlotInput,
    ComparePlotResult,
    ComparePlotsRequest,
    ComparePlotsResponse,
    FairPriceRequest,
    FairPriceResponse,
    InfrastructureProjectItem,
    InfrastructureProjectsResponse,
    InfraScenariosRequest,
    InfraScenariosResponse,
    InfraUpliftRequest,
    InfraUpliftResponse,
    LocalitiesResponse,
    LocalityContextResponse,
    LocalityItem,
    ParcelFeaturesRequest,
    PinDerivedContext,
    PinLocationInfo,
    PinProjectSnapshotSummary,
    PinValuationRequest,
    PinValuationResponse,
    PredictResponse,
    ReliabilityBlock,
    ReportMetaResponse,
    SensitivityRequest,
    SensitivityResponse,
)
from app.db.session import get_db
from app.models.infrastructure_project import InfrastructureProject
from app.models.locality import Locality
from app.services.location_context import (
    DATASET_AS_OF_DATE,
    build_locality_context,
    derive_coordinate_features,
)
from app.services.provenance import (
    CURRENT_TRAINING_DATA_ORIGIN,
    build_computed_provenance,
    build_config_rates_provenance,
    build_infrastructure_project_provenance,
    build_locality_provenance,
)
from backend.acquisition_cost import (
    AcquisitionCostNotConfiguredError,
    SCOPE_NOTES as ACQUISITION_COST_SCOPE_NOTES,
    calculate_acquisition_cost,
    load_acquisition_cost_config,
)
from backend.sensitivity import compute_sensitivity_curve
from backend.compare import build_comparison_block, load_compare_config
from backend.guideline.service import query_locality_guideline_summary
from backend.infrastructure.review_service import is_official_source_url
from backend.infrastructure.simulator_mapping import map_project_to_simulator
from backend.pin_valuation import (
    PinOutOfAreaError,
    PinOutOfCoverageError,
    load_pin_valuation_config,
    resolve_pin,
)
from backend.reliability.comparables import find_comparables
from backend.reliability.config import load_reliability_config
from backend.reliability.scoring import (
    compute_training_range_bounds,
    extract_calibration_slice_n,
    score_reliability,
)
from backend.report import build_report_meta
from backend.simulator_v2.config import load_simulator_v2_config
from backend.simulator_v2.scenarios import compute_scenarios, resolve_stage_and_confidence
from ml.data_generation.localities import MADURAI_LOCALITIES, derive_urban_rural
from ml.explainability.explain import explain_parcel
from ml.simulation.infra_impact import simulate_infra_uplift
from ml.training.config import resolve_model_dir
from ml.valuation.fair_price import check_fair_price, resolve_conformal_quantiles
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


@router.get("/cities")
def list_cities():
    return {"cities": [
        {"city_id": p.manifest.city_id, "name": p.manifest.display_name,
         "map_center": list(p.manifest.map_center), "data_origin": p.manifest.data_origin,
         "test_data": p.manifest.data_origin == "synthetic" and p.manifest.city_id != "madurai"}
        for p in available_cities().values()
    ]}


@router.get("/localities", response_model=LocalitiesResponse)
def list_localities(request: Request) -> LocalitiesResponse:
    """Return the 18 Madurai localities with coordinates, zone, derived urban/rural, and avg rate."""
    if city_context.get() != "madurai":
        from app.services.provenance import ProvenanceBlock
        manifest = resolve_city(city_context.get()).manifest
        return LocalitiesResponse(localities=[
            LocalityItem(locality_id=r.locality_id, locality_name=r.name,
                        latitude=r.latitude, longitude=r.longitude, zone_type=r.zone_type,
                        urban_rural=derive_urban_rural(r.zone_type), avg_price_per_sqft=None,
                        parcel_count=0, provenance=ProvenanceBlock(
                            origin="synthetic" if manifest.data_origin == "synthetic" else "unverified",
                            source_kind="seed" if manifest.data_origin == "synthetic" else "unknown",
                            source_name=manifest.display_name, is_sample=manifest.data_origin == "synthetic"))
            for r in resolve_city(city_context.get()).localities
        ])
    parcels_df: pd.DataFrame = request.app.state.parcels_df
    grouped = (
        parcels_df.groupby(["locality_id", "locality_name", "zone_type"], as_index=False)
        .agg(
            avg_price_per_sqft=("price_per_sqft", "mean"),
            parcel_count=("price_per_sqft", "count"),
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
                parcel_count=int(row.parcel_count),
                provenance=build_locality_provenance(as_of=DATASET_AS_OF_DATE),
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
    return LocalityContextResponse(
        **ctx,
        provenance=build_computed_provenance(
            model_variant="locality_context",
            model_name="Synthetic reference context",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=ctx.get("as_of_date") or DATASET_AS_OF_DATE,
        ),
    )


@router.get("/localities/{locality_id}/brief")
def get_locality_brief(
    locality_id: int,
    request: Request,
    db: Session = Depends(get_db),
):
    """Return a deterministic, fact-only locality brief (Phase 5b)."""
    from backend.brief import LocalityBriefResponse, build_locality_brief

    state = request.app.state
    projects_resp = list_seeded_infrastructure_projects(
        request=request, locality_id=locality_id, db=db
    )
    try:
        return build_locality_brief(
            locality_id=locality_id,
            parcels_df=state.parcels_df,
            model=state.model,
            preprocessor=state.preprocessor,
            explainer=state.explainer,
            model_variant=str(getattr(state, "model_variant", "unknown")),
            projects_payload=projects_resp.projects,
            db=db,
        )
    except KeyError as exc:
        raise HTTPException(
            status_code=404,
            detail=f"Locality #{locality_id} not found.",
        ) from exc


def _build_reliability_and_comparables(
    request: Request,
    parcel_row: dict[str, Any],
    predicted_price: float,
    *,
    calibration_info: Optional[dict[str, Any]] = None,
    band_low: Optional[float] = None,
    band_high: Optional[float] = None,
    far_from_known_localities: bool = False,
) -> tuple[ReliabilityBlock, ComparablesBlock]:
    """Compute rule-based reliability and comparable synthetic parcels using cached startup state."""
    parcels_df: pd.DataFrame = request.app.state.parcels_df
    rel_cfg = getattr(request.app.state, "reliability_config", None) or load_reliability_config()
    training_bounds = getattr(request.app.state, "training_range_bounds", None)
    if training_bounds is None:
        training_bounds = compute_training_range_bounds(parcels_df, config=rel_cfg.scoring)

    comps_raw = find_comparables(
        parcel_row,
        parcels_df,
        k=rel_cfg.comparables.default_k,
        config=rel_cfg.comparables,
    )

    calibration = getattr(request.app.state, "calibration", None)
    land_type = parcel_row.get("land_type")
    conformal_half_width: Optional[float] = None
    if calibration_info is not None and calibration_info.get("q_80") is not None:
        conformal_half_width = float(calibration_info["q_80"])
    elif calibration is not None:
        q_80, _ = resolve_conformal_quantiles(calibration, land_type=land_type)
        conformal_half_width = float(q_80)
    elif band_low is not None and band_high is not None and predicted_price > 0.0:
        conformal_half_width = (float(band_high) - float(band_low)) / (2.0 * float(predicted_price))

    cal_slice_n = extract_calibration_slice_n(calibration, land_type)
    rel_raw = score_reliability(
        {
            "area_sqft": parcel_row["area_sqft"],
            "road_width_ft": parcel_row["road_width_ft"],
            "land_type": land_type,
            "ml_estimate": predicted_price,
            "training_bounds": training_bounds,
            "comparables": comps_raw,
            "conformal_half_width": conformal_half_width,
            "calibration_slice_n": cal_slice_n,
            "far_from_known_localities": far_from_known_localities,
        },
        config=rel_cfg.scoring,
    )
    return (
        ReliabilityBlock(
            **rel_raw,
            provenance=build_computed_provenance(
                model_variant="rule_based",
                model_name="Reliability scorer",
                training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
                as_of=DATASET_AS_OF_DATE,
            ),
        ),
        ComparablesBlock(**comps_raw),
    )


@router.post("/valuation/predict", response_model=PredictResponse)
def predict_parcel_price(
    payload: ParcelFeaturesRequest, request: Request
) -> PredictResponse:
    """Predict price per sq ft for a single parcel using startup-loaded artifacts."""
    model = request.app.state.model
    preprocessor = request.app.state.preprocessor
    raw = payload.model_dump()
    parcel_df = pd.DataFrame([raw])
    encoded = preprocessor.transform(parcel_df)
    predicted = float(model.predict(encoded)[0])
    try:
        reliability_block, comparables_block = _build_reliability_and_comparables(
            request, raw, predicted
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    model_variant = str(getattr(request.app.state, "model_variant", "no_locality"))
    return PredictResponse(
        predicted_price_per_sqft=predicted,
        reliability=reliability_block,
        comparables=comparables_block,
        provenance=build_computed_provenance(
            model_variant=model_variant,
            model_name="LightGBM",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=DATASET_AS_OF_DATE,
        ),
    )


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
            allow_missing_asking_price=True,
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

    try:
        reliability_block, comparables_block = _build_reliability_and_comparables(
            request,
            raw,
            result["predicted_price_per_sqft"],
            calibration_info=result.get("calibration"),
            band_low=result.get("band_low"),
            band_high=result.get("band_high"),
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    model_variant = str(getattr(request.app.state, "model_variant", "no_locality"))
    return FairPriceResponse(
        **result,
        guideline=guideline_summary,
        reliability=reliability_block,
        comparables=comparables_block,
        scope=FAIR_PRICE_SCOPE,
        provenance=build_computed_provenance(
            model_variant=model_variant,
            model_name="LightGBM",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=DATASET_AS_OF_DATE,
        ),
    )


@router.post("/valuation/acquisition-cost", response_model=AcquisitionCostResponse)
def compute_acquisition_cost(
    payload: AcquisitionCostRequest,
    request: Request,
) -> AcquisitionCostResponse:
    """Compute plain land sale-deed acquisition cost using config-driven TN duty & fee rates."""
    cfg_path = getattr(request.app.state, "acquisition_cost_config_path", None)
    try:
        cfg = load_acquisition_cost_config(cfg_path)
    except AcquisitionCostNotConfiguredError:
        return AcquisitionCostResponse(
            configured=False,
            message="Rates not configured.",
            rates_verified=False,
            scope_notes=list(ACQUISITION_COST_SCOPE_NOTES),
            provenance=build_config_rates_provenance(verified=False),
        )
    except ValueError as exc:
        raise HTTPException(
            status_code=500,
            detail=f"Acquisition cost configuration is invalid: {exc}",
        ) from exc

    breakdown = calculate_acquisition_cost(
        price_per_sqft=payload.price_per_sqft,
        area_sqft=payload.area_sqft,
        guideline_value_per_sqft=payload.guideline_value_per_sqft,
        stamp_duty_pct=cfg.stamp_duty_pct,
        registration_fee_pct=cfg.registration_fee_pct,
    )

    guideline_missing_note: Optional[str] = None
    if breakdown["guideline_missing"]:
        guideline_missing_note = (
            "No matching guideline value was provided. Charges are computed on the price only; "
            "actual government charges may be higher if the official guideline value exceeds the price."
        )

    return AcquisitionCostResponse(
        configured=True,
        message=None,
        price_value=breakdown["price_value"],
        guideline_value=breakdown["guideline_value"],
        duty_base=breakdown["duty_base"],
        duty_base_source=breakdown["duty_base_source"],
        stamp_duty_pct=float(cfg.stamp_duty_pct),
        stamp_duty_amount=breakdown["stamp_duty_amount"],
        registration_fee_pct=float(cfg.registration_fee_pct),
        registration_fee_amount=breakdown["registration_fee_amount"],
        total_govt_charges=breakdown["total_govt_charges"],
        total_acquisition_cost=breakdown["total_acquisition_cost"],
        guideline_missing=breakdown["guideline_missing"],
        guideline_missing_note=guideline_missing_note,
        rounding_rule=breakdown["rounding_rule"],
        rates_verified=cfg.verified,
        rates_as_of=cfg.as_of,
        rates_source_url=cfg.source_url,
        rates_note=cfg.note,
        scope_notes=list(ACQUISITION_COST_SCOPE_NOTES),
        provenance=build_config_rates_provenance(
            verified=cfg.verified,
            source_url=cfg.source_url,
            as_of=cfg.as_of,
        ),
    )


@router.post("/valuation/sensitivity", response_model=SensitivityResponse)
def compute_parcel_sensitivity(
    payload: SensitivityRequest,
    request: Request,
) -> SensitivityResponse:
    """Compute a batched one-at-a-time price sensitivity curve for road_width or area."""
    raw = payload.model_dump()
    vary = raw.pop("vary")
    model_variant = str(getattr(request.app.state, "model_variant", "no_locality"))
    try:
        curve = compute_sensitivity_curve(
            model=request.app.state.model,
            preprocessor=request.app.state.preprocessor,
            parcels_df=request.app.state.parcels_df,
            parcel_row=raw,
            vary=vary,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return SensitivityResponse(
        **curve,
        model_variant=model_variant,
        provenance=build_computed_provenance(
            model_variant=model_variant,
            model_name="LightGBM",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=DATASET_AS_OF_DATE,
        ),
    )


@router.post("/valuation/pin", response_model=PinValuationResponse)
def valuate_map_pin(
    payload: PinValuationRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> PinValuationResponse:
    """Valuate a map point by deriving coordinate features and reusing the full valuation pipeline.

    Privacy: raw pin coordinates are never persisted or logged; only rounded coordinates
    are returned in the ``pin`` response block.
    """
    pin_cfg = load_pin_valuation_config()
    parcels_df: pd.DataFrame = request.app.state.parcels_df

    # Build locality points matching parcels_df locality_ids
    loc_rows = (
        parcels_df[["locality_id", "locality_name", "zone_type"]]
        .drop_duplicates()
        .sort_values("locality_id")
    )
    locality_points: list[tuple[int, str, str, float, float]] = []
    for row in loc_rows.itertuples(index=False):
        lname = str(row.locality_name)
        if lname in _LOCALITY_CENTROIDS:
            clat, clon = _LOCALITY_CENTROIDS[lname]
            locality_points.append((int(row.locality_id), lname, str(row.zone_type), clat, clon))

    try:
        pin_info = resolve_pin(
            payload.lat,
            payload.lng,
            config=pin_cfg,
            locality_points=locality_points,
        )
    except (PinOutOfAreaError, PinOutOfCoverageError) as exc:
        raise HTTPException(
            status_code=422,
            detail={"code": exc.code, "message": str(exc)},
        ) from exc
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    coord_features, nearest_landmarks = derive_coordinate_features(payload.lat, payload.lng)
    road_width = (
        float(payload.road_width_ft)
        if payload.road_width_ft is not None
        else pin_cfg.default_road_width_ft
    )
    parcel_row: dict[str, Any] = {
        "locality_name": pin_info["assigned_locality"],
        "zone_type": pin_info["zone_type"],
        "land_type": payload.land_type,
        "area_sqft": float(payload.area_sqft),
        "road_width_ft": road_width,
        **coord_features,
    }

    calibration = getattr(request.app.state, "calibration", None)
    if payload.asking_price is not None:
        try:
            fp_res = check_fair_price(
                model=request.app.state.model,
                preprocessor=request.app.state.preprocessor,
                parcel_row=parcel_row,
                asking_price_per_sqft=float(payload.asking_price),
                explainer=request.app.state.explainer,
                calibration=calibration,
            )
        except ValueError as exc:
            raise HTTPException(status_code=422, detail=str(exc)) from exc
        predicted = float(fp_res["predicted_price_per_sqft"])
        base_value_per_sqft: Optional[float] = float(fp_res["base_value_per_sqft"])
        interval_80_low = float(fp_res["interval_80_low"])
        interval_80_high = float(fp_res["interval_80_high"])
        interval_90_low = fp_res["interval_90_low"]
        interval_90_high = fp_res["interval_90_high"]
        calibration_info = fp_res["calibration"]
        asking_val: Optional[float] = float(fp_res["asking_price_per_sqft"])
        price_gap_pct: Optional[float] = float(fp_res["price_gap_pct"])
        verdict: Optional[str] = str(fp_res["verdict"])
        band_low: Optional[float] = float(fp_res["band_low"])
        band_high: Optional[float] = float(fp_res["band_high"])
        explanation = fp_res["explanation"]
    else:
        parcel_df = pd.DataFrame([parcel_row])
        encoded = request.app.state.preprocessor.transform(parcel_df)
        predicted = float(request.app.state.model.predict(encoded)[0])
        if calibration is not None:
            q_80, q_90 = resolve_conformal_quantiles(calibration, land_type=payload.land_type)
            interval_80_low = predicted * max(0.0, 1.0 - q_80)
            interval_80_high = predicted * (1.0 + q_80)
            interval_90_low = predicted * max(0.0, 1.0 - q_90)
            interval_90_high = predicted * (1.0 + q_90)
            calibration_info = {
                "method": str(calibration["method"]),
                "n_calibration": int(calibration["n_calibration"]),
                "groups": list(calibration["groups"]),
                "q_80": round(q_80, 6),
                "q_90": round(q_90, 6),
            }
        else:
            interval_80_low = predicted * 0.9
            interval_80_high = predicted * 1.1
            interval_90_low = None
            interval_90_high = None
            calibration_info = None
        asking_val = None
        base_value_per_sqft = None
        price_gap_pct = None
        verdict = None
        band_low = interval_80_low
        band_high = interval_80_high
        explanation = []

    guideline_summary = query_locality_guideline_summary(
        db,
        locality_name=pin_info["assigned_locality"],
        land_type=payload.land_type,
        asking_price_per_sqft=asking_val,
        predicted_price_per_sqft=predicted,
    )

    try:
        reliability_block, comparables_block = _build_reliability_and_comparables(
            request,
            parcel_row,
            predicted,
            calibration_info=calibration_info,
            band_low=band_low,
            band_high=band_high,
            far_from_known_localities=pin_info["far_from_known_localities"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    derived_context = PinDerivedContext(
        nearest_landmarks=nearest_landmarks,
        project_snapshot=PinProjectSnapshotSummary(
            nearest_project_name=str(coord_features["nearest_project_name"]),
            nearest_project_category=str(coord_features["nearest_project_category"]),
            nearest_project_distance_km=round(
                float(coord_features["nearest_project_distance_km"]), 2
            ),
            project_count_within_3km=int(coord_features["project_count_within_3km"]),
            project_count_within_5km=int(coord_features["project_count_within_5km"]),
            as_of_date=DATASET_AS_OF_DATE,
        ),
        provenance={
            "landmarks": "synthetic",
            "project_snapshot": "seeded_project",
        },
    )

    model_variant = str(getattr(request.app.state, "model_variant", "no_locality"))
    return PinValuationResponse(
        pin=PinLocationInfo(**pin_info),
        predicted_price_per_sqft=predicted,
        base_value_per_sqft=base_value_per_sqft,
        interval_80_low=interval_80_low,
        interval_80_high=interval_80_high,
        interval_90_low=interval_90_low,
        interval_90_high=interval_90_high,
        calibration=calibration_info,
        asking_price_per_sqft=asking_val,
        price_gap_pct=price_gap_pct,
        verdict=verdict,
        band_low=band_low,
        band_high=band_high,
        guideline=guideline_summary,
        reliability=reliability_block,
        comparables=comparables_block,
        explanation=explanation,
        derived_context=derived_context,
        scope=FAIR_PRICE_SCOPE,
        provenance=build_computed_provenance(
            model_variant=model_variant,
            model_name="LightGBM",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=DATASET_AS_OF_DATE,
        ),
    )


def _evaluate_compare_plot(
    plot_key: str,
    plot_in: ComparePlotInput,
    request: Request,
    db: Session,
    default_road_width_ft: float,
) -> tuple[dict[str, Any], dict[str, float]]:
    """Evaluate one plot for /valuation/compare in-process, returning (result_dict, shap_map)."""
    parcels_df: pd.DataFrame = request.app.state.parcels_df
    has_pin = plot_in.lat is not None or plot_in.lng is not None
    has_loc = plot_in.locality_id is not None

    if has_pin and (plot_in.lat is None or plot_in.lng is None):
        raise HTTPException(
            status_code=422,
            detail={
                "plot": plot_key,
                "code": "incomplete_pin",
                "message": "Both lat and lng must be provided when using pin coordinates.",
            },
        )
    if not has_pin and not has_loc:
        raise HTTPException(
            status_code=422,
            detail={
                "plot": plot_key,
                "code": "missing_location",
                "message": "Provide either locality_id or lat/lng coordinates.",
            },
        )

    pin_info: Optional[dict[str, Any]] = None
    far_flag = False
    if has_pin:
        pin_cfg = load_pin_valuation_config()
        loc_rows = (
            parcels_df[["locality_id", "locality_name", "zone_type"]]
            .drop_duplicates()
            .sort_values("locality_id")
        )
        locality_points = [
            (int(r.locality_id), str(r.locality_name), str(r.zone_type), *_LOCALITY_CENTROIDS[str(r.locality_name)])
            for r in loc_rows.itertuples(index=False)
            if str(r.locality_name) in _LOCALITY_CENTROIDS
        ]
        try:
            pin_info = resolve_pin(
                float(plot_in.lat),
                float(plot_in.lng),
                config=pin_cfg,
                locality_points=locality_points,
            )
        except (PinOutOfAreaError, PinOutOfCoverageError) as exc:
            raise HTTPException(
                status_code=422,
                detail={"plot": plot_key, "code": exc.code, "message": str(exc)},
            ) from exc
        except ValueError as exc:
            raise HTTPException(
                status_code=422,
                detail={"plot": plot_key, "code": "invalid_pin", "message": str(exc)},
            ) from exc
        coord_features, _ = derive_coordinate_features(float(plot_in.lat), float(plot_in.lng))
        locality_id = int(pin_info["locality_id"])
        locality_name = str(pin_info["assigned_locality"])
        zone_type = str(pin_info["zone_type"])
        far_flag = bool(pin_info["far_from_known_localities"])
        road_width = (
            float(plot_in.road_width_ft)
            if plot_in.road_width_ft is not None
            else pin_cfg.default_road_width_ft
        )
        parcel_row = {
            "locality_name": locality_name,
            "zone_type": zone_type,
            "land_type": plot_in.land_type,
            "area_sqft": float(plot_in.area_sqft),
            "road_width_ft": road_width,
            **coord_features,
        }
    else:
        try:
            ctx = build_locality_context(int(plot_in.locality_id), parcels_df)
        except KeyError as exc:
            raise HTTPException(
                status_code=422,
                detail={
                    "plot": plot_key,
                    "code": "unknown_locality",
                    "message": f"Locality #{plot_in.locality_id} not found.",
                },
            ) from exc
        locality_id = int(ctx["locality_id"])
        locality_name = str(ctx["locality_name"])
        zone_type = str(ctx["zone_type"])
        road_width = (
            float(plot_in.road_width_ft)
            if plot_in.road_width_ft is not None
            else float(ctx.get("typical_road_width_ft", default_road_width_ft))
        )
        parcel_row = {
            **ctx["model_features"],
            "land_type": plot_in.land_type,
            "area_sqft": float(plot_in.area_sqft),
            "road_width_ft": road_width,
        }

    # Full 28-feature SHAP breakdown (exact additivity, same explainer & base value)
    shap_res = explain_parcel(
        model=request.app.state.model,
        preprocessor=request.app.state.preprocessor,
        parcel_row=parcel_row,
        explainer=request.app.state.explainer,
        top_k=100,
    )
    shap_map = {feat: float(val) for feat, _, val in shap_res["contributions"]}
    predicted = float(shap_res["predicted_price_per_sqft"])
    base_value = float(shap_res["base_value_per_sqft"])
    estimated_total = round(predicted * float(plot_in.area_sqft), 2)

    calibration = getattr(request.app.state, "calibration", None)
    if plot_in.asking_price is not None:
        fp_res = check_fair_price(
            model=request.app.state.model,
            preprocessor=request.app.state.preprocessor,
            parcel_row=parcel_row,
            asking_price_per_sqft=float(plot_in.asking_price),
            explainer=request.app.state.explainer,
            calibration=calibration,
        )
        interval_80_low = float(fp_res["interval_80_low"])
        interval_80_high = float(fp_res["interval_80_high"])
        interval_90_low = fp_res["interval_90_low"]
        interval_90_high = fp_res["interval_90_high"]
        calibration_info = fp_res["calibration"]
        asking_val: Optional[float] = float(fp_res["asking_price_per_sqft"])
        price_gap_pct: Optional[float] = float(fp_res["price_gap_pct"])
        verdict: Optional[str] = str(fp_res["verdict"])
        band_low = float(fp_res["band_low"])
        band_high = float(fp_res["band_high"])
    else:
        if calibration is not None:
            q_80, q_90 = resolve_conformal_quantiles(calibration, land_type=plot_in.land_type)
            interval_80_low = predicted * max(0.0, 1.0 - q_80)
            interval_80_high = predicted * (1.0 + q_80)
            interval_90_low = predicted * max(0.0, 1.0 - q_90)
            interval_90_high = predicted * (1.0 + q_90)
            calibration_info = {
                "method": str(calibration["method"]),
                "n_calibration": int(calibration["n_calibration"]),
                "groups": list(calibration["groups"]),
                "q_80": round(q_80, 6),
                "q_90": round(q_90, 6),
            }
        else:
            interval_80_low = predicted * 0.9
            interval_80_high = predicted * 1.1
            interval_90_low = None
            interval_90_high = None
            calibration_info = None
        asking_val = None
        base_value_per_sqft = None
        price_gap_pct = None
        verdict = None
        band_low = interval_80_low
        band_high = interval_80_high

    guideline_summary = query_locality_guideline_summary(
        db,
        locality_name=locality_name,
        land_type=plot_in.land_type,
        asking_price_per_sqft=asking_val,
        predicted_price_per_sqft=predicted,
    )

    reliability_block, comparables_block = _build_reliability_and_comparables(
        request,
        parcel_row,
        predicted,
        calibration_info=calibration_info,
        band_low=band_low,
        band_high=band_high,
        far_from_known_localities=far_flag,
    )

    result_dict = {
        "locality_id": locality_id,
        "locality_name": locality_name,
        "zone_type": zone_type,
        "land_type": plot_in.land_type,
        "area_sqft": float(plot_in.area_sqft),
        "road_width_ft": road_width,
        "pin": PinLocationInfo(**pin_info).model_dump() if pin_info is not None else None,
        "predicted_price_per_sqft": predicted,
        "base_value_per_sqft": base_value,
        "estimated_total_price": estimated_total,
        "interval_80_low": interval_80_low,
        "interval_80_high": interval_80_high,
        "interval_90_low": interval_90_low,
        "interval_90_high": interval_90_high,
        "calibration": calibration_info,
        "asking_price_per_sqft": asking_val,
        "price_gap_pct": price_gap_pct,
        "verdict": verdict,
        "guideline": guideline_summary,
        "reliability": reliability_block.model_dump(),
        "comparables": comparables_block.model_dump(),
    }
    return result_dict, shap_map


@router.post("/valuation/compare", response_model=ComparePlotsResponse)
def compare_two_plots(
    payload: ComparePlotsRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> ComparePlotsResponse:
    """Compare two plots side by side with neutral difference summary and grouped SHAP drivers."""
    compare_cfg = load_compare_config()
    plot_a_dict, shap_a = _evaluate_compare_plot(
        "plot_a", payload.plot_a, request, db, compare_cfg.default_road_width_ft
    )
    plot_b_dict, shap_b = _evaluate_compare_plot(
        "plot_b", payload.plot_b, request, db, compare_cfg.default_road_width_ft
    )
    comparison_block = build_comparison_block(
        plot_a_dict, plot_b_dict, shap_a, shap_b, config=compare_cfg
    )
    model_variant = str(getattr(request.app.state, "model_variant", "no_locality"))
    return ComparePlotsResponse(
        plot_a=ComparePlotResult(**plot_a_dict),
        plot_b=ComparePlotResult(**plot_b_dict),
        comparison=comparison_block,
        scope=FAIR_PRICE_SCOPE,
        provenance=build_computed_provenance(
            model_variant=model_variant,
            model_name="LightGBM",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=DATASET_AS_OF_DATE,
        ),
    )


@router.post("/valuation/budget-finder")
def budget_finder_endpoint(
    payload: dict[str, Any],
    request: Request,
    db: Session = Depends(get_db),
):
    """Rank Madurai localities against a budget using parcel price quantiles and duty rules."""
    from pydantic import ValidationError
    from backend.budget_finder import BudgetFinderRequest, compute_budget_finder

    try:
        req = BudgetFinderRequest(**payload)
    except ValidationError as exc:
        raise HTTPException(status_code=422, detail=exc.errors()) from exc

    return compute_budget_finder(
        budget_inr=req.budget_inr,
        area_sqft=req.area_sqft,
        land_type=req.land_type,
        parcels_df=request.app.state.parcels_df,
        db=db,
        model_variant=str(getattr(request.app.state, "model_variant", "no_locality")),
    )


@router.get("/report/meta", response_model=ReportMetaResponse)
def get_report_meta(
    request: Request,
    db: Session = Depends(get_db),
) -> ReportMetaResponse:
    """Return model, conformal calibration, snapshot, guideline range, and report disclaimers."""
    model_variant = str(getattr(request.app.state, "model_variant", "no_locality"))
    model_dir = resolve_model_dir(model_variant, ROOT_DIR / "config.yaml")
    calibration = getattr(request.app.state, "calibration", None)
    meta = build_report_meta(
        model_variant=model_variant,
        model_dir=model_dir,
        calibration=calibration,
        db=db,
    )
    return ReportMetaResponse(
        **meta,
        provenance=build_computed_provenance(
            model_variant=model_variant,
            model_name=str(meta.get("model_name") or "LightGBM"),
            training_data_origin=(
                CURRENT_TRAINING_DATA_ORIGIN
                if meta.get("is_synthetic_training_data", True)
                else "unverified"
            ),
            as_of=meta.get("project_snapshot_as_of_date") or DATASET_AS_OF_DATE,
        ),
    )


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
    model_variant = str(getattr(request.app.state, "model_variant", "no_locality"))
    return InfraUpliftResponse(
        locality_id=int(result["locality_id"]),
        project_spec=result["project_spec"],
        uplift_fraction=float(result["uplift_fraction"]),
        baseline_mean_price=float(result["baseline_mean_price"]),
        uplift_mean_amount=float(result["uplift_mean_amount"]),
        combined_mean_price=float(result["combined_mean_price"]),
        assumption_note=str(result["assumption_note"]),
        provenance=build_computed_provenance(
            model_variant=model_variant,
            model_name="LightGBM + rule-based uplift",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=DATASET_AS_OF_DATE,
        ),
    )


@router.post("/simulation/scenarios", response_model=InfraScenariosResponse)
def simulate_infrastructure_scenarios(
    payload: InfraScenariosRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> InfraScenariosResponse:
    """Compute rule-based Low/Base/High scenario overlays on top of the ML locality baseline."""
    parcels_df: pd.DataFrame = request.app.state.parcels_df
    loc_mask = parcels_df["locality_id"] == payload.locality_id
    if not bool(loc_mask.any()):
        raise HTTPException(
            status_code=422,
            detail=f"Unknown locality_id {payload.locality_id!r}: no matching parcels found.",
        )

    loc_parcels = parcels_df.loc[loc_mask]
    locality_name = str(loc_parcels["locality_name"].iloc[0])
    clat, clon = _LOCALITY_CENTROIDS.get(
        locality_name,
        (float(loc_parcels["latitude"].mean()), float(loc_parcels["longitude"].mean())),
    )

    model = request.app.state.model
    preprocessor = request.app.state.preprocessor
    encoded = preprocessor.transform(loc_parcels)
    baseline_price = float(model.predict(encoded).mean())

    sim_v2_cfg = load_simulator_v2_config()
    linked_projects: list[dict[str, Any]] = []

    # 1. Seeded synthetic projects within max_link_radius_km of locality centroid
    if SEED_PROJECTS_PATH.is_file():
        seed_payload = read_curated_seed(SEED_PROJECTS_PATH)
        raw_projects = (
            seed_payload.get("projects", []) if isinstance(seed_payload, dict) else seed_payload
        )
        for item in raw_projects:
            plat = item.get("latitude")
            plon = item.get("longitude")
            if plat is None or plon is None:
                continue
            dist_km = haversine_km(clat, clon, float(plat), float(plon))
            if dist_km > sim_v2_cfg.max_link_radius_km:
                continue
            canonical_stage, confidence = resolve_stage_and_confidence(
                item.get("status"), sim_v2_cfg
            )
            if confidence <= 0.0:
                continue
            note_text = str(item.get("note") or "").lower()
            prov = "news_note" if "news report" in note_text else "seeded_project"
            linked_projects.append(
                {
                    "name": str(item["name"]),
                    "project_type": str(item["project_type"]),
                    "status": str(item["status"]),
                    "distance_km": dist_km,
                    "provenance_kind": prov,
                    "in_model_snapshot": True,
                }
            )

    # 2. Approved non-synthetic DB projects linked to this locality
    try:
        approved_stmt = (
            select(InfrastructureProject)
            .where(
                InfrastructureProject.is_synthetic.is_(False),
                InfrastructureProject.locality_id == payload.locality_id,
            )
            .order_by(InfrastructureProject.id)
        )
        approved_rows = list(db.scalars(approved_stmt).all())
    except OperationalError:
        approved_rows = []

    for row in approved_rows:
        _, confidence = resolve_stage_and_confidence(row.status, sim_v2_cfg)
        if confidence <= 0.0:
            continue
        linked_projects.append(
            {
                "name": str(row.name),
                "project_type": str(row.project_type),
                "status": str(row.status),
                "distance_km": 0.0,
                "provenance_kind": "notice_approved",
                "in_model_snapshot": False,
            }
        )

    # 3. Optional user hypothetical project overlay
    if payload.hypothetical_project is not None:
        hp = payload.hypothetical_project
        linked_projects.append(
            {
                "name": hp.name,
                "project_type": hp.project_type,
                "status": hp.status,
                "distance_km": hp.distance_km,
                "provenance_kind": "rule_based",
                "in_model_snapshot": False,
            }
        )

    linked_projects.sort(key=lambda p: (float(p["distance_km"]), str(p["name"])))

    try:
        scenario_res = compute_scenarios(
            baseline_price=baseline_price,
            projects_with_distance=linked_projects,
            config=sim_v2_cfg,
            area_sqft=payload.area_sqft,
            exclude_snapshot_projects=payload.exclude_snapshot_projects,
        )
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    model_variant = str(getattr(request.app.state, "model_variant", "no_locality"))
    return InfraScenariosResponse(
        locality_id=payload.locality_id,
        locality_name=locality_name,
        **scenario_res,
        provenance=build_computed_provenance(
            model_variant=model_variant,
            model_name="LightGBM + scenario overlay",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=DATASET_AS_OF_DATE,
        ),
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
    payload = read_curated_seed(SEED_PROJECTS_PATH)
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
                source_is_official=is_official_source_url(item.get("source_url")),
                source_kind="seed",
                distance_km_to_locality=seed_dist_km,
                simulator_project_type=sim_type,
                simulator_status=sim_status,
                provenance=build_infrastructure_project_provenance(
                    source_kind_raw="seed",
                    is_synthetic=True,
                    verified=bool(item["verified"]),
                    source_authority=str(item["source_authority"]),
                    source_url=item.get("source_url"),
                    as_of=DATASET_AS_OF_DATE,
                ),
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
                source_is_official=is_official_source_url(row.source_url),
                source_kind="approved_notice",
                distance_km_to_locality=0.0,
                simulator_project_type=sim_type,
                simulator_status=sim_status,
                provenance=build_infrastructure_project_provenance(
                    source_kind_raw="approved_notice",
                    is_synthetic=False,
                    verified=bool(row.is_verified),
                    source_authority=str(row.source_name),
                    source_url=row.source_url,
                    as_of=row.announced_date,
                ),
            )
        )

    if locality_id is not None:
        items = [it for it in items if it.locality_id == locality_id]

    return InfrastructureProjectsResponse(count=len(items), projects=items)
