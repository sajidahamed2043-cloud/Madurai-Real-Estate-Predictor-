/**
 * Pure templates, lakh/crore formatter, grouping, and wording-guard helpers
 * for the Phase 6b Budget-to-Locality Finder. No React/JSX.
 */

import { formatInr } from "../valuate/formatters.js";
import { resolveSafeOrigin } from "../explore/exploreLogic.js";

export const BUDGET_LAND_TYPES = Object.freeze([
  "residential",
  "commercial",
  "agricultural",
]);

export const FORBIDDEN_BUDGET_WORDS = Object.freeze([
  "rising",
  "falling",
  "growth",
  "grow",
  "appreciat",
  "boom",
  "surge",
  "forecast",
  "will",
  "expected to",
  "going up",
  "going down",
  "available for sale",
]);

export const INITIAL_BUDGET_FORM = Object.freeze({
  budgetInr: "",
  areaSqft: "",
  landType: "",
});

export const SAMPLE_BUDGET_FORM = Object.freeze({
  budgetInr: "8500000",
  areaSqft: "1500",
  landType: "residential",
});

export const STATUS_LABELS = Object.freeze({
  within: "Within budget",
  stretch: "Stretch (p25 fits, median over)",
  over: "Over budget",
  insufficient_data: "Insufficient data (<20 parcels)",
});

export const EXPLORE_DIFFERENCE_NOTE =
  "Explore shows the average of all land types, so figures here differ.";

export const STRETCH_EXPLANATION =
  "Stretch: the typical total is over budget, but at least a quarter of parcels there come within it.";

export function formatBudgetDisclaimer(landType) {
  const lt = String(landType || "selected").toLowerCase();
  return `Typical figures are the median of synthetic ${lt} parcels in each locality, all plot sizes. They are not listings and no plot is known to be for sale.`;
}

/**
 * Format rupee budget input into a plain lakh / crore reading.
 */
export function formatLakhCroreReading(value) {
  const num = Number(value);
  if (String(value ?? "").trim() === "" || !Number.isFinite(num) || num <= 0) {
    return "";
  }
  if (num >= 10_000_000) {
    return `₹${(num / 10_000_000).toFixed(2).replace(/\.00$/, "")} crore`;
  }
  if (num >= 100_000) {
    return `₹${(num / 100_000).toFixed(2).replace(/\.00$/, "")} lakh`;
  }
  return formatInr(Math.round(num));
}

export function validateBudgetForm(form) {
  const errors = {};
  const budget = Number(form?.budgetInr);
  if (String(form?.budgetInr ?? "").trim() === "" || !Number.isFinite(budget) || budget <= 0) {
    errors.budgetInr = "Enter a positive budget in rupees.";
  }
  const area = Number(form?.areaSqft);
  if (String(form?.areaSqft ?? "").trim() === "" || !Number.isFinite(area) || area <= 0) {
    errors.areaSqft = "Enter a positive area in sq ft.";
  }
  if (!form?.landType) {
    errors.landType = "Choose a land type.";
  }
  return errors;
}

export function buildBudgetPayload(form) {
  return {
    budget_inr: Number(form.budgetInr),
    area_sqft: Number(form.areaSqft),
    land_type: String(form.landType),
  };
}

function adaptRow(row) {
  const insufficient = row.status === "insufficient_data";
  return {
    localityId: row.locality_id,
    localityName: row.locality_name,
    zoneType: row.zone_type || "",
    parcelCount: Number(row.parcel_count) || 0,
    status: row.status,
    statusLabel: STATUS_LABELS[row.status] || row.status,
    medianPerSqftText: insufficient || row.median_per_sqft == null ? "—" : `${formatInr(row.median_per_sqft)} / sq ft`,
    medianTotalText: insufficient || row.median_total_cost == null ? "—" : formatInr(row.median_total_cost),
    rangeText:
      insufficient || row.p25_total_cost == null || row.p75_total_cost == null
        ? "—"
        : `${formatInr(row.p25_total_cost)} – ${formatInr(row.p75_total_cost)}`,
    medianTotalRaw: row.median_total_cost,
    guidelineMissing: Boolean(row.guideline_missing),
    guidelineNote: row.guideline_missing ? "No guideline value on file" : "",
  };
}

export function adaptBudgetFinderResponse(raw) {
  if (!raw || typeof raw !== "object") return null;
  const origin = resolveSafeOrigin(raw);
  const rows = Array.isArray(raw.localities) ? raw.localities.map(adaptRow) : [];

  const groups = ["within", "stretch", "over", "insufficient_data"].map((status) => {
    const items = rows.filter((r) => r.status === status);
    return {
      status,
      label: STATUS_LABELS[status],
      explanation: status === "stretch" ? STRETCH_EXPLANATION : null,
      count: items.length,
      items,
    };
  });

  const nothingAffordable =
    groups[0].count === 0 && groups[1].count === 0;

  const cheapestPriced = rows
    .filter((r) => r.medianTotalRaw != null && Number.isFinite(Number(r.medianTotalRaw)))
    .sort((a, b) => Number(a.medianTotalRaw) - Number(b.medianTotalRaw))[0] || null;

  const ratesNote = !raw.charges_configured
    ? "Stamp duty and registration rates are not configured; totals show parcel price only."
    : raw.rates_verified
    ? `Duty and registration rates verified as of ${raw.rates_as_of || "current config"}.`
    : `Duty and registration rates are not yet confirmed against the TNREGINET fee table${
        raw.rates_as_of ? ` (config date: ${raw.rates_as_of})` : ""
      }.`;

  return {
    origin,
    disclaimerText: formatBudgetDisclaimer(raw.land_type),
    exploreNoteText: EXPLORE_DIFFERENCE_NOTE,
    ratesNote,
    chargesConfigured: Boolean(raw.charges_configured),
    ratesVerified: Boolean(raw.rates_verified),
    groups,
    nothingAffordable,
    nothingAffordableText: nothingAffordable
      ? cheapestPriced
        ? `No locality fits within or near this budget. Lowest typical total is ${cheapestPriced.localityName} at ${cheapestPriced.medianTotalText}.`
        : "No locality has enough parcel data to compare against this budget."
      : null,
  };
}
