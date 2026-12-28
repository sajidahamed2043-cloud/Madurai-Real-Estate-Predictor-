import assert from "node:assert/strict";
import test from "node:test";
import {
  EXPORT_AMENDMENT_NOTE,
  EXPORT_DISCLAIMER,
  buildExportSvgString,
  deduplicateRoomName,
  estimateRoughCost,
  evaluateFloorRooms,
  findFirstFreeSpot,
  isRoomOutsideEnvelope,
  parseAndValidatePlanJson,
  roomsOverlap,
  serializePlanJson,
  shouldUseKeyNumberLabel,
  snapToGrid,
  summarizePlanAreas,
} from "../roomEditorLogic.js";

test("snapToGrid snaps coordinates to 0.5 ft steps", () => {
  assert.equal(snapToGrid(1.2), 1.0);
  assert.equal(snapToGrid(1.3), 1.5);
  assert.equal(snapToGrid(2.74), 2.5);
  assert.equal(snapToGrid(2.76), 3.0);
});

test("roomsOverlap detects interior overlap and allows touching edges", () => {
  const a = { id: "1", name: "Hall", floor: 1, x: 0, y: 0, width: 12, depth: 15 };
  const touching = { id: "2", name: "Kitchen", floor: 1, x: 12, y: 0, width: 10, depth: 10 };
  const overlapping = { id: "3", name: "Bedroom", floor: 1, x: 10, y: 5, width: 12, depth: 12 };
  const otherFloor = { id: "4", name: "Upper", floor: 2, x: 0, y: 0, width: 12, depth: 15 };

  assert.equal(roomsOverlap(a, touching), false);
  assert.equal(roomsOverlap(a, overlapping), true);
  assert.equal(roomsOverlap(a, otherFloor), false);
});

test("isRoomOutsideEnvelope and evaluateFloorRooms flag issues without mutating rooms", () => {
  const rooms = [
    { id: "1", name: "Living", floor: 1, x: 0, y: 0, width: 15, depth: 12 },
    { id: "2", name: "Bedroom", floor: 1, x: 14, y: 0, width: 12, depth: 12 },
  ];
  assert.equal(isRoomOutsideEnvelope(rooms[0], 20, 20), false);
  assert.equal(isRoomOutsideEnvelope(rooms[1], 20, 20), true);

  const flagged = evaluateFloorRooms(rooms, 1, 20, 20);
  assert.equal(flagged[0].x, 0);
  assert.equal(flagged[1].x, 14); // never moved silently
  assert.ok(flagged[0].flags.some((f) => f.includes("Overlaps with Bedroom")));
  assert.ok(flagged[1].flags.some((f) => f.includes("Leaves the buildable rectangle")));
});

test("summarizePlanAreas checks per-floor, total, and over-the-limit FSI status", () => {
  const rooms = [
    { id: "1", name: "Hall", floor: 1, x: 0, y: 0, width: 20, depth: 20 },
    { id: "2", name: "Upper", floor: 2, x: 0, y: 0, width: 20, depth: 15 },
  ];
  const within = summarizePlanAreas(rooms, 2, {
    buildable_footprint_sqft: "500.00",
    floor_area_limit_sqft: "1000.00",
  });
  assert.equal(within.totalAreaSqft, 700);
  assert.equal(within.overFsi, false);
  assert.equal(within.floors[0].roomAreaSqft, 400);
  assert.equal(within.floors[1].roomAreaSqft, 300);

  const over = summarizePlanAreas(rooms, 2, {
    buildable_footprint_sqft: "350.00",
    floor_area_limit_sqft: "600.00",
  });
  assert.equal(over.overFsi, true);
  assert.equal(over.fsiStatusText, "Over the limit");
  assert.equal(over.floors[0].overFootprint, true);
});

test("estimateRoughCost returns null with no default rate and multiplies when entered", () => {
  assert.equal(estimateRoughCost(700, ""), null);
  assert.equal(estimateRoughCost(700, "0"), null);
  assert.equal(estimateRoughCost(700, "2500"), 1750000);
});

test("JSON save/load round trip succeeds and rejects malformed or unknown-field files", () => {
  const raw = serializePlanJson({
    form: { plotWidthFt: "40", plotDepthFt: "60" },
    rooms: [{ id: "r1", name: "Hall", floor: 1, x: 0, y: 0, width: 12, depth: 16 }],
    costRate: "2200",
  });
  const ok = parseAndValidatePlanJson(raw);
  assert.equal(ok.ok, true);
  assert.equal(ok.data.rooms.length, 1);
  assert.equal(ok.data.costRate, "2200");

  assert.equal(parseAndValidatePlanJson("{bad").ok, false);
  assert.equal(parseAndValidatePlanJson(JSON.stringify({ schemaVersion: 99, form: {}, rooms: [] })).ok, false);
  assert.equal(parseAndValidatePlanJson(JSON.stringify({ schemaVersion: 1, form: {}, rooms: [], hack: 1 })).ok, false);
  assert.equal(
    parseAndValidatePlanJson(
      JSON.stringify({ schemaVersion: 1, form: {}, rooms: [{ id: "1", name: "Bad", floor: 1, x: 0, y: 0, width: -5, depth: 10 }] })
    ).ok,
    false
  );
});

test("saved plans retain city IDs and reject invalid IDs", () => {
  const raw = serializePlanJson({ cityId: "test_city", form: {}, rooms: [] });
  assert.equal(parseAndValidatePlanJson(raw).data.cityId, "test_city");
  assert.equal(parseAndValidatePlanJson(JSON.stringify({
    schemaVersion: 1, cityId: "../madurai", form: {}, rooms: [],
  })).ok, false);
  assert.equal(parseAndValidatePlanJson(JSON.stringify({
    schemaVersion: 1, form: {}, rooms: [],
  })).ok, true);
});

test("buildExportSvgString keeps disclaimer and 2019-rules note inside exported SVG", () => {
  const svg = buildExportSvgString(
    {
      viewWidth: 480,
      viewHeight: 360,
      roadSide: "south",
      roadRect: { x: 10, y: 310, w: 460, h: 20 },
      plotRect: { x: 60, y: 60, w: 360, h: 240 },
      buildableRect: { x: 90, y: 80, w: 300, h: 190 },
    },
    { plot_width_ft: "40", plot_depth_ft: "60", road_width_ft: "30", buildable_width_ft: "30", buildable_depth_ft: "45" },
    [{ id: "1", name: "Hall", x: 0, y: 0, width: 12, depth: 15, hasIssue: false }],
    1
  );
  assert.ok(svg.includes(EXPORT_DISCLAIMER));
  assert.ok(svg.includes(EXPORT_AMENDMENT_NOTE));
  assert.ok(svg.includes("Hall"));
});

test("findFirstFreeSpot avoids existing rooms and returns null when none fits", () => {
  const existing = [{ id: "1", name: "Hall", floor: 1, x: 0, y: 0, width: 12, depth: 15 }];
  const spot = findFirstFreeSpot(10, 12, existing, 1, 30, 40);
  assert.deepEqual(spot, { x: 12, y: 0 });
  assert.equal(findFirstFreeSpot(25, 30, existing, 1, 30, 40), null);
});

test("deduplicateRoomName numbers duplicate names on the same floor", () => {
  const existing = [
    { id: "1", name: "Hall", floor: 1 },
    { id: "2", name: "Hall 2", floor: 1 },
  ];
  assert.equal(deduplicateRoomName("Hall", existing, 1), "Hall 3");
  assert.equal(deduplicateRoomName("Hall", existing, 2), "Hall");
  assert.equal(deduplicateRoomName("Hall", existing, 1, "1"), "Hall");
  assert.equal(shouldUseKeyNumberLabel(30, 20, "Bedroom (10×12)"), true);
  assert.equal(shouldUseKeyNumberLabel(140, 60, "Hall (12×15)"), false);
});
