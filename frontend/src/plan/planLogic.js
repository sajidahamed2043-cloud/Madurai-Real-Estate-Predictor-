/**
 * Pure validation, payload-building, and 2D SVG scaling helpers for Phase 13a Plan Envelope.
 * No React/JSX — unit-tested directly with `node --test`.
 */

export const PLAN_DISCLAIMER =
  "Preliminary check, not an approval. Rules change often; confirm with the local planning authority.";

export const PLAN_AMENDMENT_NOTE =
  "Based on the 2019 text. Later amendments are not included.";

export const SAMPLE_PLOT_VALUES = Object.freeze({
  plotWidthFt: "40",
  plotDepthFt: "60",
  roadSide: "south",
  roadWidthFt: "30",
  floors: "2",
  areaType: "other",
  buildingHeightM: "6.5",
  dwellings: "1",
  userFrontSetbackFt: "",
  userRearSetbackFt: "",
  userLeftSetbackFt: "",
  userRightSetbackFt: "",
});

export const EMPTY_PLAN_FORM = Object.freeze({
  plotWidthFt: "",
  plotDepthFt: "",
  roadSide: "south",
  roadWidthFt: "",
  floors: "",
  areaType: "other",
  buildingHeightM: "",
  dwellings: "",
  userFrontSetbackFt: "",
  userRearSetbackFt: "",
  userLeftSetbackFt: "",
  userRightSetbackFt: "",
});

const PLAN_FORM_KEYS = Object.freeze([
  "plotWidthFt",
  "plotDepthFt",
  "roadSide",
  "roadWidthFt",
  "floors",
  "areaType",
  "buildingHeightM",
  "dwellings",
  "userFrontSetbackFt",
  "userRearSetbackFt",
  "userLeftSetbackFt",
  "userRightSetbackFt",
]);

export function planFormSignature(form) {
  return JSON.stringify(PLAN_FORM_KEYS.map((key) => [key, String(form?.[key] ?? "")]));
}

export function validatePlanForm(form) {
  const errors = {};
  const w = Number(form?.plotWidthFt);
  const d = Number(form?.plotDepthFt);
  const rw = Number(form?.roadWidthFt);
  const fl = Number(form?.floors);
  if (!Number.isFinite(w) || w <= 0) errors.plotWidthFt = "Enter a positive plot width in feet.";
  if (!Number.isFinite(d) || d <= 0) errors.plotDepthFt = "Enter a positive plot depth in feet.";
  if (!Number.isFinite(rw) || rw <= 0) errors.roadWidthFt = "Enter a positive road width in feet.";
  if (!Number.isInteger(fl) || fl < 1) errors.floors = "Enter at least 1 floor (whole number).";

  for (const key of ["userFrontSetbackFt", "userRearSetbackFt", "userLeftSetbackFt", "userRightSetbackFt"]) {
    const raw = String(form?.[key] ?? "").trim();
    if (raw !== "") {
      const n = Number(raw);
      if (!Number.isFinite(n) || n < 0) {
        errors[key] = "Setback cannot be negative.";
      }
    }
  }
  return errors;
}

export function buildPlanPayload(form) {
  const payload = {
    plot_width_ft: String(form.plotWidthFt).trim(),
    plot_depth_ft: String(form.plotDepthFt).trim(),
    road_side: String(form.roadSide || "south"),
    road_width_ft: String(form.roadWidthFt).trim(),
    floors: Number(form.floors),
    area_type: String(form.areaType || "other"),
    dwellings: form.dwellings !== "" ? Number(form.dwellings) : 1,
  };
  if (String(form.buildingHeightM ?? "").trim() !== "") {
    payload.building_height_m = String(form.buildingHeightM).trim();
  }
  const map = [
    ["userFrontSetbackFt", "user_front_setback_ft"],
    ["userRearSetbackFt", "user_rear_setback_ft"],
    ["userLeftSetbackFt", "user_left_setback_ft"],
    ["userRightSetbackFt", "user_right_setback_ft"],
  ];
  for (const [uiKey, apiKey] of map) {
    const raw = String(form?.[uiKey] ?? "").trim();
    if (raw !== "") {
      payload[apiKey] = raw;
    }
  }
  return payload;
}

/**
 * Compute scaled 2D SVG geometry for a rectangular plot, road edge, setbacks, and buildable rect.
 */
export function computeEnvelopeSvg(result, { viewWidth = 480, viewHeight = 360, padding = 58 } = {}) {
  if (!result) return null;
  const plotW = Number(result.plot_width_ft);
  const plotD = Number(result.plot_depth_ft);
  if (!Number.isFinite(plotW) || plotW <= 0 || !Number.isFinite(plotD) || plotD <= 0) return null;

  const availW = Math.max(viewWidth - padding * 2, 80);
  const availH = Math.max(viewHeight - padding * 2, 80);
  const scale = Math.min(availW / plotW, availH / plotD);

  const pw = plotW * scale;
  const ph = plotD * scale;
  const px = (viewWidth - pw) / 2;
  const py = (viewHeight - ph) / 2;

  const sb = result.setbacks || {};
  const front = sb.front?.value_ft != null ? Number(sb.front.value_ft) : null;
  const rear = sb.rear?.value_ft != null ? Number(sb.rear.value_ft) : null;
  const left = sb.left?.value_ft != null ? Number(sb.left.value_ft) : null;
  const right = sb.right?.value_ft != null ? Number(sb.right.value_ft) : null;

  const roadSide = result.road_side || "south";
  const roadThickness = 22;
  let roadRect;
  if (roadSide === "north") {
    roadRect = { x: px - 16, y: py - roadThickness - 4, w: pw + 32, h: roadThickness };
  } else if (roadSide === "south") {
    roadRect = { x: px - 16, y: py + ph + 4, w: pw + 32, h: roadThickness };
  } else if (roadSide === "west") {
    roadRect = { x: px - roadThickness - 4, y: py - 16, w: roadThickness, h: ph + 32 };
  } else {
    roadRect = { x: px + pw + 4, y: py - 16, w: roadThickness, h: ph + 32 };
  }

  let buildableRect = null;
  if (result.feasible && front != null && rear != null && left != null && right != null) {
    let bx = px;
    let by = py;
    let bw = pw;
    let bh = ph;
    if (roadSide === "south") {
      bx = px + left * scale;
      by = py + rear * scale;
      bw = (plotW - left - right) * scale;
      bh = (plotD - front - rear) * scale;
    } else if (roadSide === "north") {
      bx = px + left * scale;
      by = py + front * scale;
      bw = (plotW - left - right) * scale;
      bh = (plotD - front - rear) * scale;
    } else if (roadSide === "west") {
      bx = px + front * scale;
      by = py + left * scale;
      bw = (plotW - front - rear) * scale;
      bh = (plotD - left - right) * scale;
    } else {
      bx = px + rear * scale;
      by = py + left * scale;
      bw = (plotW - front - rear) * scale;
      bh = (plotD - left - right) * scale;
    }
    if (bw > 0 && bh > 0) {
      buildableRect = { x: bx, y: by, w: bw, h: bh };
    }
  }

  return {
    viewWidth,
    viewHeight,
    plotRect: { x: px, y: py, w: pw, h: ph },
    roadRect,
    roadSide,
    buildableRect,
    plotW,
    plotD,
    setbacks: { front, rear, left, right },
  };
}
