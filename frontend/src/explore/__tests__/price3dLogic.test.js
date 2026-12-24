import assert from "node:assert/strict";
import test from "node:test";
import { computePriceBands } from "../exploreLogic.js";
import {
  DEFAULT_MAX_COLUMN_HEIGHT,
  PRICE_3D_FALLBACK_MESSAGES,
  PRICE_3D_LEGEND_TEXT,
  buildColumnSpecs,
  checkWebGLSupport,
  computeColumnHeight,
  computeScaleBarKm,
  projectCentroidsToPlane,
  rectsOverlap,
  selectVisibleLabels,
} from "../price3dLogic.js";

test("projectCentroidsToPlane applies cosine longitude correction and places North at -Z", () => {
  const sample = [
    { locality_id: 1, locality_name: "South", latitude: 9.9, longitude: 78.1 },
    { locality_id: 2, locality_name: "North", latitude: 9.91, longitude: 78.1 },
    { locality_id: 3, locality_name: "East", latitude: 9.9, longitude: 78.11 },
  ];
  const proj = projectCentroidsToPlane(sample);
  const south = proj.points[0];
  const north = proj.points[1];
  const east = proj.points[2];

  // North has smaller Z than South
  assert.ok(north.z < south.z, "North must map to -Z");
  const dLatKm = Math.abs(north.z - south.z);
  const dLonKm = Math.abs(east.x - south.x);
  assert.ok(dLonKm < dLatKm, "Longitude degree must be shorter than latitude degree at ~9.9°N");
  assert.ok(Math.abs(dLonKm / dLatKm - Math.cos((9.9 * Math.PI) / 180)) < 0.01);
});

test("computeColumnHeight scales proportionally from ZERO", () => {
  assert.equal(computeColumnHeight(0, 10000), 0);
  assert.equal(computeColumnHeight(5000, 10000, 6), 3);
  assert.equal(computeColumnHeight(10000, 10000, DEFAULT_MAX_COLUMN_HEIGHT), DEFAULT_MAX_COLUMN_HEIGHT);
  assert.equal(computeColumnHeight(2500, 10000, 4), 1);
  assert.equal(computeColumnHeight(-100, 10000), 0);
});

test("buildColumnSpecs assigns shared price band colors and prevents overlap for Goripalayam/Tallakulam", () => {
  const localities = [
    { locality_id: 1, locality_name: "Goripalayam", latitude: 9.9278, longitude: 78.1286, avg_price_per_sqft: 8200 },
    { locality_id: 2, locality_name: "Tallakulam", latitude: 9.9325, longitude: 78.1325, avg_price_per_sqft: 9400 },
    { locality_id: 3, locality_name: "Outer", latitude: 9.88, longitude: 78.07, avg_price_per_sqft: 3200 },
  ];
  const bands = computePriceBands(localities);
  const spec = buildColumnSpecs(localities, bands);

  assert.equal(spec.columns.length, 3);
  const g = spec.columns.find((c) => c.name === "Goripalayam");
  const t = spec.columns.find((c) => c.name === "Tallakulam");
  const o = spec.columns.find((c) => c.name === "Outer");

  assert.equal(o.color, bands[0].color);
  assert.equal(t.color, bands[3].color);
  assert.ok(spec.columnWidthKm < spec.minDistanceKm, "Columns must not overlap closest pair");
  assert.ok(g.height < t.height && o.height < g.height);
});

test("checkWebGLSupport returns plain fallback message when WebGL is unavailable", () => {
  const res = checkWebGLSupport({
    createElement: () => ({ getContext: () => null }),
  });
  assert.equal(res.ok, false);
  assert.equal(res.message, PRICE_3D_FALLBACK_MESSAGES.no_webgl);
  assert.ok(PRICE_3D_LEGEND_TEXT.includes("synthetic training parcels"));
  assert.equal(computeScaleBarKm(12), 5);
  assert.equal(computeScaleBarKm(8), 2);
});

test("selectVisibleLabels prioritizes selected > hovered > tallest and hides overlaps", () => {
  assert.equal(rectsOverlap({ left: 0, top: 0, right: 50, bottom: 20 }, { left: 40, top: 10, right: 90, bottom: 30 }), true);
  assert.equal(rectsOverlap({ left: 0, top: 0, right: 50, bottom: 20 }, { left: 80, top: 0, right: 120, bottom: 20 }), false);

  // All 3 sit at the exact same screen coordinate so only highest priority survives
  const colliding = [
    { id: 1, name: "Tallest", price: 9500, height: 5.5, screenX: 200, screenY: 150, inView: true, isSelected: false, isHovered: false },
    { id: 2, name: "Hovered", price: 7000, height: 3.5, screenX: 202, screenY: 150, inView: true, isSelected: false, isHovered: true },
    { id: 3, name: "Selected", price: 5000, height: 2.0, screenX: 201, screenY: 150, inView: true, isSelected: true, isHovered: false },
  ];
  const keptWithSelected = selectVisibleLabels(colliding);
  assert.equal(keptWithSelected.length, 1);
  assert.equal(keptWithSelected[0].id, 3);
  assert.equal(keptWithSelected[0].showPrice, true);

  // Without selected, hovered wins over tallest
  const noSelected = colliding.filter((c) => !c.isSelected);
  const keptHovered = selectVisibleLabels(noSelected);
  assert.equal(keptHovered.length, 1);
  assert.equal(keptHovered[0].id, 2);
  assert.equal(keptHovered[0].showPrice, true);

  // Far-apart tallest & shorter both remain visible without price
  const apart = [
    { id: 10, name: "Simmakkal", price: 9500, height: 5.5, screenX: 100, screenY: 120, inView: true, isSelected: false, isHovered: false },
    { id: 11, name: "Othakadai", price: 4200, height: 2.1, screenX: 500, screenY: 260, inView: true, isSelected: false, isHovered: false },
  ];
  const keptBoth = selectVisibleLabels(apart);
  assert.equal(keptBoth.length, 2);
  assert.equal(keptBoth[0].id, 10);
  assert.equal(keptBoth[0].showPrice, false);
});
