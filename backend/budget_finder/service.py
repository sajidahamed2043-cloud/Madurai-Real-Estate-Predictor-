"""Pure budget-to-locality finder using training-parcel quantiles and acquisition-cost rules."""

from __future__ import annotations

from decimal import Decimal, ROUND_HALF_UP
from typing import Literal, Optional

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.services.location_context import DATASET_AS_OF_DATE
from app.services.provenance import (
    CURRENT_TRAINING_DATA_ORIGIN,
    ComputedProvenanceBlock,
    build_computed_provenance,
)
from backend.acquisition_cost import (
    AcquisitionCostConfig,
    AcquisitionCostNotConfiguredError,
    calculate_acquisition_cost,
    load_acquisition_cost_config,
)
from backend.guideline.service import query_locality_guideline_summary

MIN_PARCEL_COUNT = 20
STATUS_ORDER = {"within": 0, "stretch": 1, "over": 2, "insufficient_data": 3}

LandType = Literal["residential", "commercial", "agricultural"]
BudgetStatus = Literal["within", "stretch", "over", "insufficient_data"]


def _round_rupee(value: float | Decimal) -> int:
    return int(Decimal(str(value)).quantize(Decimal("1"), rounding=ROUND_HALF_UP))


class BudgetFinderRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_inr: float = Field(..., gt=0.0, le=1_000_000_000_000.0)
    area_sqft: float = Field(..., gt=0.0, le=10_000_000.0)
    land_type: LandType


class BudgetFinderLocalityItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    locality_id: int
    locality_name: str
    zone_type: str
    parcel_count: int
    status: BudgetStatus
    median_per_sqft: Optional[int] = None
    p25_per_sqft: Optional[int] = None
    p75_per_sqft: Optional[int] = None
    median_price_value: Optional[int] = None
    median_govt_charges: Optional[int] = None
    median_total_cost: Optional[int] = None
    p25_total_cost: Optional[int] = None
    p75_total_cost: Optional[int] = None
    guideline_missing: bool = True
    guideline_value_per_sqft: Optional[float] = None


class BudgetFinderCounts(BaseModel):
    model_config = ConfigDict(extra="forbid")

    within: int
    stretch: int
    over: int
    insufficient_data: int


class BudgetFinderResponse(BaseModel):
    model_config = ConfigDict(extra="forbid")

    budget_inr: int
    area_sqft: float
    land_type: LandType
    charges_configured: bool
    rates_verified: bool
    rates_as_of: Optional[str] = None
    counts: BudgetFinderCounts
    localities: list[BudgetFinderLocalityItem]
    provenance: ComputedProvenanceBlock


def _total_for_rate(
    *,
    per_sqft: int,
    area_sqft: float,
    guideline_val: Optional[float],
    cost_cfg: Optional[AcquisitionCostConfig],
) -> tuple[int, int, int]:
    """Return ``(price_value, govt_charges, total_cost)`` for a rounded per-sqft rate."""
    if cost_cfg is None:
        price_val = _round_rupee(Decimal(per_sqft) * Decimal(str(area_sqft)))
        return price_val, 0, price_val

    res = calculate_acquisition_cost(
        price_per_sqft=per_sqft,
        area_sqft=area_sqft,
        stamp_duty_pct=cost_cfg.stamp_duty_pct,
        registration_fee_pct=cost_cfg.registration_fee_pct,
        guideline_value_per_sqft=guideline_val,
    )
    return (
        int(res["price_value"]),
        int(res["total_govt_charges"]),
        int(res["total_acquisition_cost"]),
    )


def compute_budget_finder(
    *,
    budget_inr: float,
    area_sqft: float,
    land_type: LandType,
    parcels_df: pd.DataFrame,
    db: Session,
    cost_cfg: Optional[AcquisitionCostConfig] = None,
    load_config: bool = True,
    model_variant: str = "no_locality",
) -> BudgetFinderResponse:
    """Rank all localities against a user budget using parcel price quantiles and duty rules."""
    active_cfg = cost_cfg
    if active_cfg is None and load_config:
        try:
            active_cfg = load_acquisition_cost_config()
        except AcquisitionCostNotConfiguredError:
            active_cfg = None

    charges_configured = active_cfg is not None
    rates_verified = bool(active_cfg.verified) if active_cfg is not None else False
    rates_as_of = active_cfg.as_of if active_cfg is not None else None
    budget_int = _round_rupee(budget_inr)

    loc_meta = (
        parcels_df[["locality_id", "locality_name", "zone_type"]]
        .drop_duplicates(subset=["locality_id"])
        .sort_values("locality_id")
    )

    items: list[BudgetFinderLocalityItem] = []
    counts = {"within": 0, "stretch": 0, "over": 0, "insufficient_data": 0}

    for meta in loc_meta.itertuples(index=False):
        lid = int(meta.locality_id)
        lname = str(meta.locality_name)
        zone = str(meta.zone_type)

        sub = parcels_df[
            (parcels_df["locality_id"] == lid) & (parcels_df["land_type"] == land_type)
        ]
        n = int(len(sub))

        gv_summary = query_locality_guideline_summary(
            db, locality_name=lname, land_type=land_type
        )
        gv_val_raw = gv_summary.get("median")
        gv_available = bool(gv_summary.get("available") and gv_val_raw is not None)
        gv_val = float(gv_val_raw) if gv_available else None

        if n < MIN_PARCEL_COUNT:
            counts["insufficient_data"] += 1
            items.append(
                BudgetFinderLocalityItem(
                    locality_id=lid,
                    locality_name=lname,
                    zone_type=zone,
                    parcel_count=n,
                    status="insufficient_data",
                    guideline_missing=not gv_available,
                    guideline_value_per_sqft=round(gv_val, 2) if gv_val is not None else None,
                )
            )
            continue

        prices = sub["price_per_sqft"].to_numpy(dtype=np.float64)
        p25_rate = _round_rupee(float(np.percentile(prices, 25)))
        med_rate = _round_rupee(float(np.percentile(prices, 50)))
        p75_rate = _round_rupee(float(np.percentile(prices, 75)))

        _, _, p25_total = _total_for_rate(
            per_sqft=p25_rate, area_sqft=area_sqft, guideline_val=gv_val, cost_cfg=active_cfg
        )
        med_price, med_charges, med_total = _total_for_rate(
            per_sqft=med_rate, area_sqft=area_sqft, guideline_val=gv_val, cost_cfg=active_cfg
        )
        _, _, p75_total = _total_for_rate(
            per_sqft=p75_rate, area_sqft=area_sqft, guideline_val=gv_val, cost_cfg=active_cfg
        )

        if med_total <= budget_int:
            status: BudgetStatus = "within"
        elif p25_total <= budget_int < med_total:
            status = "stretch"
        else:
            status = "over"

        counts[status] += 1
        items.append(
            BudgetFinderLocalityItem(
                locality_id=lid,
                locality_name=lname,
                zone_type=zone,
                parcel_count=n,
                status=status,
                median_per_sqft=med_rate,
                p25_per_sqft=p25_rate,
                p75_per_sqft=p75_rate,
                median_price_value=med_price,
                median_govt_charges=med_charges,
                median_total_cost=med_total,
                p25_total_cost=p25_total,
                p75_total_cost=p75_total,
                guideline_missing=not gv_available,
                guideline_value_per_sqft=round(gv_val, 2) if gv_val is not None else None,
            )
        )

    items.sort(
        key=lambda it: (
            STATUS_ORDER[it.status],
            it.median_total_cost if it.median_total_cost is not None else float("inf"),
            it.locality_name,
        )
    )

    return BudgetFinderResponse(
        budget_inr=budget_int,
        area_sqft=float(area_sqft),
        land_type=land_type,
        charges_configured=charges_configured,
        rates_verified=rates_verified,
        rates_as_of=rates_as_of,
        counts=BudgetFinderCounts(**counts),
        localities=items,
        provenance=build_computed_provenance(
            model_variant=str(model_variant),
            model_name="Training-parcel quantile summary + acquisition cost rules",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
            as_of=DATASET_AS_OF_DATE,
        ),
    )
