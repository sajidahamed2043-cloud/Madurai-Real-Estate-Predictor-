/**
 * Pure payload building, adaptation, and SVG geometry helpers for the Sensitivity tab.
 * No React/JSX — unit-tested directly with `node --test`.
 */

export const NON_MONOTONE_NOTE =
  "The model's curve is not smooth here; this reflects the training data, not a market rule.";
export const FLAT_NOTE =
  "The model's estimate barely changes when only this input changes.";
export const OUT_OF_RANGE_NOTE =
  "Your value is outside the range the model was trained on; the highlighted point is not reliable.";

/**
 * Build the exact POST /api/v1/valuation/sensitivity request body from the last submitted
 * fair-price payload (stripping asking_price_per_sqft and tolerance_pct, which Sensitivity
 * schema forbids via extra="forbid").
 */
export function buildSensitivityPayload(baseParcelPayload, vary = "road_width") {
  if (!baseParcelPayload || typeof baseParcelPayload !== "object") {
    return null;
  }
  const safeVary = vary === "area" ? "area" : "road_width";
  const cleaned = { ...baseParcelPayload };
  delete cleaned.asking_price_per_sqft;
  delete cleaned.tolerance_pct;
  cleaned.vary = safeVary;
  return cleaned;
}

/**
 * Adapt raw POST /api/v1/valuation/sensitivity response into the UI view model.
 */
export function adaptSensitivityResponse(response) {
  if (!response || typeof response !== "object") {
    return null;
  }
  const points = Array.isArray(response.points) ? response.points : [];
  const userPoint = response.user_point || null;
  const inRange = userPoint ? Boolean(userPoint.in_range) : true;
  const curveShape = String(response.curve_shape || "monotone_increasing");
  const isNonMonotone = curveShape === "non_monotone";
  const isFlat = curveShape === "flat";
  const isDiscrete = response.grid_kind === "discrete";
  const provenance = response.provenance || null;
  const trainingDataOrigin =
    provenance?.training_data_origin || provenance?.origin || "unverified";

  return {
    vary: response.vary === "area" ? "area" : "road_width",
    unit: String(response.unit || (response.vary === "area" ? "sq ft" : "ft")),
    gridKind: String(response.grid_kind || "discrete"),
    isDiscrete,
    points,
    userPoint,
    inRange,
    outOfRangeNote: inRange ? "" : OUT_OF_RANGE_NOTE,
    trainingRange: response.training_range || null,
    curveShape,
    isNonMonotone,
    nonMonotoneNote: isNonMonotone ? NON_MONOTONE_NOTE : "",
    isFlat,
    flatNote: isFlat ? FLAT_NOTE : "",
    modelVariant: String(response.model_variant || ""),
    notes: Array.isArray(response.notes) ? response.notes : [],
    provenance,
    trainingDataOrigin,
  };
}

/**
 * Compute responsive SVG polyline and marker coordinates with padded Y bounds.
 */
export function computeChartGeometry(
  points = [],
  { width = 680, height = 260, padTop = 24, padRight = 28, padBottom = 42, padLeft = 68 } = {}
) {
  if (!Array.isArray(points) || points.length === 0) {
    return {
      width,
      height,
      innerWidth: 0,
      innerHeight: 0,
      coords: [],
      linePoints: "",
      yTicks: [],
      xMin: 0,
      xMax: 1,
      yMin: 0,
      yMax: 1,
    };
  }

  const innerWidth = Math.max(10, width - padLeft - padRight);
  const innerHeight = Math.max(10, height - padTop - padBottom);

  const xs = points.map((p) => Number(p.x));
  const ys = points.map((p) => Number(p.price_per_sqft));
  const xMin = Math.min(...xs);
  const xMax = Math.max(...xs);
  const rawYMin = Math.min(...ys);
  const rawYMax = Math.max(...ys);

  const ySpan = Math.max(rawYMax - rawYMin, Math.max(rawYMax * 0.08, 100));
  const yPad = ySpan * 0.15;
  const yMin = Math.max(0, Math.floor((rawYMin - yPad) / 50) * 50);
  const yMax = Math.ceil((rawYMax + yPad) / 50) * 50;

  const scaleX = (x) =>
    xMax === xMin ? padLeft + innerWidth / 2 : padLeft + ((x - xMin) / (xMax - xMin)) * innerWidth;
  const scaleY = (y) =>
    yMax === yMin ? padTop + innerHeight / 2 : padTop + innerHeight - ((y - yMin) / (yMax - yMin)) * innerHeight;

  const coords = points.map((pt) => ({
    ...pt,
    cx: scaleX(Number(pt.x)),
    cy: scaleY(Number(pt.price_per_sqft)),
  }));

  const linePoints = coords.map((c) => `${c.cx.toFixed(1)},${c.cy.toFixed(1)}`).join(" ");
  const yTickCount = 4;
  const yTicks = Array.from({ length: yTickCount + 1 }, (_, i) => {
    const val = Math.round(yMin + ((yMax - yMin) * i) / yTickCount);
    return { val, y: scaleY(val) };
  });

  return {
    width,
    height,
    padTop,
    padRight,
    padBottom,
    padLeft,
    innerWidth,
    innerHeight,
    coords,
    linePoints,
    yTicks,
    xMin,
    xMax,
    yMin,
    yMax,
  };
}
