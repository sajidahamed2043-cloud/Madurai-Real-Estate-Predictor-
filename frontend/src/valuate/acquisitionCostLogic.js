/**
 * Pure price-basis resolution, payload building, and view-model adaptation
 * for the Valuate screen's "Total cost" tab. No React/JSX, no hidden defaults.
 */

export const MAX_PRICE_PER_SQFT = 1_000_000;

/**
 * Round a positive per-sq-ft value to the nearest whole rupee using round-half-up
 * so displayed rates and server-side acquisition-cost arithmetic reconcile cleanly.
 */
export function roundHalfUpRupee(value) {
  return Math.floor(Number(value) + 0.5);
}

/**
 * Choose initial price basis: asking price only if the user actually entered one,
 * otherwise the model estimate.
 */
export function defaultPriceBasis(adapted) {
  if (
    adapted &&
    adapted.hasAsking &&
    adapted.askingPricePerSqft != null &&
    Number(adapted.askingPricePerSqft) > 0
  ) {
    return "asking";
  }
  return "estimate";
}

/**
 * Resolve the active per-sq-ft price from the user's SegmentedControl selection.
 * Never invents a hidden default price.
 */
export function resolvePriceBasis({ basis, customPricePerSqft = "", adapted = null } = {}) {
  const safeBasis = basis === "asking" || basis === "estimate" || basis === "custom"
    ? basis
    : defaultPriceBasis(adapted);

  if (safeBasis === "asking") {
    const val = Number(adapted?.askingPricePerSqft);
    if (adapted?.hasAsking && Number.isFinite(val) && val > 0) {
      return {
        valid: true,
        basisUsed: "asking",
        label: "Asking price",
        pricePerSqft: val,
        error: "",
      };
    }
    return {
      valid: false,
      basisUsed: "asking",
      label: "Asking price",
      pricePerSqft: null,
      error: "No asking price was entered for this valuation.",
    };
  }

  if (safeBasis === "estimate") {
    const val = Number(adapted?.estimatePerSqft);
    if (Number.isFinite(val) && val > 0) {
      return {
        valid: true,
        basisUsed: "estimate",
        label: "Model estimate",
        pricePerSqft: roundHalfUpRupee(val),
        error: "",
      };
    }
    return {
      valid: false,
      basisUsed: "estimate",
      label: "Model estimate",
      pricePerSqft: null,
      error: "Model estimate is unavailable.",
    };
  }

  // custom
  const raw = String(customPricePerSqft ?? "").trim();
  if (raw === "") {
    return {
      valid: false,
      basisUsed: "custom",
      label: "Custom amount",
      pricePerSqft: null,
      error: "Enter a custom price per sq ft.",
    };
  }
  const num = Number(raw);
  if (!Number.isFinite(num) || num <= 0) {
    return {
      valid: false,
      basisUsed: "custom",
      label: "Custom amount",
      pricePerSqft: null,
      error: "Custom price must be greater than ₹0 / sq ft.",
    };
  }
  if (num > MAX_PRICE_PER_SQFT) {
    return {
      valid: false,
      basisUsed: "custom",
      label: "Custom amount",
      pricePerSqft: null,
      error: "Custom price cannot exceed ₹10,00,000 / sq ft.",
    };
  }
  return {
    valid: true,
    basisUsed: "custom",
    label: "Custom amount",
    pricePerSqft: num,
    error: "",
  };
}

/**
 * Build the exact JSON body for POST /api/v1/valuation/acquisition-cost.
 * Omits `guideline_value_per_sqft` when no matching guideline row exists.
 */
export function buildAcquisitionCostPayload({ pricePerSqft, areaSqft, guideline = null }) {
  const payload = {
    price_per_sqft: Number(pricePerSqft),
    area_sqft: Number(areaSqft),
  };
  if (
    guideline &&
    guideline.available &&
    guideline.median != null &&
    Number.isFinite(Number(guideline.median)) &&
    Number(guideline.median) > 0
  ) {
    payload.guideline_value_per_sqft = Number(guideline.median);
  }
  return payload;
}

/**
 * Adapt POST /api/v1/valuation/acquisition-cost response into the tab view model.
 */
export function adaptAcquisitionCostResponse(response) {
  if (!response || typeof response !== "object") {
    return null;
  }

  const configured = Boolean(response.configured);
  if (!configured) {
    return {
      configured: false,
      message: response.message || "Rates not configured.",
      ratesVerified: false,
      scopeNotes: Array.isArray(response.scope_notes) ? response.scope_notes : [],
      provenance: response.provenance || null,
    };
  }

  const guidelineMissing = Boolean(response.guideline_missing);
  const dutyBaseSource = response.duty_base_source === "guideline" ? "guideline" : "price";

  let dutyBaseReason;
  if (guidelineMissing) {
    dutyBaseReason =
      "Duty and fee are calculated on the price because no matching guideline value is loaded.";
  } else if (dutyBaseSource === "guideline") {
    dutyBaseReason =
      "Guideline value is higher than the price, so stamp duty and registration fee are calculated on the guideline value.";
  } else {
    dutyBaseReason =
      "Price is equal to or higher than the guideline value, so stamp duty and registration fee are calculated on the price.";
  }

  return {
    configured: true,
    priceValue: response.price_value,
    guidelineValue: response.guideline_value ?? null,
    dutyBase: response.duty_base,
    dutyBaseSource,
    dutyBaseReason,
    stampDutyPct: response.stamp_duty_pct,
    stampDutyAmount: response.stamp_duty_amount,
    registrationFeePct: response.registration_fee_pct,
    registrationFeeAmount: response.registration_fee_amount,
    totalGovtCharges: response.total_govt_charges,
    totalAcquisitionCost: response.total_acquisition_cost,
    guidelineMissing,
    guidelineMissingNote: response.guideline_missing_note || "",
    roundingRule: response.rounding_rule || "",
    ratesVerified: Boolean(response.rates_verified),
    ratesAsOf: response.rates_as_of || null,
    ratesSourceUrl: response.rates_source_url || null,
    ratesNote: response.rates_note || "",
    scopeNotes: Array.isArray(response.scope_notes) ? response.scope_notes : [],
    provenance: response.provenance || null,
  };
}
