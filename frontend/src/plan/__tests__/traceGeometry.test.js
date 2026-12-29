import test from "node:test";
import assert from "node:assert/strict";
import { scaleFromPoints, polygonArea, isSimplePolygon, pointInPolygon, itemInsidePolygon, traceToEditor, roomInsideTrace } from "../traceGeometry.js";
import { buildHouseGeometry } from "../houseGeometry.js";

test("scale requires distinct points and a positive distance", () => {
  assert.equal(scaleFromPoints({ x: 0, y: 0 }, { x: 30, y: 40 }, 100), 2);
  assert.equal(scaleFromPoints({ x: 0, y: 0 }, { x: 0, y: 0 }, 10), null);
  assert.equal(scaleFromPoints({ x: 0, y: 0 }, { x: 1, y: 0 }, -1), null);
});

test("editor conversion preserves true scale and flags outside rooms", () => {
  const square = traceToEditor([{ x: 20, y: 30 }, { x: 30, y: 30 }, { x: 30, y: 40 }, { x: 20, y: 40 }]);
  assert.deepEqual(square.origin, { x: 20, y: 30 });
  assert.equal(square.width, 10);
  assert.equal(roomInsideTrace({ x: 1, y: 1, width: 4, depth: 4 }, square.polygon), true);
  const rotated = traceToEditor([{ x: 0, y: -5 }, { x: 5, y: 0 }, { x: 0, y: 5 }, { x: -5, y: 0 }]);
  assert.equal(roomInsideTrace({ x: 0, y: 0, width: 2, depth: 2 }, rotated.polygon), false);
  assert.equal(roomInsideTrace({ x: 4, y: 4, width: 2, depth: 2 }, rotated.polygon), true);
  const l = traceToEditor([{ x: 0, y: 0 }, { x: 6, y: 0 }, { x: 6, y: 2 }, { x: 2, y: 2 }, { x: 2, y: 6 }, { x: 0, y: 6 }]);
  assert.equal(roomInsideTrace({ x: 1, y: 1, width: 3, depth: 3 }, l.polygon), false);
  assert.equal(roomInsideTrace({ x: 0, y: 2, width: 2, depth: 3 }, l.polygon), true);
});

test("house geometry flags a room outside an L-shaped trace without moving it", () => {
  const polygon = [{ x: 0, y: 0 }, { x: 20, y: 0 }, { x: 20, y: 8 }, { x: 8, y: 8 }, { x: 8, y: 20 }, { x: 0, y: 20 }];
  const zero = { value_ft: 0 };
  const result = { plot_width_ft: 20, plot_depth_ft: 20, buildable_width_ft: 20,
    buildable_depth_ft: 20, road_width_ft: 0, road_side: "south", floors: 1,
    building_height_m: 3, setbacks: { front: zero, rear: zero, left: zero, right: zero }, traced_polygon: polygon };
  const rooms = [{ id: "a", name: "Hall", type: "hall", floor: 1, x: 5, y: 5, width: 6, depth: 6 }];
  const original = JSON.stringify(rooms);
  const model = buildHouseGeometry(result, rooms, 3);
  assert.ok(model.storeys[0].issues[0].flags.includes("Outside the traced plot"));
  assert.equal(JSON.stringify(rooms), original);
  assert.equal(model.storeys[0].rectangles[0].x, 5 * 0.3048);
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
