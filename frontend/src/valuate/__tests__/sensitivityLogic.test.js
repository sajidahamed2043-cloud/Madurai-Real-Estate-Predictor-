import assert from "node:assert/strict";
import test from "node:test";
import {
  FLAT_NOTE,
  NON_MONOTONE_NOTE,
  OUT_OF_RANGE_NOTE,
  adaptSensitivityResponse,
  buildSensitivityPayload,
  computeChartGeometry,
} from "../sensitivityLogic.js";

test("buildSensitivityPayload strips asking_price_per_sqft and tolerance_pct and sets vary", () => {
  const base = {
    locality_name: "Simmakkal",
    area_sqft: 1500,
    road_width_ft: 30,
    asking_price_per_sqft: 8500,
    tolerance_pct: 10,
  };
  const rw = buildSensitivityPayload(base, "road_width");
  assert.equal(rw.vary, "road_width");
  assert.equal("asking_price_per_sqft" in rw, false);
  assert.equal("tolerance_pct" in rw, false);
  assert.equal(rw.area_sqft, 1500);

  const area = buildSensitivityPayload(base, "area");
  assert.equal(area.vary, "area");
  assert.equal(buildSensitivityPayload(null, "area"), null);
});

test("adaptSensitivityResponse surfaces non_monotone and out-of-range warnings honestly", () => {
  const nonMonoOut = adaptSensitivityResponse({
    vary: "road_width",
    unit: "ft",
    grid_kind: "discrete",
    points: [
      { x: 15, price_per_sqft: 9000, total_value: 13500000 },
      { x: 20, price_per_sqft: 9500, total_value: 14250000 },
      { x: 24, price_per_sqft: 9300, total_value: 13950000 },
    ],
    user_point: { x: 250, price_per_sqft: 9900, total_value: 14850000, in_range: false },
    curve_shape: "non_monotone",
    model_variant: "no_locality",
    provenance: { origin: "synthetic", training_data_origin: "synthetic", verified: false },
  });

  assert.equal(nonMonoOut.isDiscrete, true);
  assert.equal(nonMonoOut.isNonMonotone, true);
  assert.equal(nonMonoOut.nonMonotoneNote, NON_MONOTONE_NOTE);
  assert.equal(nonMonoOut.inRange, false);
  assert.equal(nonMonoOut.outOfRangeNote, OUT_OF_RANGE_NOTE);
  assert.equal(nonMonoOut.trainingDataOrigin, "synthetic");

  const monoIn = adaptSensitivityResponse({
    vary: "area",
    unit: "sq ft",
    grid_kind: "continuous_log",
    points: [
      { x: 800, price_per_sqft: 9600, total_value: 7680000 },
      { x: 1500, price_per_sqft: 9450, total_value: 14175000 },
    ],
    user_point: { x: 1500, price_per_sqft: 9450, total_value: 14175000, in_range: true },
    curve_shape: "monotone_decreasing",
    provenance: { origin: "synthetic", training_data_origin: "synthetic" },
  });
  assert.equal(monoIn.isDiscrete, false);
  assert.equal(monoIn.isNonMonotone, false);
  assert.equal(monoIn.nonMonotoneNote, "");
  assert.equal(monoIn.inRange, true);
  assert.equal(monoIn.outOfRangeNote, "");
  assert.equal(monoIn.isFlat, false);
  assert.equal(monoIn.flatNote, "");

  const flat = adaptSensitivityResponse({
    vary: "road_width",
    unit: "ft",
    grid_kind: "discrete",
    points: [
      { x: 15, price_per_sqft: 9450, total_value: 14175000 },
      { x: 30, price_per_sqft: 9450, total_value: 14175000 },
    ],
    user_point: { x: 30, price_per_sqft: 9450, total_value: 14175000, in_range: true },
    curve_shape: "flat",
    provenance: { origin: "synthetic", training_data_origin: "synthetic" },
  });
  assert.equal(flat.isFlat, true);
  assert.equal(flat.flatNote, FLAT_NOTE);
});

test("computeChartGeometry maps points into bounded SVG coordinate space", () => {
  const geom = computeChartGeometry([
    { x: 15, price_per_sqft: 9000, total_value: 13500000 },
    { x: 100, price_per_sqft: 10000, total_value: 15000000 },
  ]);
  assert.equal(geom.coords.length, 2);
  assert.ok(geom.linePoints.includes(","));
  assert.equal(geom.yTicks.length, 5);
  assert.ok(geom.coords[0].cx < geom.coords[1].cx);
  assert.ok(geom.coords[0].cy > geom.coords[1].cy); // higher price sits higher (smaller y)
});
