"""Deterministic, fact-only locality brief assembly (Phase 5b).

Reuses:
- Existing ``parcels_df`` & ``_LOCALITY_CENTROIDS``
- Existing ``config.yaml`` ``plot_comparison.feature_groups`` via ``load_plot_comparison_config``
- Existing ``ml.explainability.explain`` ``_EXPLAINER_LOCK`` & ``_extract_scalar_expected_value``
- Existing ``backend.guideline.service.query_locality_guideline_summary``
- Existing ``ml.valuation.locality_context.build_locality_context`` for reference landmarks
- Existing ``app.services.provenance`` builders and ``CURRENT_TRAINING_DATA_ORIGIN``
"""

from __future__ import annotations

import threading
from collections import Counter
from decimal import Decimal, ROUND_HALF_UP
from typing import Any, Literal, Optional
from urllib.parse import urlparse

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict
from sqlalchemy.orm import Session

from app.services.provenance import (
    CURRENT_TRAINING_DATA_ORIGIN,
    ComputedProvenanceBlock,
    ProvenanceBlock,
    build_computed_provenance,
    build_locality_provenance,
)
from backend.compare.config import load_compare_config
from backend.guideline.service import query_locality_guideline_summary
from app.services.location_context import DATASET_AS_OF_DATE, build_locality_context
from ml.data_generation.localities import MADURAI_LOCALITIES
from ml.explainability.explain import _EXPLAINER_LOCK, _extract_scalar_expected_value

BRIEF_DRIVERS_METHOD = (
    "Mean model contribution over a sample of up to 100 parcels in this locality; "
    "the model has no locality input"
)
BRIEF_INFRA_NOTE = (
    "Linked projects are shown as evidence. They are not claimed to change the price."
)
BRIEF_LANDMARK_DISCLAIMER = "Reference landmark, not verified against a real place."
BRIEF_TREND_UNAVAILABLE_REASON = (
    "No dated price history in the data, so no trend is shown."
)
DRIVER_SAMPLE_SIZE = 100
DRIVER_SAMPLE_SEED = 42
DRIVER_NEUTRAL_THRESHOLD = 25

_LOCALITY_CENTROIDS: dict[str, tuple[float, float]] = {
    str(loc["name"]): (float(loc["latitude"]), float(loc["longitude"]))
    for loc in MADURAI_LOCALITIES
}

_DRIVER_CACHE_LOCK = threading.Lock()
_DRIVER_CACHE: dict[tuple[str, int, int], dict[str, Any]] = {}


def _round_half_up_int(value: float) -> int:
    return int(Decimal(str(float(value))).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


def _round_half_up_1dp(value: float) -> float:
    return float(Decimal(str(float(value))).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def _extract_host(url: Optional[str]) -> Optional[str]:
    if not url:
        return None
    try:
        host = urlparse(str(url)).hostname
        if not host:
            return None
        return host.lower().removeprefix("www.")
    except ValueError:
        return None


def clear_brief_driver_cache() -> None:
    with _DRIVER_CACHE_LOCK:
        _DRIVER_CACHE.clear()


# ---------------------------------------------------------------------------
# Strict Pydantic Schemas
# ---------------------------------------------------------------------------


class BriefCentroid(BaseModel):
    model_config = ConfigDict(extra="forbid")
    lat: float
    lng: float


class BriefLocality(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: int
    name: str
    centroid: BriefCentroid


class BriefRank(BaseModel):
    model_config = ConfigDict(extra="forbid")
    position: int
    of: int


class BriefPrice(BaseModel):
    model_config = ConfigDict(extra="forbid")
    per_sqft: int
    basis: str
    parcel_count: int
    rank: BriefRank
    vs_city_median_pct: float
    provenance: ComputedProvenanceBlock


class BriefDriverItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    group: str
    label: str
    mean_contribution_per_sqft: int
    direction: Literal["raises", "lowers", "neutral"]


class BriefDrivers(BaseModel):
    model_config = ConfigDict(extra="forbid")
    method: str
    base_value_per_sqft: int
    sample_size: int
    items: list[BriefDriverItem]
    provenance: ComputedProvenanceBlock


class BriefProjectItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: Optional[str] = None
    name: str
    status: str
    announced_date: Optional[str] = None
    source_host: Optional[str] = None
    provenance: ProvenanceBlock


class BriefInfrastructure(BaseModel):
    model_config = ConfigDict(extra="forbid")
    projects: list[BriefProjectItem]
    counts_by_status: dict[str, int]
    note: str


class BriefGuideline(BaseModel):
    model_config = ConfigDict(extra="forbid")
    available: bool
    value_per_sqft: Optional[float] = None
    note: str


class BriefLandmarkItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    category: str
    name: str
    distance_km: float
    disclaimer: str


class BriefTrend(BaseModel):
    model_config = ConfigDict(extra="forbid")
    available: bool
    reason: str


class LocalityBriefResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")
    locality: BriefLocality
    price: BriefPrice
    drivers: BriefDrivers
    infrastructure: BriefInfrastructure
    guideline: BriefGuideline
    landmarks: list[BriefLandmarkItem]
    trend: BriefTrend
    data_gaps: list[str]


# ---------------------------------------------------------------------------
# Feature-Group Attribution (deterministic, cached, exact TreeSHAP)
# ---------------------------------------------------------------------------


def _build_feature_to_group_map() -> tuple[dict[str, str], dict[str, str]]:
    cfg = load_compare_config()
    feat_to_group: dict[str, str] = {}
    group_labels: dict[str, str] = {}
    for grp in cfg.feature_groups:
        group_labels[grp.group_id] = grp.label
        for feat in grp.features:
            feat_to_group[str(feat)] = grp.group_id
    if "other" not in group_labels:
        group_labels["other"] = "Other features"
    return feat_to_group, group_labels


def compute_locality_drivers(
    *,
    locality_id: int,
    parcels_df: pd.DataFrame,
    model: Any,
    preprocessor: Any,
    explainer: Any,
    model_variant: str,
    sample_size_limit: int = DRIVER_SAMPLE_SIZE,
    use_cache: bool = True,
) -> dict[str, Any]:
    """Compute exact mean SHAP contributions grouped by ``plot_comparison.feature_groups``.

    Returns raw unrounded values alongside rounded display items so tests can verify
    exact additivity cleanly.
    """
    cache_key = (str(model_variant), id(model), int(locality_id))
    if use_cache:
        with _DRIVER_CACHE_LOCK:
            cached = _DRIVER_CACHE.get(cache_key)
            if cached is not None:
                return cached

    loc_df = parcels_df[parcels_df["locality_id"] == int(locality_id)].sort_index()
    if loc_df.empty:
        raise KeyError(f"Locality #{locality_id} not found.")

    n_sample = min(int(sample_size_limit), len(loc_df))
    if n_sample < len(loc_df):
        sample_df = loc_df.sample(n=n_sample, random_state=DRIVER_SAMPLE_SEED)
    else:
        sample_df = loc_df

    encoded_df = preprocessor.transform(sample_df)
    preds = np.asarray(model.predict(encoded_df), dtype=np.float64)

    with _EXPLAINER_LOCK:
        shap_matrix = np.asarray(explainer.shap_values(encoded_df), dtype=np.float64)
        base_value_raw = _extract_scalar_expected_value(explainer)

    mean_shap_per_col = shap_matrix.mean(axis=0)
    feat_to_group, group_labels = _build_feature_to_group_map()

    group_totals: dict[str, float] = {gid: 0.0 for gid in group_labels}
    for col_name, col_val in zip(encoded_df.columns, mean_shap_per_col):
        gid = feat_to_group.get(str(col_name), "other")
        group_totals[gid] = group_totals.get(gid, 0.0) + float(col_val)

    all_items: list[dict[str, Any]] = []
    for gid, raw_val in group_totals.items():
        rounded_val = _round_half_up_int(raw_val)
        if abs(rounded_val) < DRIVER_NEUTRAL_THRESHOLD:
            direction: Literal["raises", "lowers", "neutral"] = "neutral"
        elif rounded_val > 0:
            direction = "raises"
        else:
            direction = "lowers"
        all_items.append(
            {
                "group": gid,
                "label": group_labels[gid],
                "mean_contribution_per_sqft": rounded_val,
                "direction": direction,
                "_abs_raw": abs(raw_val),
                "_raw": raw_val,
            }
        )

    all_items.sort(key=lambda item: (-item["_abs_raw"], item["group"]))
    top_items = [
        {
            "group": item["group"],
            "label": item["label"],
            "mean_contribution_per_sqft": item["mean_contribution_per_sqft"],
            "direction": item["direction"],
        }
        for item in all_items[:5]
    ]

    result = {
        "method": BRIEF_DRIVERS_METHOD,
        "base_value_per_sqft": _round_half_up_int(base_value_raw),
        "base_value_raw": float(base_value_raw),
        "mean_prediction_raw": float(preds.mean()),
        "all_group_totals_raw": {k: float(v) for k, v in group_totals.items()},
        "sample_size": int(n_sample),
        "items": top_items,
    }

    if use_cache:
        with _DRIVER_CACHE_LOCK:
            _DRIVER_CACHE[cache_key] = result
    return result


# ---------------------------------------------------------------------------
# Brief Assembly
# ---------------------------------------------------------------------------


def build_locality_brief(
    *,
    locality_id: int,
    parcels_df: pd.DataFrame,
    model: Any,
    preprocessor: Any,
    explainer: Any,
    model_variant: str,
    projects_payload: list[Any],
    db: Session,
) -> LocalityBriefResponse:
    grouped = (
        parcels_df.groupby(["locality_id", "locality_name", "zone_type"], as_index=False)
        .agg(
            avg_price_per_sqft=("price_per_sqft", "mean"),
            parcel_count=("price_per_sqft", "count"),
            mean_lat=("latitude", "mean"),
            mean_lon=("longitude", "mean"),
        )
        .sort_values("avg_price_per_sqft", ascending=False)
        .reset_index(drop=True)
    )

    match = grouped[grouped["locality_id"] == int(locality_id)]
    if match.empty:
        raise KeyError(f"Locality #{locality_id} not found.")

    row_idx = int(match.index[0])
    row = match.iloc[0]
    name = str(row["locality_name"])
    avg_price = float(row["avg_price_per_sqft"])
    parcel_count = int(row["parcel_count"])
    lat, lng = _LOCALITY_CENTROIDS.get(name, (float(row["mean_lat"]), float(row["mean_lon"])))

    city_median = float(grouped["avg_price_per_sqft"].median())
    vs_median_pct = _round_half_up_1dp(((avg_price - city_median) / city_median) * 100.0) if city_median > 0 else 0.0

    loc_prov_base = build_locality_provenance(as_of=DATASET_AS_OF_DATE).model_dump()
    price_provenance = ComputedProvenanceBlock(
        **loc_prov_base,
        model_variant=str(model_variant),
        training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
    )

    driver_data = compute_locality_drivers(
        locality_id=int(locality_id),
        parcels_df=parcels_df,
        model=model,
        preprocessor=preprocessor,
        explainer=explainer,
        model_variant=str(model_variant),
    )

    # Infrastructure projects (reused from v1.list_seeded_infrastructure_projects)
    proj_items: list[BriefProjectItem] = []
    status_counter: Counter[str] = Counter()
    for p in projects_payload:
        p_dict = p.model_dump() if hasattr(p, "model_dump") else dict(p)
        prov_dict = p_dict.get("provenance") or {}
        if isinstance(prov_dict, BaseModel):
            prov_dict = prov_dict.model_dump()
        prov_block = ProvenanceBlock(**prov_dict)
        status_str = str(p_dict.get("status") or "unknown")
        status_counter[status_str] += 1
        src_url = prov_block.source_url or p_dict.get("source_url")
        proj_id = p_dict.get("id") or p_dict.get("project_id") or p_dict.get("source_kind")
        proj_items.append(
            BriefProjectItem(
                id=str(proj_id) if proj_id is not None else None,
                name=str(p_dict.get("name") or ""),
                status=status_str,
                announced_date=prov_block.as_of,
                source_host=_extract_host(src_url),
                provenance=prov_block,
            )
        )

    # Guideline lookup (reused from backend.guideline.service)
    gv_summary = query_locality_guideline_summary(db, locality_name=name)
    gv_val = gv_summary.get("median")
    gv_available = bool(gv_summary.get("available") and gv_val is not None)
    guideline = BriefGuideline(
        available=gv_available,
        value_per_sqft=round(float(gv_val), 2) if gv_available else None,
        note=(
            f"Guideline value on file: ₹{float(gv_val):,.2f} / sq ft"
            if gv_available
            else "No guideline value on file for this locality"
        ),
    )

    # Reference landmarks (reused from build_locality_context)
    ctx = build_locality_context(int(locality_id), parcels_df)
    landmarks: list[BriefLandmarkItem] = []
    for cat, lm in (ctx.get("nearest_landmarks") or {}).items():
        if not lm:
            continue
        landmarks.append(
            BriefLandmarkItem(
                category=str(cat),
                name=str(lm.get("name") or ""),
                distance_km=round(float(lm.get("distance_km") or 0.0), 2),
                disclaimer=BRIEF_LANDMARK_DISCLAIMER,
            )
        )

    trend = BriefTrend(available=False, reason=BRIEF_TREND_UNAVAILABLE_REASON)

    # Fact-driven data gaps only
    data_gaps: list[str] = []
    if price_provenance.origin == "synthetic":
        data_gaps.append("Prices are synthetic training-parcel averages")
    if not guideline.available:
        data_gaps.append("No guideline value on file")
    data_gaps.append("No hand-noted asking prices")
    if not trend.available:
        data_gaps.append("No dated price history")
    if landmarks:
        data_gaps.append("Landmarks are reference points, not verified places")
    if not proj_items:
        data_gaps.append("No linked infrastructure projects on file")

    return LocalityBriefResponse(
        locality=BriefLocality(
            id=int(locality_id),
            name=name,
            centroid=BriefCentroid(lat=lat, lng=lng),
        ),
        price=BriefPrice(
            per_sqft=_round_half_up_int(avg_price),
            basis="Average of model training parcels",
            parcel_count=parcel_count,
            rank=BriefRank(position=row_idx + 1, of=len(grouped)),
            vs_city_median_pct=vs_median_pct,
            provenance=price_provenance,
        ),
        drivers=BriefDrivers(
            method=driver_data["method"],
            base_value_per_sqft=driver_data["base_value_per_sqft"],
            sample_size=driver_data["sample_size"],
            items=[BriefDriverItem(**item) for item in driver_data["items"]],
            provenance=build_computed_provenance(
                model_variant=str(model_variant),
                model_name="Locality SHAP driver average",
                training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
                as_of=DATASET_AS_OF_DATE,
            ),
        ),
        infrastructure=BriefInfrastructure(
            projects=proj_items,
            counts_by_status=dict(status_counter),
            note=BRIEF_INFRA_NOTE,
        ),
        guideline=guideline,
        landmarks=landmarks,
        trend=trend,
        data_gaps=data_gaps,
    )
