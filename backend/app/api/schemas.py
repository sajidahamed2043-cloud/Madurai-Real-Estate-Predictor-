"""Pydantic v2 request and response schemas for the /api/v1 endpoints."""

from __future__ import annotations

from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.services.provenance import (
    CURRENT_TRAINING_DATA_ORIGIN,
    ComputedProvenanceBlock,
    ProvenanceBlock,
    build_computed_provenance,
    build_default_provenance,
)

FAIR_PRICE_SCOPE = "supported for the 18 training localities only"


class LocalityItem(BaseModel):
    """Single Madurai micro-market locality with coordinates, zone, urban/rural, and avg rate."""

    locality_id: int
    locality_name: str
    latitude: float
    longitude: float
    zone_type: str
    urban_rural: Literal["urban", "rural"]
    avg_price_per_sqft: Optional[float]
    parcel_count: Optional[int] = None
    provenance: ProvenanceBlock = Field(default_factory=build_default_provenance)


class LocalitiesResponse(BaseModel):
    """Response payload for GET /api/v1/localities."""

    localities: list[LocalityItem]


class NearestLandmarkItem(BaseModel):
    """Nearest named reference landmark for a single distance category."""

    name: str
    distance_km: float


class LocalityContextResponse(BaseModel):
    """Auto-derived location & infrastructure features for a single locality centroid."""

    locality_id: int
    locality_name: str
    zone_type: str
    urban_rural: Literal["urban", "rural"]
    as_of_date: str
    model_features: dict[str, Any]
    nearest_landmarks: dict[str, NearestLandmarkItem]
    land_type_shares: dict[str, float]
    allowed_land_types: list[str]
    default_land_type: str
    typical_area_sqft: float
    typical_road_width_ft: float
    note: str
    provenance: ComputedProvenanceBlock = Field(
        default_factory=lambda: build_computed_provenance(
            model_variant="locality_context",
            model_name="Synthetic reference context",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
        )
    )


class ParcelFeaturesRequest(BaseModel):
    """Approved 29-feature request schema for parcel valuation.

    ``locality_name`` is always accepted for schema compatibility and audit context,
    but is ignored by the preprocessor/model when ``config.yaml`` sets
    ``model.variant: "no_locality"`` (which predicts from the remaining 28 spatial,
    parcel, and infrastructure features).
    """

    model_config = ConfigDict(extra="forbid")

    # 7 categorical features (locality_name ignored when model.variant == "no_locality")
    locality_name: str = Field(
        ...,
        description=(
            "Madurai locality name. Accepted for schema compatibility; ignored as a model "
            "predictor when model.variant is 'no_locality'."
        ),
    )
    zone_type: str
    land_type: str
    nearest_project_name: str
    nearest_project_category: str
    nearest_project_stage_as_of_date: str
    nearest_project_location_precision: str

    # 22 numeric features
    latitude: float
    longitude: float
    area_sqft: float
    road_width_ft: float
    dist_main_road_km: float
    dist_bus_stand_km: float
    dist_railway_km: float
    dist_hospital_km: float
    dist_school_km: float
    dist_commercial_hub_km: float
    dist_city_centre_km: float
    nearest_project_distance_km: float
    nearest_project_stage_weight: float
    nearest_project_weighted_influence: float
    project_count_within_3km: int
    project_count_within_5km: int
    weighted_influence_within_3km: float
    weighted_influence_within_5km: float
    dist_nearest_metro_km: float
    dist_nearest_ring_road_km: float
    dist_nearest_it_park_km: float
    dist_nearest_hospital_project_km: float


class ComparableParcelItem(BaseModel):
    """Single comparable parcel from the synthetic dataset (never contains personal data)."""

    parcel_id: int
    locality_name: str
    land_type: str
    area_sqft: float
    road_width_ft: float
    price_per_sqft: float
    similarity: float
    same_locality: bool
    is_synthetic: bool = True
    provenance: ProvenanceBlock = Field(default_factory=build_default_provenance)


class ComparablesBlock(BaseModel):
    """Comparable synthetic parcels and summary price statistics."""

    items: list[ComparableParcelItem]
    median: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    dispersion: Optional[float] = None
    relaxed_land_type: bool = False


class ReliabilityBlock(BaseModel):
    """Rule-based reliability level, plain-language reasons, and signal diagnostics."""

    level: Literal["High", "Medium", "Low"]
    outside_training_range: bool = False
    reasons: list[str]
    signals: dict[str, Any]
    provenance: ComputedProvenanceBlock = Field(
        default_factory=lambda: build_computed_provenance(
            model_variant="rule_based",
            model_name="Reliability scorer",
            training_data_origin=CURRENT_TRAINING_DATA_ORIGIN,
        )
    )


class PredictResponse(BaseModel):
    """Response payload for POST /api/v1/valuation/predict."""

    predicted_price_per_sqft: float
    reliability: Optional[ReliabilityBlock] = None
    comparables: Optional[ComparablesBlock] = None
    provenance: ComputedProvenanceBlock = Field(default_factory=build_computed_provenance)


class FairPriceRequest(ParcelFeaturesRequest):
    """Request payload for POST /api/v1/valuation/fair-price."""

    asking_price_per_sqft: Optional[float] = None
    tolerance_pct: Optional[float] = None


class FairPriceExplanationItem(BaseModel):
    """Single SHAP feature contribution with plain-English sentence."""

    feature: str
    value: Any
    effect: float
    sentence: str


class FairPriceCalibrationInfo(BaseModel):
    """Metadata describing the split conformal calibration behind fair-price ranges."""

    method: str
    n_calibration: int
    groups: list[str]
    q_80: float
    q_90: float


class GuidelineComparisonRatios(BaseModel):
    """Neutral price ratios comparing asking price, ML estimate, and guideline median."""

    asking_vs_guideline: Optional[float] = None
    estimate_vs_guideline: Optional[float] = None
    asking_vs_estimate: Optional[float] = None


class GuidelineComparisonBlock(BaseModel):
    """Guideline value summary and three-way ratios for a locality."""

    available: bool
    low_support: bool = False
    has_source_url: bool = False
    fallback_land_type_used: bool = False
    median: Optional[float] = None
    min: Optional[float] = None
    max: Optional[float] = None
    count: Optional[int] = None
    as_of_date: Optional[str] = None
    ratios: GuidelineComparisonRatios
    note: str
    provenance: ProvenanceBlock = Field(default_factory=build_default_provenance)


class FairPriceResponse(BaseModel):
    """Response payload for POST /api/v1/valuation/fair-price."""

    asking_price_per_sqft: Optional[float] = None
    predicted_price_per_sqft: float
    base_value_per_sqft: Optional[float] = None
    price_gap_pct: Optional[float] = None
    verdict: Optional[str] = None
    band_low: float
    band_high: float
    interval_80_low: float
    interval_80_high: float
    interval_90_low: Optional[float] = None
    interval_90_high: Optional[float] = None
    calibration: Optional[FairPriceCalibrationInfo] = None
    tolerance_pct_note: Optional[str] = None
    guideline: Optional[GuidelineComparisonBlock] = None
    reliability: Optional[ReliabilityBlock] = None
    comparables: Optional[ComparablesBlock] = None
    explanation: list[FairPriceExplanationItem]
    scope: str = Field(default=FAIR_PRICE_SCOPE)
    provenance: ComputedProvenanceBlock = Field(default_factory=build_computed_provenance)


class AcquisitionCostRequest(BaseModel):
    """Request payload for POST /api/v1/valuation/acquisition-cost."""

    model_config = ConfigDict(extra="forbid")

    price_per_sqft: float = Field(..., gt=0.0, le=1_000_000.0)
    area_sqft: float = Field(..., gt=0.0, le=10_000_000.0)
    guideline_value_per_sqft: Optional[float] = Field(default=None, gt=0.0, le=1_000_000.0)


class AcquisitionCostResponse(BaseModel):
    """Response payload for POST /api/v1/valuation/acquisition-cost."""

    configured: bool
    message: Optional[str] = None
    price_value: Optional[int] = None
    guideline_value: Optional[int] = None
    duty_base: Optional[int] = None
    duty_base_source: Optional[Literal["price", "guideline"]] = None
    stamp_duty_pct: Optional[float] = None
    stamp_duty_amount: Optional[int] = None
    registration_fee_pct: Optional[float] = None
    registration_fee_amount: Optional[int] = None
    total_govt_charges: Optional[int] = None
    total_acquisition_cost: Optional[int] = None
    guideline_missing: Optional[bool] = None
    guideline_missing_note: Optional[str] = None
    rounding_rule: Optional[str] = None
    rates_verified: bool = False
    rates_as_of: Optional[str] = None
    rates_source_url: Optional[str] = None
    rates_note: Optional[str] = None
    scope_notes: list[str] = Field(default_factory=list)
    provenance: ProvenanceBlock = Field(default_factory=build_default_provenance)


class SensitivityRequest(ParcelFeaturesRequest):
    """Request payload for POST /api/v1/valuation/sensitivity."""

    vary: Literal["road_width", "area"]
    area_sqft: float = Field(..., gt=0.0)
    road_width_ft: float = Field(..., gt=0.0)


class SensitivityPoint(BaseModel):
    """Single evaluated point on the sensitivity curve."""

    x: float
    price_per_sqft: int
    total_value: int


class SensitivityUserPoint(BaseModel):
    """The user's own input point evaluated in the same batch."""

    x: float
    price_per_sqft: int
    total_value: int
    in_range: bool


class SensitivityTrainingRange(BaseModel):
    """Training distribution summary for the varied feature."""

    min: float
    max: float
    p5: float
    p95: float


class SensitivityResponse(BaseModel):
    """Response payload for POST /api/v1/valuation/sensitivity."""

    vary: Literal["road_width", "area"]
    unit: str
    grid_kind: Literal["discrete", "continuous_log", "continuous_linear"]
    points: list[SensitivityPoint]
    user_point: SensitivityUserPoint
    training_range: SensitivityTrainingRange
    curve_shape: Literal["monotone_increasing", "monotone_decreasing", "non_monotone", "flat"]
    curve_shape_tolerance_pct: float
    model_variant: str
    notes: list[str] = Field(default_factory=list)
    provenance: ComputedProvenanceBlock = Field(default_factory=build_computed_provenance)


class PinValuationRequest(BaseModel):
    """Request payload for POST /api/v1/valuation/pin (raw coords are never persisted or logged)."""

    model_config = ConfigDict(extra="forbid")

    lat: float
    lng: float
    land_type: Literal["residential", "commercial", "agricultural"]
    area_sqft: float = Field(..., gt=0.0)
    road_width_ft: Optional[float] = Field(default=None, gt=0.0)
    asking_price: Optional[float] = Field(default=None, gt=0.0)


class PinLocationInfo(BaseModel):
    """Rounded pin coordinates and nearest covered locality assignment."""

    lat_rounded: float
    lng_rounded: float
    locality_id: int
    assigned_locality: str
    zone_type: str
    distance_km: float
    far_from_known_localities: bool


class PinProjectSnapshotSummary(BaseModel):
    """Auto-derived infrastructure snapshot summary at the pin coordinates."""

    nearest_project_name: str
    nearest_project_category: str
    nearest_project_distance_km: float
    project_count_within_3km: int
    project_count_within_5km: int
    as_of_date: str


class PinDerivedContext(BaseModel):
    """Auto-derived landmark distances and project snapshot with provenance tags."""

    nearest_landmarks: dict[str, NearestLandmarkItem]
    project_snapshot: PinProjectSnapshotSummary
    provenance: dict[str, str]


class PinValuationResponse(BaseModel):
    """Response payload for POST /api/v1/valuation/pin reusing existing valuation blocks."""

    pin: PinLocationInfo
    predicted_price_per_sqft: float
    base_value_per_sqft: Optional[float] = None
    interval_80_low: float
    interval_80_high: float
    interval_90_low: Optional[float] = None
    interval_90_high: Optional[float] = None
    calibration: Optional[FairPriceCalibrationInfo] = None
    asking_price_per_sqft: Optional[float] = None
    price_gap_pct: Optional[float] = None
    verdict: Optional[str] = None
    band_low: Optional[float] = None
    band_high: Optional[float] = None
    guideline: Optional[GuidelineComparisonBlock] = None
    reliability: ReliabilityBlock
    comparables: ComparablesBlock
    explanation: list[FairPriceExplanationItem] = Field(default_factory=list)
    derived_context: PinDerivedContext
    scope: str = Field(default=FAIR_PRICE_SCOPE)
    provenance: ComputedProvenanceBlock = Field(default_factory=build_computed_provenance)


class ComparePlotInput(BaseModel):
    """Single plot input for POST /api/v1/valuation/compare (locality_id or lat/lng pin)."""

    model_config = ConfigDict(extra="forbid")

    locality_id: Optional[int] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    land_type: Literal["residential", "commercial", "agricultural"]
    area_sqft: float = Field(..., gt=0.0)
    road_width_ft: Optional[float] = Field(default=None, gt=0.0)
    asking_price: Optional[float] = Field(default=None, gt=0.0)


class ComparePlotsRequest(BaseModel):
    """Request payload for POST /api/v1/valuation/compare."""

    model_config = ConfigDict(extra="forbid")

    plot_a: ComparePlotInput
    plot_b: ComparePlotInput


class ComparePlotResult(BaseModel):
    """Per-plot valuation, conformal ranges, reliability, comparables, and guideline summary."""

    locality_id: int
    locality_name: str
    zone_type: str
    land_type: str
    area_sqft: float
    road_width_ft: float
    pin: Optional[PinLocationInfo] = None
    predicted_price_per_sqft: float
    base_value_per_sqft: Optional[float] = None
    estimated_total_price: float
    interval_80_low: float
    interval_80_high: float
    interval_90_low: Optional[float] = None
    interval_90_high: Optional[float] = None
    calibration: Optional[FairPriceCalibrationInfo] = None
    asking_price_per_sqft: Optional[float] = None
    price_gap_pct: Optional[float] = None
    verdict: Optional[str] = None
    guideline: Optional[GuidelineComparisonBlock] = None
    reliability: ReliabilityBlock
    comparables: ComparablesBlock


class ShapDriverGroupItem(BaseModel):
    """Grouped SHAP contribution delta (Plot A minus Plot B) in INR/sq ft."""

    group_id: str
    label: str
    delta_inr_per_sqft: float
    direction: Literal["higher_for_a", "higher_for_b", "neutral"]


class PlotComparisonSummaryBlock(BaseModel):
    """Neutral difference summary, interval overlap flags, and top SHAP driver groups."""

    price_per_sqft_diff: float
    price_per_sqft_diff_pct: float
    total_price_diff: float
    total_price_diff_pct: float
    overlap_80: bool
    overlap_90: Optional[bool] = None
    reliability_a: Literal["High", "Medium", "Low"]
    reliability_b: Literal["High", "Medium", "Low"]
    top_drivers: list[ShapDriverGroupItem]
    drivers_note: Optional[str] = None
    drivers_footnote: str = ""
    summary: list[str]
    disclaimer: str


class ComparePlotsResponse(BaseModel):
    """Response payload for POST /api/v1/valuation/compare."""

    plot_a: ComparePlotResult
    plot_b: ComparePlotResult
    comparison: PlotComparisonSummaryBlock
    scope: str = Field(default=FAIR_PRICE_SCOPE)
    provenance: ComputedProvenanceBlock = Field(default_factory=build_computed_provenance)


class GuidelineAsOfRange(BaseModel):
    """Date range of real (non-sample) guideline rows in the database."""

    min: str
    max: str


class ReportMetaResponse(BaseModel):
    """Response payload for GET /api/v1/report/meta."""

    app_name: str
    model_name: str
    model_variant: str
    model_version: str
    trained_on: str
    is_synthetic_training_data: bool
    conformal_method: Optional[str] = None
    n_calibration: Optional[int] = None
    project_snapshot_as_of_date: str
    guideline_as_of_range: Optional[GuidelineAsOfRange] = None
    reliability_thresholds_version: str
    disclaimers: list[str]
    limitations: list[str]
    provenance: ComputedProvenanceBlock = Field(default_factory=build_computed_provenance)


class InfraUpliftRequest(BaseModel):
    """Request payload for POST /api/v1/simulation/infra-uplift."""

    model_config = ConfigDict(extra="forbid")

    locality_id: int
    project_type: str
    status: str
    distance_km: float


class InfraUpliftProjectSpec(BaseModel):
    """Echoed project specification for the simulator response."""

    project_type: str
    status: str
    distance_km: float


class InfraUpliftResponse(BaseModel):
    """Summary response payload for POST /api/v1/simulation/infra-uplift."""

    locality_id: int
    project_spec: InfraUpliftProjectSpec
    uplift_fraction: float
    baseline_mean_price: float
    uplift_mean_amount: float
    combined_mean_price: float
    assumption_note: str
    provenance: ComputedProvenanceBlock = Field(default_factory=build_computed_provenance)


class HypotheticalProjectInput(BaseModel):
    """Optional hypothetical project to overlay in POST /api/v1/simulation/scenarios."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(default="Hypothetical project", min_length=1)
    project_type: str = Field(..., min_length=1)
    status: str = Field(..., min_length=1)
    distance_km: float = Field(..., ge=0.0)


class InfraScenariosRequest(BaseModel):
    """Request payload for POST /api/v1/simulation/scenarios (What-If v2)."""

    model_config = ConfigDict(extra="forbid")

    locality_id: int
    area_sqft: Optional[float] = Field(default=None, gt=0.0)
    hypothetical_project: Optional[HypotheticalProjectInput] = None
    exclude_snapshot_projects: bool = False


class ScenarioProjectContribution(BaseModel):
    """Per-project contribution within a Low/Base/High scenario."""

    name: str
    project_type: str
    resolved_type: str
    fallback_used: bool
    status: str
    canonical_stage: str
    distance_km: float
    effective_distance_km: float
    decay_factor: float
    confidence: float
    uplift_pct: float
    provenance_kind: str
    in_model_snapshot: bool = False
    excluded_by_filter: bool = False


class ScenarioLevelResult(BaseModel):
    """Aggregated outcome for one scenario band (low, base, or high)."""

    combined_uplift_pct: float
    uncapped_uplift_pct: float
    cap_applied: bool
    cap_pct: float
    projected_price_per_sqft: float
    projected_total: Optional[float] = None
    zero_effect_count: int = 0
    contributions: list[ScenarioProjectContribution]


class ScenarioAssumptionItem(BaseModel):
    """Config-driven assumption entry displayed in the UI collapsible."""

    project_type: str
    uplift_low_pct: float
    uplift_base_pct: float
    uplift_high_pct: float
    decay_radius_km: float
    decay_shape: str
    typical_horizon_years: Optional[str] = None
    assumption_note: str
    source_note: str
    fallback_used: bool = False


class InfraScenariosResponse(BaseModel):
    """Typed response for POST /api/v1/simulation/scenarios (What-If v2)."""

    locality_id: int
    locality_name: str
    available: bool
    note: Optional[str] = None
    baseline_price_per_sqft: float
    baseline_total: Optional[float] = None
    area_sqft: Optional[float] = None
    project_count: int
    exclude_snapshot_projects: bool = False
    scenarios: Optional[dict[Literal["low", "base", "high"], ScenarioLevelResult]] = None
    assumptions_used: list[ScenarioAssumptionItem]
    disclaimers: list[str]
    snapshot_disclosure: str = ""
    provenance: ComputedProvenanceBlock = Field(default_factory=build_computed_provenance)


class InfrastructureProjectItem(BaseModel):
    """Summary of an infrastructure project (seeded JSON or approved non-synthetic notice)."""

    name: str
    project_type: str
    status: str
    source_authority: str
    verified: bool
    note: Optional[str] = None
    locality_id: Optional[int] = None
    locality_name: Optional[str] = None
    is_synthetic: bool = True
    provenance_status: str = "assumed"
    source_url: Optional[str] = None
    source_is_official: bool = False
    source_kind: Literal["seed", "approved_notice"] = "seed"
    distance_km_to_locality: Optional[float] = None
    simulator_project_type: Optional[str] = None
    simulator_status: Optional[str] = None
    provenance: ProvenanceBlock = Field(default_factory=build_default_provenance)


class InfrastructureProjectsResponse(BaseModel):
    """Response payload for GET /api/v1/infrastructure/projects."""

    count: int
    projects: list[InfrastructureProjectItem]
