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
