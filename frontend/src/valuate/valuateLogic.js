/**
 * Pure business logic for the unified Valuate screen.
 * No React/JSX, no DEFAULT_PARCEL_FEATURES fallback, no hardcoded asking price (8000/8500).
 */

import { roundHalfUpRupee } from "./formatters.js";

export const ALL_LAND_TYPES = Object.freeze(["residential", "commercial", "agricultural"]);

export const AREA_TO_SQFT_FACTORS = Object.freeze({
  sqft: 1.0,
  acre: 43560.0,
  cent: 435.6,
  ground: 2400.0,
  sqm: 10.7639,
});

export function convertAreaToSqft(value, unit) {
  if (value == null || value === "" || Number.isNaN(Number(value))) {
    return null;
  }
  const normUnit = String(unit || "sqft").trim().toLowerCase();
  const factor = AREA_TO_SQFT_FACTORS[normUnit];
  if (!factor) {
    return null;
  }
  return Math.round(Number(value) * factor * 10) / 10;
}

export const DERIVED_24_FIELDS = Object.freeze([
  "latitude",
  "longitude",
  "dist_main_road_km",
  "dist_bus_stand_km",
  "dist_railway_km",
  "dist_hospital_km",
  "dist_school_km",
  "dist_commercial_hub_km",
  "dist_city_centre_km",
  "nearest_project_name",
  "nearest_project_category",
  "nearest_project_stage_as_of_date",
  "nearest_project_location_precision",
  "nearest_project_distance_km",
  "nearest_project_stage_weight",
  "nearest_project_weighted_influence",
  "project_count_within_3km",
  "project_count_within_5km",
  "weighted_influence_within_3km",
  "weighted_influence_within_5km",
  "dist_nearest_metro_km",
  "dist_nearest_ring_road_km",
  "dist_nearest_it_park_km",
  "dist_nearest_hospital_project_km",
]);

export const LOCATION_DERIVED_FIELDS = Object.freeze(DERIVED_24_FIELDS.slice(0, 9));
export const INFRA_DERIVED_FIELDS = Object.freeze(DERIVED_24_FIELDS.slice(9));

export const INT_DERIVED_FIELDS = new Set([
  "project_count_within_3km",
  "project_count_within_5km",
]);

export const STRING_DERIVED_FIELDS = new Set([
  "nearest_project_name",
  "nearest_project_category",
  "nearest_project_stage_as_of_date",
  "nearest_project_location_precision",
]);

/**
 * Single constant for the explicit "Fill with a sample plot" action.
 * Never applied automatically on mount; askingPrice stays empty.
 */
export const SAMPLE_PLOT = Object.freeze({
  localityId: "1",
  landType: "residential",
  areaSqft: "1500",
  roadWidthFt: "30",
  askingPrice: "",
});

export const INITIAL_VALUATE_FORM = Object.freeze({
  localityId: "",
  landType: "",
  areaSqft: "",
  roadWidthFt: "",
  askingPrice: "",
  tolerancePct: "",
});

/**
 * Build the exact POST /api/v1/valuation/fair-price request body from user form state,
 * loaded locality context, and any explicit overrides.
 *
 * Rules:
 * - Never falls back to DEFAULT_PARCEL_FEATURES.
 * - Omits `asking_price_per_sqft` when blank (never sends 8000 or 8500).
 * - Omits `tolerance_pct` unless the user explicitly set it.
 */
export function buildFairPricePayload(formState, derivedContext, overrides = {}) {
  if (!derivedContext || !derivedContext.model_features) {
    throw new Error("Locality context must be loaded before building a valuation request.");
  }

  const baseFeatures = derivedContext.model_features;
  const effectiveDerived = { ...baseFeatures, ...(overrides || {}) };

  const payload = {
    locality_name: String(derivedContext.locality_name || baseFeatures.locality_name || ""),
    zone_type: String(derivedContext.zone_type || baseFeatures.zone_type || ""),
    land_type: String(formState.landType || ""),
    area_sqft: parseFloat(formState.areaSqft),
    road_width_ft: parseFloat(formState.roadWidthFt),
  };

  for (const field of DERIVED_24_FIELDS) {
    const rawVal = effectiveDerived[field];
    if (STRING_DERIVED_FIELDS.has(field)) {
      payload[field] = String(rawVal ?? "");
    } else if (INT_DERIVED_FIELDS.has(field)) {
      payload[field] = parseInt(rawVal, 10);
    } else {
      payload[field] = parseFloat(rawVal);
    }
  }

  const rawAsking = formState.askingPrice != null ? String(formState.askingPrice).trim() : "";
  if (rawAsking !== "") {
    payload.asking_price_per_sqft = parseFloat(rawAsking);
  }

  const rawTol = formState.tolerancePct != null ? String(formState.tolerancePct).trim() : "";
  if (rawTol !== "") {
    payload.tolerance_pct = parseFloat(rawTol);
  }

  return payload;
}

const BACKEND_TO_FORM_FIELD = Object.freeze({
  locality_name: "localityId",
  land_type: "landType",
  area_sqft: "areaSqft",
  road_width_ft: "roadWidthFt",
  asking_price_per_sqft: "askingPrice",
  tolerance_pct: "tolerancePct",
});

/**
 * Validate visible user inputs before calling POST /api/v1/valuation/fair-price.
 * Returns `{ valid: boolean, errors: Record<string, string> }`.
 */
export function validateValuateForm(formState, { allowedLandTypes = ALL_LAND_TYPES } = {}) {
  const errors = {};
  const f = formState || {};

  if (!String(f.localityId || "").trim()) {
    errors.localityId = "Select a Madurai locality.";
  }

  const landType = String(f.landType || "").trim();
  if (!landType) {
    errors.landType = "Select a land type.";
  } else if (Array.isArray(allowedLandTypes) && !allowedLandTypes.includes(landType)) {
    errors.landType = `No training data for ${landType} in this locality.`;
  }

  const areaStr = String(f.areaSqft ?? "").trim();
  if (areaStr === "") {
    errors.areaSqft = "Enter plot area in sq ft.";
  } else {
    const areaNum = Number(areaStr);
    if (!Number.isFinite(areaNum) || areaNum <= 0) {
      errors.areaSqft = "Plot area must be greater than 0 sq ft.";
    }
  }

  const roadStr = String(f.roadWidthFt ?? "").trim();
  if (roadStr === "") {
    errors.roadWidthFt = "Enter road width in feet.";
  } else {
    const roadNum = Number(roadStr);
    if (!Number.isFinite(roadNum) || roadNum <= 0) {
      errors.roadWidthFt = "Road width must be greater than 0 ft.";
    }
  }

  const askingStr = String(f.askingPrice ?? "").trim();
  if (askingStr !== "") {
    const askingNum = Number(askingStr);
    if (!Number.isFinite(askingNum) || askingNum <= 0) {
      errors.askingPrice = "Asking price must be a positive amount per sq ft.";
    }
  }

  return {
    valid: Object.keys(errors).length === 0,
    errors,
  };
}

/**
 * Map backend 422 `fieldErrors` (e.g. `{ asking_price_per_sqft: "..." }`) onto form field names.
 */
export function mapBackendFieldErrors(fieldErrors) {
  if (!fieldErrors || typeof fieldErrors !== "object") {
    return {};
  }
  const mapped = {};
  for (const [key, msg] of Object.entries(fieldErrors)) {
    const target = BACKEND_TO_FORM_FIELD[key] || key;
    if (msg && !mapped[target]) {
      mapped[target] = String(msg);
    }
  }
  return mapped;
}

/**
 * Scale SHAP drivers so the largest absolute contribution fills 100% of its side
 * and sign determines positive (raises estimate) vs negative (lowers estimate).
 */
export function scaleDriverBars(explanation = []) {
  const list = Array.isArray(explanation) ? explanation : [];
  const sorted = [...list].sort((a, b) => Math.abs(Number(b?.effect || 0)) - Math.abs(Number(a?.effect || 0)));
  const maxAbs = sorted.reduce(
    (max, item) => Math.max(max, Math.abs(Number(item?.effect || 0))),
    0
  );

  return sorted.map((item) => {
    const effect = Number(item?.effect || 0);
    const widthPct = maxAbs > 0 ? Math.max(2, Math.round((Math.abs(effect) / maxAbs) * 100)) : 0;
    const side = effect > 0 ? "positive" : effect < 0 ? "negative" : "neutral";
    return {
      feature: String(item?.feature || ""),
      value: item?.value,
      effect,
      sentence: String(item?.sentence || ""),
      widthPct,
      side,
    };
  });
}

const VERDICT_META = Object.freeze({
  underpriced: { label: "Underpriced", tone: "success" },
  slightly_underpriced: { label: "Slightly underpriced", tone: "success" },
  fair: { label: "Fair price", tone: "info" },
  slightly_overpriced: { label: "Slightly overpriced", tone: "warning" },
  overpriced: { label: "Overpriced", tone: "danger" },
});

/**
 * Adapt raw POST /api/v1/valuation/fair-price response into the Valuate screen view model.
 * Gracefully handles null verdict/gap (when asking price was omitted) and missing optional blocks.
 */
export function adaptFairPriceResponse(response, { areaSqft = null } = {}) {
  if (!response || typeof response !== "object") {
    return null;
  }

  const estimatePerSqft = Number(response.predicted_price_per_sqft);
  const roundedEstimatePerSqft = Number.isFinite(estimatePerSqft)
    ? roundHalfUpRupee(estimatePerSqft)
    : NaN;
  const areaNum = areaSqft != null && Number.isFinite(Number(areaSqft)) && Number(areaSqft) > 0
    ? Number(areaSqft)
    : null;
  const totalValue = Number.isFinite(roundedEstimatePerSqft) && areaNum != null
    ? roundedEstimatePerSqft * areaNum
    : null;

  const hasAsking = response.asking_price_per_sqft != null;
  const verdictKey = hasAsking && response.verdict ? String(response.verdict).toLowerCase() : null;
  const verdictMeta = verdictKey
    ? VERDICT_META[verdictKey] || { label: verdictKey.replace(/_/g, " "), tone: "neutral" }
    : null;

  const provenance = response.provenance || null;
  const trainingDataOrigin = provenance?.training_data_origin || provenance?.origin || "unverified";

  return {
    estimatePerSqft,
    totalValue,
    areaSqft: areaNum,
    baseValuePerSqft:
      response.base_value_per_sqft != null ? Number(response.base_value_per_sqft) : null,
    range80: {
      low: response.interval_80_low ?? response.band_low ?? null,
      high: response.interval_80_high ?? response.band_high ?? null,
    },
    range90: {
      low: response.interval_90_low ?? null,
      high: response.interval_90_high ?? null,
    },
    hasAsking,
    askingPricePerSqft: hasAsking ? Number(response.asking_price_per_sqft) : null,
    priceGapPct: hasAsking && response.price_gap_pct != null ? Number(response.price_gap_pct) : null,
    verdict: verdictKey,
    verdictLabel: verdictMeta?.label || null,
    verdictTone: verdictMeta?.tone || null,
    calibration: response.calibration || null,
    guideline: response.guideline || null,
    reliability: response.reliability || null,
    comparables: response.comparables || null,
    drivers: scaleDriverBars(response.explanation || []),
    scope: response.scope || "",
    provenance,
    trainingDataOrigin,
  };
}

/**
 * Build the `{ inputs, result }` snapshot expected by ValuationReport.jsx.
 */
export function buildReportAdapter(rawResponse, formState, context) {
  if (!rawResponse) {
    return null;
  }
  const askingRaw = String(formState?.askingPrice ?? "").trim();
  const inputs = {
    localityId: String(formState?.localityId || ""),
    localityName: context?.locality_name || `Locality #${formState?.localityId || ""}`,
    landType: String(formState?.landType || ""),
    areaSqft: String(formState?.areaSqft || ""),
    roadWidthFt: String(formState?.roadWidthFt || ""),
  };
  if (askingRaw !== "" && Number.isFinite(Number(askingRaw))) {
    inputs.askingPrice = parseFloat(askingRaw);
  }
  return { inputs, result: rawResponse };
}
