/**
 * Pure projection, height-scaling, colour-band, and fallback helpers for the Phase 12
 * 3D price columns view in Explore. No Three.js or React imports — unit-tested directly.
 */

import { getPriceBand } from "./exploreLogic.js";

export const EARTH_METERS_PER_DEG_LAT = 111320.0;
export const DEFAULT_MAX_COLUMN_HEIGHT = 5.5;
export const DEFAULT_COLUMN_HALF_WIDTH = 0.22; // 0.44 km wide < 0.676 km closest Madurai pair
export const DEFAULT_FALLBACK_COLOR = "#6B6358";

export const PRICE_3D_LEGEND_TEXT =
  "Height = average price per sq ft of synthetic training parcels, all land types. Positions are approximate centres.";

export const PRICE_3D_FALLBACK_MESSAGES = Object.freeze({
  no_webgl:
    "3D view is unavailable because WebGL is not supported on this browser or device. Showing the 2D map instead.",
  chunk_failed:
    "Could not load the 3D view module. Showing the 2D map instead.",
  context_lost:
    "The 3D graphics context was lost. Showing the 2D map instead.",
});

/**
 * Project locality centroids (latitude, longitude) onto a flat local plane in kilometres
 * centered at the mean centroid, correcting east-west distance by cos(meanLat).
 * Coordinate convention: +X = East, -Z = North, +Y = Up (price height).
 */
export function projectCentroidsToPlane(localities = []) {
  const valid = (Array.isArray(localities) ? localities : []).filter(
    (l) =>
      l != null &&
      l.latitude != null &&
      l.longitude != null &&
      Number.isFinite(Number(l.latitude)) &&
      Number.isFinite(Number(l.longitude))
  );
  if (valid.length === 0) {
    return {
      centerLat: 0,
      centerLon: 0,
      points: [],
      spanXKm: 0,
      spanZKm: 0,
      minDistanceKm: null,
    };
  }

  const centerLat = valid.reduce((s, l) => s + Number(l.latitude), 0) / valid.length;
  const centerLon = valid.reduce((s, l) => s + Number(l.longitude), 0) / valid.length;
  const latRad = (centerLat * Math.PI) / 180;
  const kmPerDegLat = EARTH_METERS_PER_DEG_LAT / 1000;
  const kmPerDegLon = (EARTH_METERS_PER_DEG_LAT * Math.cos(latRad)) / 1000;

  const points = valid.map((loc) => {
    const x = (Number(loc.longitude) - centerLon) * kmPerDegLon; // +X East
    const z = -(Number(loc.latitude) - centerLat) * kmPerDegLat; // -Z North
    return { locality: loc, x, z };
  });

  const xs = points.map((p) => p.x);
  const zs = points.map((p) => p.z);
  const spanXKm = Math.max(...xs) - Math.min(...xs);
  const spanZKm = Math.max(...zs) - Math.min(...zs);

  let minDistanceKm = null;
  for (let i = 0; i < points.length; i += 1) {
    for (let j = i + 1; j < points.length; j += 1) {
      const dx = points[i].x - points[j].x;
      const dz = points[i].z - points[j].z;
      const d = Math.hypot(dx, dz);
      if (minDistanceKm === null || d < minDistanceKm) {
        minDistanceKm = d;
      }
    }
  }

  return { centerLat, centerLon, points, spanXKm, spanZKm, minDistanceKm };
}

/**
 * Column height strictly proportional to price starting from ZERO (no truncated axis).
 */
export function computeColumnHeight(price, maxPrice, maxHeight = DEFAULT_MAX_COLUMN_HEIGHT) {
  const p = Number(price);
  const m = Number(maxPrice);
  if (!Number.isFinite(p) || p <= 0 || !Number.isFinite(m) || m <= 0) {
    return 0;
  }
  return (p / m) * maxHeight;
}

/**
 * Build pure column descriptors for Three.js rendering using shared price bands.
 */
export function buildColumnSpecs(
  localities = [],
  bands = [],
  { maxHeight = DEFAULT_MAX_COLUMN_HEIGHT, halfWidth = DEFAULT_COLUMN_HALF_WIDTH } = {}
) {
  const projected = projectCentroidsToPlane(localities);
  const prices = projected.points
    .map((p) => Number(p.locality?.avg_price_per_sqft))
    .filter((v) => Number.isFinite(v) && v > 0);
  const maxPrice = prices.length > 0 ? Math.max(...prices) : 0;

  const columns = projected.points.map(({ locality, x, z }) => {
    const price = Number(locality?.avg_price_per_sqft);
    const band = getPriceBand(price, bands);
    const height = computeColumnHeight(price, maxPrice, maxHeight);
    return {
      localityId: locality.locality_id,
      name: locality.locality_name,
      price: Number.isFinite(price) && price > 0 ? price : 0,
      zoneType: locality.zone_type || "",
      x,
      z,
      height,
      halfWidth,
      color: band ? band.color : DEFAULT_FALLBACK_COLOR,
      bandId: band ? band.id : null,
      locality,
    };
  });

  // Ensure footprint width never overlaps closest centroids (leave >= 15% gap)
  const safeHalfWidth =
    projected.minDistanceKm != null && projected.minDistanceKm > 0
      ? Math.min(halfWidth, projected.minDistanceKm * 0.42)
      : halfWidth;

  return {
    columns: columns.map((c) => ({ ...c, halfWidth: safeHalfWidth })),
    maxPrice,
    spanXKm: projected.spanXKm,
    spanZKm: projected.spanZKm,
    minDistanceKm: projected.minDistanceKm,
    columnWidthKm: safeHalfWidth * 2,
  };
}

/**
 * Pick a clean rounded scale-bar length in kilometres for the ground plane.
 */
export function computeScaleBarKm(spanKm) {
  const s = Number(spanKm);
  if (!Number.isFinite(s) || s <= 0) return 1;
  const target = s / 5;
  for (const step of [0.5, 1, 2, 5, 10]) {
    if (step >= target) return step;
  }
  return 10;
}

/**
 * Detect WebGL availability without throwing. Returns `{ ok, message }`.
 */
export function checkWebGLSupport(doc = typeof document !== "undefined" ? document : null) {
  if (!doc || typeof doc.createElement !== "function") {
    return { ok: false, message: PRICE_3D_FALLBACK_MESSAGES.no_webgl };
  }
  try {
    const canvas = doc.createElement("canvas");
    const gl =
      canvas.getContext("webgl2") ||
      canvas.getContext("webgl") ||
      canvas.getContext("experimental-webgl");
    if (!gl) {
      return { ok: false, message: PRICE_3D_FALLBACK_MESSAGES.no_webgl };
    }
    return { ok: true, message: "" };
  } catch {
    return { ok: false, message: PRICE_3D_FALLBACK_MESSAGES.no_webgl };
  }
}

/**
 * Axis-aligned 2D bounding box overlap check with optional padding.
 */
export function rectsOverlap(a, b, padding = 4) {
  return !(
    a.right + padding < b.left ||
    b.right + padding < a.left ||
    a.bottom + padding < b.top ||
    b.bottom + padding < a.top
  );
}

/**
 * Select non-overlapping column labels for screen space.
 * Priority: selected (always kept, shows price), then hovered (shows price), then tallest.
 * Each input item: `{ id, name, price, height, screenX, screenY, inView, isSelected, isHovered }`.
 */
export function selectVisibleLabels(items = [], { viewportWidth = 800, viewportHeight = 420, padding = 4 } = {}) {
  const candidates = (Array.isArray(items) ? items : []).filter(
    (it) =>
      it &&
      it.inView !== false &&
      Number.isFinite(Number(it.screenX)) &&
      Number.isFinite(Number(it.screenY))
  );

  // Strict priority sort: selected > hovered > tallest (height desc) > name asc
  const ranked = [...candidates].sort((a, b) => {
    const prioA = a.isSelected ? 0 : a.isHovered ? 1 : 2;
    const prioB = b.isSelected ? 0 : b.isHovered ? 1 : 2;
    if (prioA !== prioB) return prioA - prioB;
    const hDiff = Number(b.height || 0) - Number(a.height || 0);
    if (Math.abs(hDiff) > 1e-6) return hDiff;
    return String(a.name || "").localeCompare(String(b.name || ""));
  });

  const placed = [];
  const kept = [];

  for (const item of ranked) {
    const showPrice = Boolean(item.isSelected || item.isHovered);
    const labelLen = String(item.name || "").length;
    const boxWidth = Math.min(Math.max(0, viewportWidth - 8), Math.max(54, labelLen * 8 + 16, showPrice ? 115 : 0));
    const boxHeight = showPrice ? 34 : 20;

    const left = Math.min(Math.max(item.screenX - boxWidth / 2, 4), Math.max(4, viewportWidth - boxWidth - 4));
    const top = Math.min(Math.max(item.screenY - boxHeight - 6, 4), Math.max(4, viewportHeight - boxHeight - 4));
    const rect = {
      left,
      top,
      right: left + boxWidth,
      bottom: top + boxHeight,
    };

    // Selected label is always shown regardless of overlap
    if (!item.isSelected && placed.some((r) => rectsOverlap(rect, r, padding))) {
      continue;
    }
    placed.push(rect);
    kept.push({
      ...item,
      showPrice,
      left,
      top,
      width: boxWidth,
      heightPx: boxHeight,
    });
  }

  return kept;
}

