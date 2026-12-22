/**
 * Pure templates, formatting, and wording-guard helpers for the Phase 5b
 * Locality Brief tab. No React/JSX — unit-tested directly with `node --test`.
 */

import { formatProjectSourceLabel, formatProjectStatusText, resolveSafeOrigin } from "./exploreLogic.js";

export const BRIEF_INTRO_DRIVERS =
  "These inputs move the model's estimate for typical parcels here. This describes the model, not the market.";

export const BRIEF_TREND_FALLBACK_REASON =
  "No dated price history in the data, so no trend is shown.";

export const BRIEF_EMPTY_PROJECTS_TEXT =
  "No linked infrastructure projects on file for this locality.";

export const BRIEF_MISSING_GUIDELINE_TEXT =
  "No guideline value on file for this locality";

export const BRIEF_LANDMARK_DISCLAIMER =
  "Reference landmark, not verified against a real place.";

export const BRIEF_INFRA_NOTE =
  "Linked projects are shown as evidence. They are not claimed to change the price.";

export const BRIEF_INFRA_DRIVER_CAPTION_SYNTHETIC =
  "Reflects the model's infrastructure-proximity inputs in synthetic data. It is not evidence that any project changes prices.";

export const BRIEF_INFRA_DRIVER_CAPTION_DEFAULT =
  "Reflects the model's infrastructure-proximity inputs. It is not evidence that any project changes prices.";

export function getInfraDriverCaption(trainingDataOrigin) {
  return trainingDataOrigin === "synthetic"
    ? BRIEF_INFRA_DRIVER_CAPTION_SYNTHETIC
    : BRIEF_INFRA_DRIVER_CAPTION_DEFAULT;
}

/**
 * Forbidden predictive/promotional words scanned by the unit-test wording guard.
 * None may appear in rendered brief template output outside the fixed trend-unavailable sentence.
 */
export const FORBIDDEN_BRIEF_WORDS = Object.freeze([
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
]);

/**
 * Format integer rank ordinal: 1 -> "1st", 2 -> "2nd", 3 -> "3rd", 11 -> "11th", 21 -> "21st".
 */
export function formatOrdinal(n) {
  const num = Math.trunc(Number(n));
  if (!Number.isFinite(num) || num <= 0) return String(n ?? "");
  const mod100 = num % 100;
  if (mod100 >= 11 && mod100 <= 13) return `${num}th`;
  switch (num % 10) {
    case 1:
      return `${num}st`;
    case 2:
      return `${num}nd`;
    case 3:
      return `${num}rd`;
    default:
      return `${num}th`;
  }
}

export function formatRankSentence(rank) {
  if (!rank || !Number.isFinite(Number(rank.position)) || !Number.isFinite(Number(rank.of))) {
    return "Rank unavailable";
  }
  return `${formatOrdinal(rank.position)} of ${Number(rank.of)} localities`;
}

export function formatVsMedianSentence(pct) {
  const num = Number(pct);
  if (!Number.isFinite(num)) return "Comparison to city median unavailable";
  const rounded = Math.round(Math.abs(num) * 10) / 10;
  if (rounded === 0) return "Equal to the city median";
  return num > 0
    ? `${rounded.toFixed(1)}% above the city median`
    : `${rounded.toFixed(1)}% below the city median`;
}

export function formatInrWhole(value) {
  const num = Math.round(Number(value));
  if (!Number.isFinite(num)) return "Unavailable";
  return `₹${Math.abs(num).toLocaleString("en-IN")}`;
}

export function formatSignedContribution(value) {
  const num = Math.round(Number(value));
  if (!Number.isFinite(num)) return "₹0";
  if (num > 0) return `+₹${num.toLocaleString("en-IN")}`;
  if (num < 0) return `-₹${Math.abs(num).toLocaleString("en-IN")}`;
  return "₹0";
}

export function formatDriverSentence(item) {
  if (!item) return "";
  const label = item.label || item.group || "Input group";
  const signed = formatSignedContribution(item.mean_contribution_per_sqft);
  if (item.direction === "neutral") {
    return `${label}: near neutral (${signed} / sq ft)`;
  }
  if (item.direction === "raises") {
    return `${label}: lifts model estimate by ${signed} / sq ft`;
  }
  return `${label}: lowers model estimate by ${signed} / sq ft`;
}

/**
 * Compute horizontal bar percentage (0..100) relative to the largest absolute driver contribution.
 */
export function scaleBriefDriverBars(items = []) {
  const list = Array.isArray(items) ? items : [];
  const maxAbs = list.reduce(
    (acc, item) => Math.max(acc, Math.abs(Number(item?.mean_contribution_per_sqft) || 0)),
    0
  );
  return list.map((item) => {
    const raw = Number(item?.mean_contribution_per_sqft) || 0;
    const widthPct = maxAbs > 0 ? Math.max(2, Math.round((Math.abs(raw) / maxAbs) * 100)) : 0;
    return {
      ...item,
      signedText: formatSignedContribution(raw),
      sentence: formatDriverSentence(item),
      widthPct,
    };
  });
}

const LANDMARK_CATEGORY_LABELS = {
  main_road: "Main road",
  bus_stand: "Bus stand",
  railway: "Railway station",
  hospital: "Hospital",
  school: "School",
  commercial_hub: "Commercial hub",
  city_centre: "City centre",
};

export function formatLandmarkCategory(cat) {
  return LANDMARK_CATEGORY_LABELS[cat] || String(cat || "").replace(/_/g, " ");
}

/**
 * Adapt raw API response into safe template view-model strings (handles missing/partial provenance).
 */
export function adaptLocalityBrief(raw) {
  if (!raw || typeof raw !== "object") return null;

  const price = raw.price || {};
  const drivers = raw.drivers || {};
  const infra = raw.infrastructure || {};
  const guideline = raw.guideline || {};
  const trend = raw.trend || {};
  const rawProjects = Array.isArray(infra.projects) ? infra.projects : [];
  const rawLandmarks = Array.isArray(raw.landmarks) ? raw.landmarks : [];
  const rawGaps = Array.isArray(raw.data_gaps) ? raw.data_gaps : [];

  const priceOrigin = resolveSafeOrigin(price);
  const driversOrigin = resolveSafeOrigin(drivers);

  const projects = rawProjects.map((p) => ({
    id: p.id || p.name,
    name: p.name || "Untitled project",
    statusText: formatProjectStatusText(p.status),
    status: p.status || "unknown",
    announcedDate: p.announced_date || p.provenance?.as_of || null,
    sourceUrl: p.provenance?.source_url || null,
    sourceLabel: formatProjectSourceLabel(p),
    verified: Boolean(p.provenance?.verified),
    provenance: p.provenance || null,
  }));

  const guidelineText =
    guideline.available && guideline.value_per_sqft != null
      ? `₹${Number(guideline.value_per_sqft).toLocaleString("en-IN", {
          maximumFractionDigits: 2,
          minimumFractionDigits: 2,
        })} / sq ft`
      : guideline.note || BRIEF_MISSING_GUIDELINE_TEXT;

  const trendReason =
    trend.available === false
      ? trend.reason || BRIEF_TREND_FALLBACK_REASON
      : BRIEF_TREND_FALLBACK_REASON;

  return {
    localityName: raw.locality?.name || "Selected locality",
    pricePerSqftText:
      price.per_sqft != null ? `${formatInrWhole(price.per_sqft)} / sq ft` : "Unavailable",
    priceBasisText: price.basis || "Average of model training parcels",
    parcelCountText:
      price.parcel_count != null
        ? `${Number(price.parcel_count).toLocaleString("en-IN")} training parcels`
        : "Parcel count unavailable",
    rankText: formatRankSentence(price.rank),
    vsMedianText: formatVsMedianSentence(price.vs_city_median_pct),
    priceOrigin,
    driversMethodText:
      drivers.method ||
      "Mean model contribution over a sample of up to 100 parcels in this locality; the model has no locality input",
    driversBaseText:
      drivers.base_value_per_sqft != null
        ? `${formatInrWhole(drivers.base_value_per_sqft)} / sq ft`
        : "Unavailable",
    driversSampleText:
      drivers.sample_size != null
        ? `Sample: ${Number(drivers.sample_size).toLocaleString("en-IN")} parcels`
        : "",
    driversOrigin,
    driversIntroText: BRIEF_INTRO_DRIVERS,
    driverItems: scaleBriefDriverBars(drivers.items || []).map((item) => ({
      ...item,
      caption:
        item.group === "infrastructure_projects"
          ? getInfraDriverCaption(
              drivers.provenance?.training_data_origin ?? driversOrigin
            )
          : null,
    })),
    projects,
    emptyProjectsText: BRIEF_EMPTY_PROJECTS_TEXT,
    infraNoteText: infra.note || BRIEF_INFRA_NOTE,
    guidelineAvailable: Boolean(guideline.available && guideline.value_per_sqft != null),
    guidelineText,
    landmarks: rawLandmarks.map((lm) => ({
      category: lm.category,
      categoryLabel: formatLandmarkCategory(lm.category),
      name: lm.name || "",
      distanceText:
        lm.distance_km != null ? `${Number(lm.distance_km).toFixed(2)} km` : "—",
      disclaimer: lm.disclaimer || BRIEF_LANDMARK_DISCLAIMER,
    })),
    landmarkDisclaimer: BRIEF_LANDMARK_DISCLAIMER,
    dataGaps: rawGaps.map((g) => String(g)),
    trendAvailable: Boolean(trend.available),
    trendReasonText: trendReason,
  };
}
