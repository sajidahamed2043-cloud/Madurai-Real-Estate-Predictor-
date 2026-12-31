import { screeningMatchesValuation } from "../utils/reportMatching.js";

export function matchesBuyScreening(screening, form, documentId, cityId) {
  // Verify's tolerance is for the document comparison, never for identifying a plot.
  const compared = screening?.comparedInputs;
  return Boolean(cityId && screening?.cityId === cityId && documentId != null &&
    screening.document_id === documentId && compared?.localityId != null &&
    form?.localityId && Number(compared.areaSqft) === Number(form.areaSqft) &&
    screeningMatchesValuation(screening, form) && screening.checks.length);
}

export function mismatch({ areaSqft, plotWidthFt, plotDepthFt }) {
  return areaSqft > 0 && plotWidthFt > 0 && plotDepthFt > 0 &&
    Math.abs(plotWidthFt * plotDepthFt - areaSqft) > 1e-6;
}

export function priceStatus(price, range) {
  if (!(price > 0 && range?.low > 0 && range.high >= +range.low)) return "Not checked";
  return +price < +range.low ? "Below range" : +price > +range.high ? "Above range" : "Within range";
}

export function budgetStatus(total, budget) {
  if (!(total > 0 && budget > 0)) return "Not checked";
  return +total > +budget ? "Over budget" : "Within budget";
}

export function covered(plan) {
  return plan?.feasible && ["official_rule", "unverified_rule"].includes(plan.floor_area_source)
    && plan.floor_area_limit_sqft > 0 && plan.buildable_footprint_sqft > 0 && !plan.missing_setbacks?.length;
}

export function costPerBuildable(total, plan) {
  if (!covered(plan) || !(total > 0) || !Number.isFinite(+total) || !Number.isFinite(+plan.floor_area_limit_sqft)) return null;
  return total / plan.floor_area_limit_sqft;
}
