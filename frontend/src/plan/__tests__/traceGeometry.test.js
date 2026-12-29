import test from "node:test";
import assert from "node:assert/strict";
import { scaleFromPoints, polygonArea, isSimplePolygon, pointInPolygon, itemInsidePolygon } from "../traceGeometry.js";

test("scale requires distinct points and a positive distance", () => {
  assert.equal(scaleFromPoints({ x: 0, y: 0 }, { x: 30, y: 40 }, 100), 2);
  assert.equal(scaleFromPoints({ x: 0, y: 0 }, { x: 0, y: 0 }, 10), null);
  assert.equal(scaleFromPoints({ x: 0, y: 0 }, { x: 1, y: 0 }, -1), null);
});

test("rotated site item must fit fully inside a concave plot", () => {
  const polygon = [{ x: 0, y: 0 }, { x: 8, y: 0 }, { x: 8, y: 8 }, { x: 5, y: 8 }, { x: 5, y: 3 }, { x: 3, y: 3 }, { x: 3, y: 8 }, { x: 0, y: 8 }];
  assert.equal(itemInsidePolygon({ x: 1.5, y: 4, width: 1, depth: 2, rotation: 20 }, polygon), true);
  assert.equal(itemInsidePolygon({ x: 4, y: 5, width: 5, depth: 1, rotation: 0 }, polygon), false);
});

test("area, crossings and containment handle an irregular plot", () => {
  const plot = [{ x: 0, y: 0 }, { x: 8, y: 0 }, { x: 8, y: 4 }, { x: 4, y: 2 }, { x: 0, y: 4 }];
  assert.equal(polygonArea(plot), 24);
  assert.equal(isSimplePolygon(plot), true);
  assert.equal(pointInPolygon({ x: 2, y: 2 }, plot), true);
  assert.equal(pointInPolygon({ x: 4, y: 3 }, plot), false);
  assert.equal(pointInPolygon({ x: 0, y: 2 }, plot), true);
  assert.equal(isSimplePolygon([{ x: 0, y: 0 }, { x: 4, y: 4 }, { x: 0, y: 4 }, { x: 4, y: 0 }]), false);
});
