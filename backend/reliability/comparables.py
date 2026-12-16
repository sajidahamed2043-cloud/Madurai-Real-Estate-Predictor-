"""Pure-function comparable parcel matching over the synthetic parcel dataset."""

from __future__ import annotations

import math
from typing import Any, Mapping, Optional, Sequence, Union

import numpy as np
import pandas as pd

from backend.app.services.provenance import build_comparable_parcel_provenance
from backend.reliability.config import ComparablesConfig, load_reliability_config

DatasetLike = Union[pd.DataFrame, Sequence[Mapping[str, Any]]]


def _norm_str(value: Any) -> str:
    if value is None:
        return ""
    return str(value).strip().lower()


def _extract_road_width(mapping: Mapping[str, Any]) -> float:
    if "road_width_ft" in mapping and mapping["road_width_ft"] is not None:
        return float(mapping["road_width_ft"])
    if "road_width" in mapping and mapping["road_width"] is not None:
        return float(mapping["road_width"])
    raise ValueError("Parcel record must include 'road_width_ft' or 'road_width'.")


def _area_similarity(query_area: float, cand_area: float, area_log_scale: float) -> float:
    if query_area <= 0.0 or cand_area <= 0.0:
        return 0.0
    if not (math.isfinite(query_area) and math.isfinite(cand_area)):
        return 0.0
    log_ratio = abs(math.log(cand_area / query_area))
    return float(math.exp(-log_ratio / area_log_scale))


def _road_width_similarity(
    query_road: float, cand_road: float, road_width_scale_ft: float
) -> float:
    if not (math.isfinite(query_road) and math.isfinite(cand_road)):
        return 0.0
    diff = abs(cand_road - query_road)
    return max(0.0, 1.0 - (diff / road_width_scale_ft))


def _normalize_dataset(dataset: DatasetLike) -> list[dict[str, Any]]:
    """Convert a DataFrame or sequence of mappings into clean synthetic-only dicts.

    Never reads or copies owner or personal fields; only whitelisted parcel attributes.
    """
    records: list[dict[str, Any]] = []
    if isinstance(dataset, pd.DataFrame):
        if dataset.empty:
            return records
        has_parcel_id = "parcel_id" in dataset.columns
        has_id = "id" in dataset.columns
        road_col = "road_width_ft" if "road_width_ft" in dataset.columns else "road_width"
        required = ("locality_name", "land_type", "area_sqft", road_col, "zone_type", "price_per_sqft")
        missing = [c for c in required if c not in dataset.columns]
        if missing:
            raise ValueError(f"Dataset DataFrame is missing required columns: {missing}")

        for pos, row in enumerate(dataset.itertuples(index=False)):
            if has_parcel_id:
                pid = int(getattr(row, "parcel_id"))
            elif has_id:
                pid = int(getattr(row, "id"))
            else:
                pid = pos + 1
            records.append(
                {
                    "parcel_id": pid,
                    "locality_name": str(getattr(row, "locality_name")),
                    "land_type": str(getattr(row, "land_type")),
                    "zone_type": str(getattr(row, "zone_type")),
                    "area_sqft": float(getattr(row, "area_sqft")),
                    "road_width_ft": float(getattr(row, road_col)),
                    "price_per_sqft": float(getattr(row, "price_per_sqft")),
                }
            )
        return records

    for pos, item in enumerate(dataset):
        if "parcel_id" in item and item["parcel_id"] is not None:
            pid = int(item["parcel_id"])
        elif "id" in item and item["id"] is not None:
            pid = int(item["id"])
        else:
            pid = pos + 1
        records.append(
            {
                "parcel_id": pid,
                "locality_name": str(item["locality_name"]),
                "land_type": str(item["land_type"]),
                "zone_type": str(item["zone_type"]),
                "area_sqft": float(item["area_sqft"]),
                "road_width_ft": _extract_road_width(item),
                "price_per_sqft": float(item["price_per_sqft"]),
            }
        )
    return records


def find_comparables(
    query: Mapping[str, Any],
    dataset: DatasetLike,
    k: Optional[int] = None,
    *,
    config: Optional[ComparablesConfig] = None,
) -> dict[str, Any]:
    """Return the top-k most comparable synthetic parcels and price summary stats.

    Scoring factors (weights from ``config.yaml`` under ``reliability.comparables``):
      - same locality (strong preference)
      - same land_type (hard filter when >= k matches exist, else relax and flag)
      - area_sqft similarity (log-ratio exponential decay)
      - road_width similarity (linear decay)
      - zone_type match

    Deterministic tie-break: ascending ``parcel_id``.
    """
    cfg = config if config is not None else load_reliability_config().comparables
    target_k = cfg.default_k if k is None else int(k)
    if target_k < 0:
        raise ValueError(f"k must be non-negative; got {target_k}.")

    records = _normalize_dataset(dataset)
    if not records or target_k == 0:
        return {
            "items": [],
            "median": None,
            "min": None,
            "max": None,
            "dispersion": None,
            "relaxed_land_type": False,
        }

    q_locality = _norm_str(query.get("locality_name"))
    q_land_type = _norm_str(query.get("land_type"))
    q_zone_type = _norm_str(query.get("zone_type"))
    q_area = float(query["area_sqft"])
    q_road = _extract_road_width(query)

    same_land_type_pool = [
        rec for rec in records if _norm_str(rec["land_type"]) == q_land_type
    ]
    if len(same_land_type_pool) >= target_k:
        candidates = same_land_type_pool
        relaxed_land_type = False
    else:
        candidates = records
        relaxed_land_type = True

    weights = cfg.weights
    weight_sum = sum(weights.values())

    scored: list[tuple[float, int, dict[str, Any]]] = []
    for rec in candidates:
        same_loc = _norm_str(rec["locality_name"]) == q_locality
        same_lt = _norm_str(rec["land_type"]) == q_land_type
        same_zone = _norm_str(rec["zone_type"]) == q_zone_type
        area_sim = _area_similarity(q_area, rec["area_sqft"], cfg.area_log_scale)
        road_sim = _road_width_similarity(q_road, rec["road_width_ft"], cfg.road_width_scale_ft)

        raw_score = (
            weights["same_locality"] * (1.0 if same_loc else 0.0)
            + weights["same_land_type"] * (1.0 if same_lt else 0.0)
            + weights["zone_type_match"] * (1.0 if same_zone else 0.0)
            + weights["area_similarity"] * area_sim
            + weights["road_width_similarity"] * road_sim
        ) / weight_sum
        similarity = round(max(0.0, min(1.0, raw_score)), 4)

        item = {
            "parcel_id": rec["parcel_id"],
            "locality_name": rec["locality_name"],
            "land_type": rec["land_type"],
            "area_sqft": round(rec["area_sqft"], 2),
            "road_width_ft": round(rec["road_width_ft"], 2),
            "price_per_sqft": round(rec["price_per_sqft"], 2),
            "similarity": similarity,
            "same_locality": same_loc,
            "is_synthetic": True,
            "provenance": build_comparable_parcel_provenance(is_synthetic=True).model_dump(),
        }
        # Sort key: highest similarity first, deterministic tie-break by lowest parcel_id.
        scored.append((-similarity, rec["parcel_id"], item))

    scored.sort(key=lambda tup: (tup[0], tup[1]))
    top_items = [tup[2] for tup in scored[:target_k]]

    prices = np.array([item["price_per_sqft"] for item in top_items], dtype=float)
    median_val = float(np.median(prices))
    min_val = float(np.min(prices))
    max_val = float(np.max(prices))
    if median_val > 0.0:
        q25, q75 = np.percentile(prices, [25.0, 75.0])
        dispersion_val: Optional[float] = round(float((q75 - q25) / median_val), 4)
    else:
        dispersion_val = None

    return {
        "items": top_items,
        "median": round(median_val, 2),
        "min": round(min_val, 2),
        "max": round(max_val, 2),
        "dispersion": dispersion_val,
        "relaxed_land_type": relaxed_land_type,
    }
