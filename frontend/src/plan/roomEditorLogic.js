import { roomTypes } from "./interior.js";
import { openingError } from "./openings.js";
/**
 * Pure room-editor geometry, overlap flagging, FSI summary, cost, JSON save/load validation,
 * and SVG export helpers for Phase 13b. No React/DOM imports — unit-tested directly.
 */

export const GRID_SNAP_FT = 0.5;
export const PLAN_SCHEMA_VERSION = 1;
export const BUILT_UP_DEFINITION =
  "Built-up area sums all rooms, including staircase rooms. Wall thickness adds no extra area.";
export const EXPORT_DISCLAIMER =
  "Preliminary check, not an approval. Rules change often; confirm with the local planning authority.";
export const EXPORT_AMENDMENT_NOTE =
  "Based on the 2019 text. Later amendments are not included.";

export function snapToGrid(valueFt, step = GRID_SNAP_FT) {
  const v = Number(valueFt);
  if (!Number.isFinite(v)) return 0;
  return Math.round(v / step) * step;
}

/**
 * Deduplicate a room name on the same floor:
 * - if "Hall" is unused -> "Hall"
 * - if "Hall" exists -> "Hall 2" (then "Hall 3", etc.)
 */
export function deduplicateRoomName(rawName, existingRooms = [], floor = 1, ignoreId = null) {
  const base = String(rawName ?? "").trim();
  if (!base) return "";
  const taken = new Set(
    (Array.isArray(existingRooms) ? existingRooms : [])
      .filter((r) => Number(r.floor) === Number(floor) && r.id !== ignoreId)
      .map((r) => String(r.name || "").trim().toLowerCase())
  );
  if (!taken.has(base.toLowerCase())) {
    return base;
  }
  const stem = base.replace(/\s+\d+$/, "").trim() || base;
  let n = 2;
  while (taken.has(`${stem} ${n}`.toLowerCase())) {
    n += 1;
  }
  return `${stem} ${n}`;
}

/**
 * Find the first free (x, y) spot inside the buildable area on a 0.5 ft grid (row-major).
 * Returns `{ x, y }` or `null` if no spot fits without overlapping existing rooms.
 * Never modifies existing rooms.
 */
export function findFirstFreeSpot(
  widthFt,
  depthFt,
  existingRooms = [],
  floor = 1,
  buildableW = 0,
  buildableD = 0,
  step = GRID_SNAP_FT
) {
  const w = Number(widthFt);
  const d = Number(depthFt);
  const bw = Number(buildableW);
  const bd = Number(buildableD);
  if (!Number.isFinite(w) || w <= 0 || !Number.isFinite(d) || d <= 0) return null;
  if (!Number.isFinite(bw) || !Number.isFinite(bd) || w > bw + 1e-6 || d > bd + 1e-6) return null;

  const onFloor = (Array.isArray(existingRooms) ? existingRooms : []).filter(
    (r) => Number(r.floor) === Number(floor)
  );
  const maxX = bw - w;
  const maxY = bd - d;

  for (let y = 0; y <= maxY + 1e-6; y = Math.round((y + step) * 100) / 100) {
    for (let x = 0; x <= maxX + 1e-6; x = Math.round((x + step) * 100) / 100) {
      const candidate = { id: "__probe__", floor: Number(floor), x, y, width: w, depth: d };
      const hits = onFloor.some((r) => roomsOverlap(candidate, r));
      if (!hits) {
        return { x, y };
      }
    }
  }
  return null;
}

/**
 * Decide whether a room's rendered pixel box can fit full text ("Name (WxD)") or needs a key number.
 */
export function shouldUseKeyNumberLabel(pixelW, pixelH, text) {
  const neededW = Math.max(44, String(text || "").length * 5.8 + 8);
  return pixelW < neededW || pixelH < 24;
}

/**
 * Interior overlap check between two rectangular rooms on the same floor.
 * Touching edges do NOT count as overlap.
 */
export function roomsOverlap(a, b, eps = 1e-6) {
  if (!a || !b || a.floor !== b.floor || a.id === b.id) return false;
  return (
    a.x < b.x + b.width - eps &&
    a.x + a.width > b.x + eps &&
    a.y < b.y + b.depth - eps &&
    a.y + a.depth > b.y + eps
  );
}

/**
 * Check whether a room extends outside the buildable rectangle (0..buildableW, 0..buildableD).
 */
export function isRoomOutsideEnvelope(room, buildableW, buildableD, eps = 1e-6) {
  if (!room || !Number.isFinite(buildableW) || !Number.isFinite(buildableD)) return false;
  return (
    room.x < -eps ||
    room.y < -eps ||
    room.x + room.width > buildableW + eps ||
    room.y + room.depth > buildableD + eps
  );
}

/**
 * Flag rooms on a given floor with plain-word warnings. Never modifies room coordinates/sizes.
 */
export function evaluateFloorRooms(rooms = [], floor = 1, buildableW = 0, buildableD = 0) {
  const onFloor = (Array.isArray(rooms) ? rooms : []).filter((r) => Number(r.floor) === Number(floor));
  return onFloor.map((room) => {
    const flags = [];
    if (isRoomOutsideEnvelope(room, buildableW, buildableD)) {
      flags.push("Leaves the buildable rectangle");
    }
    const overlappingNames = onFloor
      .filter((other) => other.id !== room.id && roomsOverlap(room, other))
      .map((other) => other.name);
    if (overlappingNames.length > 0) {
      flags.push(`Overlaps with ${overlappingNames.join(", ")}`);
    }
    return {
      ...room,
      areaSqft: Math.round(room.width * room.depth * 100) / 100,
      flags,
      hasIssue: flags.length > 0,
    };
  });
}

/**
 * Summarize per-floor and total built-up area (sum of room areas) vs FSI limit.
 */
export function summarizePlanAreas(rooms = [], floorCount = 1, result = null) {
  const footprintSqft =
    result?.buildable_footprint_sqft != null ? Number(result.buildable_footprint_sqft) : null;
  const fsiLimitSqft =
    result?.floor_area_limit_sqft != null ? Number(result.floor_area_limit_sqft) : null;

  const floors = [];
  let totalAreaSqft = 0;

  for (let f = 1; f <= Math.max(1, Number(floorCount) || 1); f += 1) {
    const floorRooms = (Array.isArray(rooms) ? rooms : []).filter((r) => Number(r.floor) === f);
    const areaSqft =
      Math.round(floorRooms.reduce((sum, r) => sum + Number(r.width) * Number(r.depth), 0) * 100) / 100;
    totalAreaSqft += areaSqft;
    floors.push({
      floor: f,
      roomCount: floorRooms.length,
      roomAreaSqft: areaSqft,
      footprintSqft,
      overFootprint: footprintSqft != null && areaSqft > footprintSqft + 1e-6,
    });
  }

  totalAreaSqft = Math.round(totalAreaSqft * 100) / 100;
  const overFsi = fsiLimitSqft != null && totalAreaSqft > fsiLimitSqft + 1e-6;

  return {
    floors,
    totalAreaSqft,
    footprintSqft,
    fsiLimitSqft,
    overFsi,
    fsiStatusText:
      fsiLimitSqft == null
        ? "FSI limit not available"
        : overFsi
        ? "Over the limit"
        : "Within FSI limit",
  };
}

/**
 * Rough cost estimate strictly from user-entered rate per sq ft. No default rate.
 */
export function estimateRoughCost(builtUpAreaSqft, ratePerSqft) {
  const rawRate = String(ratePerSqft ?? "").trim();
  if (rawRate === "") return null;
  const rate = Number(rawRate);
  const area = Number(builtUpAreaSqft);
  if (!Number.isFinite(rate) || rate <= 0 || !Number.isFinite(area) || area < 0) return null;
  return Math.round(area * rate * 100) / 100;
}

const ALLOWED_TOP_KEYS = new Set(["schemaVersion", "savedAt", "form", "rooms", "costRate", "cityId"]);
const ALLOWED_ROOM_KEYS = new Set(["id", "name", "floor", "x", "y", "width", "depth", "openings", "type"]);

/**
 * Serialize current plan into a strictly versioned JSON string.
 */
export function serializePlanJson({ form, rooms, costRate = "", cityId }) {
  return JSON.stringify(
    {
      schemaVersion: PLAN_SCHEMA_VERSION,
      ...(cityId ? { cityId } : {}),
      savedAt: new Date().toISOString(),
      form,
      rooms: rooms.map(({ id, name, floor, x, y, width, depth, openings, type }) => ({
        id: String(id),
        name: String(name),
        floor: Number(floor),
        x: Number(x),
        y: Number(y),
        width: Number(width),
        depth: Number(depth),
        openings, type,
      })),
      costRate: String(costRate ?? ""),
    },
    null,
    2
  );
}

/**
 * Strictly validate a loaded plan JSON string. Returns `{ ok: true, data }` or `{ ok: false, error }`.
 */
export function parseAndValidatePlanJson(rawText) {
  if (typeof rawText !== "string" || !rawText.trim()) {
    return { ok: false, error: "File is empty." };
  }
  let parsed;
  try {
    parsed = JSON.parse(rawText);
  } catch {
    return { ok: false, error: "File is not valid JSON." };
  }
  if (!parsed || typeof parsed !== "object" || Array.isArray(parsed)) {
    return { ok: false, error: "Plan JSON must be an object." };
  }
  for (const key of Object.keys(parsed)) {
    if (!ALLOWED_TOP_KEYS.has(key)) {
      return { ok: false, error: `Unexpected field "${key}" in plan file.` };
    }
  }
  if (parsed.schemaVersion !== PLAN_SCHEMA_VERSION) {
    return { ok: false, error: `Unsupported plan schemaVersion (expected ${PLAN_SCHEMA_VERSION}).` };
  }
  if ("cityId" in parsed && (typeof parsed.cityId !== "string" || !/^[a-z][a-z0-9_-]*$/.test(parsed.cityId))) {
    return { ok: false, error: "Invalid city ID." };
  }
  if (!parsed.form || typeof parsed.form !== "object" || Array.isArray(parsed.form)) {
    return { ok: false, error: "Missing or invalid 'form' object." };
  }
  if (!Array.isArray(parsed.rooms)) {
    return { ok: false, error: "'rooms' must be an array." };
  }

  const rooms = [];
  for (let i = 0; i < parsed.rooms.length; i += 1) {
    const r = parsed.rooms[i];
    if (!r || typeof r !== "object" || Array.isArray(r)) {
      return { ok: false, error: `Room #${i + 1} must be an object.` };
    }
    for (const k of Object.keys(r)) {
      if (!ALLOWED_ROOM_KEYS.has(k)) {
        return { ok: false, error: `Unexpected field "${k}" in room #${i + 1}.` };
      }
    }
    const name = String(r.name ?? "").trim();
    const floor = Number(r.floor);
    const x = Number(r.x);
    const y = Number(r.y);
    const width = Number(r.width);
    const depth = Number(r.depth);
    if (!r.id || !name) {
      return { ok: false, error: `Room #${i + 1} must have an id and name.` };
    }
    if (!Number.isInteger(floor) || floor < 1) {
      return { ok: false, error: `Room "${name}" has an invalid floor number.` };
    }
    if (!Number.isFinite(width) || width <= 0 || !Number.isFinite(depth) || depth <= 0) {
      return { ok: false, error: `Room "${name}" must have positive width and depth.` };
    }
    if (!Number.isFinite(x) || !Number.isFinite(y)) {
      return { ok: false, error: `Room "${name}" must have numeric x and y coordinates.` };
    }
    if (rooms.some(room => room.id === String(r.id))) return { ok: false, error: "Duplicate room id." };
    if ("type" in r && !roomTypes.includes(r.type)) return { ok: false, error: "Invalid room type." };
    if ("openings" in r && !Array.isArray(r.openings)) return { ok: false, error: "Invalid openings." };
    rooms.push({ id: String(r.id), name, floor, x, y, width, depth,
      ...(r.type && { type:r.type }), ...(r.openings && { openings: r.openings }) });
  }

  const error = openingError(rooms);
  if (error) return { ok: false, error };
  return {
    ok: true,
    data: {
      form: parsed.form,
      rooms,
      costRate: typeof parsed.costRate === "string" ? parsed.costRate : "",
      ...(parsed.cityId ? { cityId: parsed.cityId } : {}),
    },
  };
}

function escapeXml(text) {
  return String(text ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Build a standalone exportable SVG string that preserves the disclaimer & 2019-rules note.
 */
export function buildExportSvgString(svgSpec, result, floorRooms = [], activeFloor = 1) {
  if (!svgSpec || !result) return "";
  const w = svgSpec.viewWidth;
  const h = svgSpec.viewHeight + 52;
  const br = svgSpec.buildableRect;
  const bwFt = Number(result.buildable_width_ft || 0);
  const bdFt = Number(result.buildable_depth_ft || 0);
  const scaleX = br && bwFt > 0 ? br.w / bwFt : 1;
  const scaleY = br && bdFt > 0 ? br.h / bdFt : 1;

  const roomEls = br
    ? floorRooms
        .map((rm) => {
          const rx = br.x + rm.x * scaleX;
          const ry = br.y + rm.y * scaleY;
          const rw = rm.width * scaleX;
          const rh = rm.depth * scaleY;
          const fill = rm.hasIssue ? "#C4622D" : "#1F6F54";
          return (
            `<rect x="${rx.toFixed(1)}" y="${ry.toFixed(1)}" width="${rw.toFixed(1)}" height="${rh.toFixed(1)}" ` +
            `fill="${fill}" fill-opacity="0.22" stroke="${fill}" stroke-width="1.5" />` +
            `<text x="${(rx + rw / 2).toFixed(1)}" y="${(ry + rh / 2 + 4).toFixed(1)}" ` +
            `text-anchor="middle" font-size="10" fill="#26221C" font-family="system-ui, sans-serif">` +
            `${escapeXml(rm.name)} (${rm.width}x${rm.depth})</text>`
          );
        })
        .join("\n  ")
    : "";

  return `<?xml version="1.0" encoding="UTF-8"?>
<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 ${w} ${h}" width="${w}" height="${h}" style="background:#F6F1E7">
  <rect x="0" y="0" width="${w}" height="${h}" fill="#F6F1E7" />
  <rect x="${svgSpec.roadRect.x}" y="${svgSpec.roadRect.y}" width="${svgSpec.roadRect.w}" height="${svgSpec.roadRect.h}" fill="#6B6358" fill-opacity="0.25" stroke="#6B6358" />
  <text x="${svgSpec.roadRect.x + svgSpec.roadRect.w / 2}" y="${svgSpec.roadRect.y + svgSpec.roadRect.h / 2 + 4}" text-anchor="middle" font-size="10" fill="#26221C" font-family="system-ui, sans-serif">ROAD (${escapeXml(result.road_width_ft)} ft · ${escapeXml(svgSpec.roadSide)})</text>
  <rect x="${svgSpec.plotRect.x}" y="${svgSpec.plotRect.y}" width="${svgSpec.plotRect.w}" height="${svgSpec.plotRect.h}" fill="#FFFFFF" stroke="#26221C" stroke-width="1.5" />
  ${br ? `<rect x="${br.x}" y="${br.y}" width="${br.w}" height="${br.h}" fill="#1F6F54" fill-opacity="0.08" stroke="#1F6F54" stroke-dasharray="4 3" />` : ""}
  ${roomEls}
  <text x="10" y="${h - 32}" font-size="10" font-weight="600" fill="#26221C" font-family="system-ui, sans-serif">Floor ${activeFloor} · ${escapeXml(result.plot_width_ft)} x ${escapeXml(result.plot_depth_ft)} ft plot · North not assumed</text>
  <text x="10" y="${h - 18}" font-size="9.5" fill="#26221C" font-family="system-ui, sans-serif">${escapeXml(EXPORT_DISCLAIMER)}</text>
  <text x="10" y="${h - 6}" font-size="9" fill="#6B6358" font-family="system-ui, sans-serif">${escapeXml(EXPORT_AMENDMENT_NOTE)}</text>
</svg>`;
}
