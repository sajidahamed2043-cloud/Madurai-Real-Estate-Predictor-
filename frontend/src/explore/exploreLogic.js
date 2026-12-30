/**
 * Pure filtering, sorting, price-band, coordinate, and provenance label helpers
 * for the Phase 5 Explore screen. No React/JSX — unit-tested directly with `node --test`.
 */

/**
 * 4-step forest-to-terracotta palette tokens (CSS variables from tokens.css).
 */
export const PRICE_BAND_STYLES = Object.freeze([
  { id: 0, color: "#1F6F54", label: "Lowest band" },
  { id: 1, color: "#4D8B68", label: "Lower-mid band" },
  { id: 2, color: "#C98A3A", label: "Upper-mid band" },
  { id: 3, color: "#C4622D", label: "Highest band" },
]);

/**
 * Compute 4 equal-interval rounded rupee thresholds strictly from returned locality prices.
 * Returns empty array if no numeric prices exist.
 */
export function computePriceBands(localities = []) {
  const prices = (Array.isArray(localities) ? localities : [])
    .map((l) => Number(l?.avg_price_per_sqft))
    .filter((v) => Number.isFinite(v) && v > 0);

  if (prices.length === 0) {
    return [];
  }

  const rawMin = Math.min(...prices);
  const rawMax = Math.max(...prices);
  const min = Math.floor(rawMin / 100) * 100;
  const max = Math.ceil(rawMax / 100) * 100;
  const span = Math.max(max - min, 400);
  const step = Math.ceil(span / 4 / 100) * 100;

  return PRICE_BAND_STYLES.map((style, idx) => {
    const low = min + idx * step;
    const high = idx === 3 ? Math.max(max, low + step) : min + (idx + 1) * step;
    return {
      id: style.id,
      color: style.color,
      min: low,
      max: high,
    };
  });
}

/**
 * Assign a locality price to one of the 4 bands (`0..3`), or `null` if price is missing.
 */
export function getPriceBand(price, bands = []) {
  const num = Number(price);
  if (!Number.isFinite(num) || num <= 0 || !Array.isArray(bands) || bands.length === 0) {
    return null;
  }
  for (let i = 0; i < bands.length; i += 1) {
    const b = bands[i];
    const isLast = i === bands.length - 1;
    if (isLast ? num >= b.min : num >= b.min && num < b.max) {
      return b;
    }
  }
  return bands[0];
}

/**
 * Check whether a locality record has finite numeric map coordinates.
 */
export function hasValidCoords(loc) {
  if (!loc) return false;
  const lat = loc.latitude;
  const lng = loc.longitude;
  if (lat === null || lat === undefined || lat === "" || lng === null || lng === undefined || lng === "") {
    return false;
  }
  return Number.isFinite(Number(lat)) && Number.isFinite(Number(lng));
}

/**
 * Partition localities into mappable (`withCoords`) and unmappable (`withoutCoords`).
 */
export function partitionLocalitiesByCoords(localities = []) {
  const withCoords = [];
  const withoutCoords = [];
  for (const loc of Array.isArray(localities) ? localities : []) {
    if (hasValidCoords(loc)) {
      withCoords.push(loc);
    } else {
      withoutCoords.push(loc);
    }
  }
  return { withCoords, withoutCoords };
}

/**
 * Filter localities by name search and optional price band id (`"all"` or `0..3`),
 * and sort by `"name_asc" | "price_desc" | "price_asc"`.
 */
export function filterAndSortLocalities(
  localities = [],
  { query = "", bandId = "all", sortBy = "price_desc", bands = [] } = {}
) {
  const q = String(query || "").trim().toLowerCase();
  const filterBand = bandId !== "all" && bandId !== "" && bandId != null ? Number(bandId) : null;

  const filtered = (Array.isArray(localities) ? localities : []).filter((loc) => {
    if (q && !String(loc?.locality_name || "").toLowerCase().includes(q)) {
      return false;
    }
    if (filterBand !== null) {
      const assigned = getPriceBand(loc?.avg_price_per_sqft, bands);
      if (!assigned || assigned.id !== filterBand) {
        return false;
      }
    }
    return true;
  });

  const sorted = [...filtered];
  if (sortBy === "name_asc") {
    sorted.sort((a, b) =>
      String(a?.locality_name || "").localeCompare(String(b?.locality_name || ""))
    );
  } else if (sortBy === "price_asc") {
    sorted.sort((a, b) => Number(a?.avg_price_per_sqft || 0) - Number(b?.avg_price_per_sqft || 0));
  } else {
    sorted.sort((a, b) => Number(b?.avg_price_per_sqft || 0) - Number(a?.avg_price_per_sqft || 0));
  }
  return sorted;
}

/**
 * Extract safe hostname from a URL string for honest unconfirmed source labels.
 */
export function extractSourceHost(url) {
  if (!url || typeof url !== "string") return "";
  try {
    return new URL(url).hostname.replace(/^www\./i, "");
  } catch {
    return "";
  }
}

/**
 * Honest project source-link label rule:
 * - missing provenance -> "Source not recorded"
 * - official true AND verified true -> "Official source"
 * - official true AND verified false -> "Source: <host> — official site, not yet confirmed"
 * - official false AND verified true -> "Source: <host> — news report, not an official source"
 * - official false AND verified false -> "Source: <host> — not yet confirmed"
 */
export function formatProjectSourceLabel(project) {
  const prov = project?.provenance || null;
  if (!prov || typeof prov !== "object") {
    return "Source not recorded";
  }
  const isOfficial = prov.source_is_official === true;
  const isVerified = prov.verified === true;
  if (isOfficial && isVerified && prov.origin === "unverified") {
    return "Submitted source link (not independently verified)";
  }
  if (isOfficial && isVerified) {
    return "Official source";
  }
  const url = prov.source_url || project?.source_url || "";
  const host = extractSourceHost(url);
  const prefix = host ? `Source: ${host}` : "Source";
  if (isOfficial && !isVerified) {
    return `${prefix} — official site, not yet confirmed`;
  }
  if (!isOfficial && isVerified) {
    return `${prefix} — news report, not an official source`;
  }
  return `${prefix} — not yet confirmed`;
}

/**
 * Plain-text human-readable project status (never relies on colour alone).
 */
export function formatProjectStatusText(status) {
  const s = String(status || "unknown").trim().toLowerCase();
  const map = {
    on_hold: "On hold",
    proposed: "Proposed",
    announced: "Announced",
    approved: "Approved",
    tendered: "Tendered",
    under_construction: "Under construction",
    completed: "Completed",
    cancelled: "Cancelled",
  };
  return map[s] || s.replace(/_/g, " ");
}

/**
 * Resolve safe locality origin string from provenance (missing -> "unverified", never "real").
 */
export function resolveSafeOrigin(item) {
  const origin = item?.provenance?.origin;
  if (origin === "synthetic" || origin === "real" || origin === "mixed" || origin === "user_input") {
    return origin;
  }
  return "unverified";
}
