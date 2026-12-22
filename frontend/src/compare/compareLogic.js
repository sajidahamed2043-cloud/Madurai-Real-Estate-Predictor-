/**
 * Pure payload, validation, reconciliation, template, and wording-guard helpers
 * for the Phase 6 Compare screen. No React/JSX — unit-tested directly with `node --test`.
 */

import { formatInr, roundHalfUpRupee } from "../valuate/formatters.js";
import { resolveSafeOrigin } from "../explore/exploreLogic.js";

export const COMPARE_LAND_TYPES = Object.freeze([
  "residential",
  "commercial",
  "agricultural",
]);

export const FORBIDDEN_PREDICTIVE_WORDS = Object.freeze([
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

export const INITIAL_PLOT_FORM = Object.freeze({
  localityId: "",
  landType: "",
  areaSqft: "",
  roadWidthFt: "",
  askingPrice: "",
});

export const SAMPLE_PLOT_A = Object.freeze({
  localityId: "1",
  landType: "residential",
  areaSqft: "1500",
  roadWidthFt: "30",
  askingPrice: "",
});

export const SAMPLE_PLOT_B = Object.freeze({
  localityId: "6",
  landType: "residential",
  areaSqft: "1500",
  roadWidthFt: "30",
  askingPrice: "",
});

function validateOnePlot(plot, prefix) {
  const errors = {};
  if (!plot?.localityId) {
    errors[`${prefix}.localityId`] = "Choose a locality.";
  }
  if (!plot?.landType) {
    errors[`${prefix}.landType`] = "Choose a land type.";
  }
  const area = Number(plot?.areaSqft);
  if (String(plot?.areaSqft ?? "").trim() === "" || !Number.isFinite(area) || area <= 0) {
    errors[`${prefix}.areaSqft`] = "Enter a positive area in sq ft.";
  }
  if (String(plot?.roadWidthFt ?? "").trim() !== "") {
    const rw = Number(plot.roadWidthFt);
    if (!Number.isFinite(rw) || rw <= 0) {
      errors[`${prefix}.roadWidthFt`] = "Road width must be positive.";
    }
  }
  if (String(plot?.askingPrice ?? "").trim() !== "") {
    const ask = Number(plot.askingPrice);
    if (!Number.isFinite(ask) || ask <= 0) {
      errors[`${prefix}.askingPrice`] = "Asking price must be positive.";
    }
  }
  return errors;
}

export function validateCompareForm(plotA, plotB) {
  return {
    ...validateOnePlot(plotA, "a"),
    ...validateOnePlot(plotB, "b"),
  };
}

function buildOnePlotPayload(plot) {
  const payload = {
    locality_id: parseInt(plot.localityId, 10),
    land_type: String(plot.landType),
    area_sqft: Number(plot.areaSqft),
  };
  if (String(plot.roadWidthFt ?? "").trim() !== "") {
    payload.road_width_ft = Number(plot.roadWidthFt);
  }
  if (String(plot.askingPrice ?? "").trim() !== "") {
    payload.asking_price_per_sqft = Number(plot.askingPrice);
  }
  return payload;
}

export function buildComparePayload(plotA, plotB) {
  return {
    plot_a: buildOnePlotPayload(plotA),
    plot_b: buildOnePlotPayload(plotB),
  };
}

/**
 * Reconcile a plot's per-sqft estimate and total using half-up whole-rupee rounding:
 * `total = roundHalfUpRupee(predicted_price_per_sqft) * area_sqft`.
 */
export function reconcilePlotTotals(plot) {
  const rateRaw = Number(plot?.predicted_price_per_sqft);
  const area = Number(plot?.area_sqft);
  const rateRounded = Number.isFinite(rateRaw) ? roundHalfUpRupee(rateRaw) : null;
  const totalReconciled =
    rateRounded !== null && Number.isFinite(area) && area > 0
      ? roundHalfUpRupee(rateRounded * area)
      : null;
  return { rateRounded, totalReconciled };
}

function adaptOnePlotResult(plot) {
  if (!plot) return null;
  const { rateRounded, totalReconciled } = reconcilePlotTotals(plot);
  const hasBand80 = plot.interval_80_low != null && plot.interval_80_high != null;
  const hasBand90 = plot.interval_90_low != null && plot.interval_90_high != null;
  const gv = plot.guideline || null;
  const gvAvailable = Boolean(gv && gv.available && gv.median != null);
  return {
    localityName: plot.locality_name || "Selected locality",
    landType: plot.land_type || "",
    areaSqft: Number(plot.area_sqft) || 0,
    roadWidthFt: plot.road_width_ft != null ? Number(plot.road_width_ft) : null,
    rateRounded,
    totalReconciled,
    rateText: rateRounded !== null ? `${formatInr(rateRounded)} / sq ft` : "Unavailable",
    totalText: totalReconciled !== null ? formatInr(totalReconciled) : "Unavailable",
    band80Text: hasBand80
      ? `${formatInr(roundHalfUpRupee(plot.interval_80_low))} – ${formatInr(roundHalfUpRupee(plot.interval_80_high))} / sq ft`
      : null,
    band90Text: hasBand90
      ? `${formatInr(roundHalfUpRupee(plot.interval_90_low))} – ${formatInr(roundHalfUpRupee(plot.interval_90_high))} / sq ft`
      : null,
    askingPrice: plot.asking_price_per_sqft != null ? Number(plot.asking_price_per_sqft) : null,
    guidelineAvailable: gvAvailable,
    guidelineText: gvAvailable
      ? `${formatInr(gv.median)} / sq ft`
      : "No guideline value on file",
    guideline: gv,
    raw: plot,
  };
}

/**
 * Deterministic "what differs" sentences strictly over returned fields (no forecasts).
 */
export function buildWhatDiffersList(plotA, plotB) {
  if (!plotA || !plotB) return [];
  const lines = [];

  if (plotA.rateRounded !== null && plotB.rateRounded !== null) {
    const diff = plotA.rateRounded - plotB.rateRounded;
    if (diff === 0) {
      lines.push("Both plots have the same rounded per-sq-ft estimate.");
    } else {
      const higher = diff > 0 ? "Plot A" : "Plot B";
      const lower = diff > 0 ? "Plot B" : "Plot A";
      lines.push(
        `${higher} is ${formatInr(Math.abs(diff))} / sq ft higher than ${lower}.`
      );
    }
  }

  if (plotA.totalReconciled !== null && plotB.totalReconciled !== null) {
    const tDiff = plotA.totalReconciled - plotB.totalReconciled;
    if (tDiff === 0) {
      lines.push("Both plots have the same reconciled total estimate.");
    } else {
      const higher = tDiff > 0 ? "Plot A" : "Plot B";
      const lower = tDiff > 0 ? "Plot B" : "Plot A";
      lines.push(
        `${higher} total is ${formatInr(Math.abs(tDiff))} above ${lower} (rounded per-sq-ft x area).`
      );
    }
  }

  if (plotA.areaSqft !== plotB.areaSqft) {
    lines.push(
      `Plot area differs: ${plotA.areaSqft.toLocaleString("en-IN")} sq ft vs ${plotB.areaSqft.toLocaleString("en-IN")} sq ft.`
    );
  }
  if (plotA.roadWidthFt !== null && plotB.roadWidthFt !== null && plotA.roadWidthFt !== plotB.roadWidthFt) {
    lines.push(
      `Road width differs: ${plotA.roadWidthFt} ft vs ${plotB.roadWidthFt} ft.`
    );
  }
  if (plotA.landType !== plotB.landType) {
    lines.push(`Land type differs: ${plotA.landType} vs ${plotB.landType}.`);
  }
  if (plotA.localityName !== plotB.localityName) {
    lines.push(`Locality differs: ${plotA.localityName} vs ${plotB.localityName}.`);
  }
  return lines;
}

export function adaptCompareResponse(raw) {
  if (!raw || typeof raw !== "object") return null;
  const plotA = adaptOnePlotResult(raw.plot_a);
  const plotB = adaptOnePlotResult(raw.plot_b);
  const drivers = Array.isArray(raw.comparison?.top_drivers)
    ? raw.comparison.top_drivers
    : Array.isArray(raw.comparison?.drivers)
    ? raw.comparison.drivers
    : [];
  const origin = resolveSafeOrigin(raw);

  const driverLines = drivers.map((d) => {
    const delta =
      d.delta_inr_per_sqft != null
        ? roundHalfUpRupee(d.delta_inr_per_sqft)
        : d.delta_per_sqft != null
        ? roundHalfUpRupee(d.delta_per_sqft)
        : 0;
    const dir = d.direction === "higher_for_b" ? "higher for Plot B" : "higher for Plot A";
    const sentence =
      d.explanation || `${formatInr(Math.abs(delta))} / sq ft (${dir})`;
    return {
      group: d.group_id || d.label,
      label: d.label || d.group_id || "Input group",
      deltaPerSqft: delta,
      sentence,
    };
  });

  return {
    plotA,
    plotB,
    origin,
    whatDiffers: buildWhatDiffersList(plotA, plotB),
    drivers: driverLines,
    summaryNote:
      "Estimates describe the model trained on synthetic data. Totals use per-sq-ft rounded half up to the nearest ₹1 multiplied by plot area.",
  };
}
