import { flight, furnish, typeOfRoom } from "./interior.js";
import { inspect, wall, openingError } from "./openings.js";
import { evaluateFloorRooms } from "./roomEditorLogic.js";
import { roomInsideTrace } from "./traceGeometry.js";

export const METRES_PER_FOOT = 0.3048;
const WALL = 0.15;
const EPSILON = 1e-8;
const metres = (feet) => Number(feet) * METRES_PER_FOOT;
const sortedCuts = (values) => [...new Set(values)].sort((a, b) => a - b)
  .filter((value, index, sorted) => index === 0 || value - sorted[index - 1] > EPSILON);

// Decompose a union into rectangular strips with disjoint interiors.
export function unionRectangles(rectangles) {
  const cuts = sortedCuts(rectangles.flatMap(({ x, w }) => [x, x + w]));
  return cuts.slice(1).flatMap((right, index) => {
    const x = cuts[index];
    const intervals = rectangles.filter((r) => r.x < right - EPSILON && r.x + r.w > x + EPSILON)
      .map((r) => [r.z, r.z + r.d]).sort((a, b) => a[0] - b[0]);
    const strips = [];
    for (const [z, end] of intervals) {
      const last = strips.at(-1);
      if (last && z <= last.z + last.d + EPSILON) last.d = Math.max(last.z + last.d, end) - last.z;
      else strips.push({ x, z, w: right - x, d: end - z });
    }
    return strips;
  });
}

function edgeWalls(rooms, exteriorOnly) {
  return unionRectangles(rooms.flatMap((room) => {
    const edges = [
      [true, room.x, room.z, room.d, 1], [true, room.x + room.w, room.z, room.d, -1],
      [false, room.z, room.x, room.w, 1], [false, room.z + room.d, room.x, room.w, -1],
    ];
    return edges.flatMap(([vertical, edge, start, length, inward]) => {
      const end = start + length;
      const neighbours = rooms.filter((other) => other !== room).flatMap((other) => {
        const near = vertical ? other.x : other.z;
        const far = near + (vertical ? other.w : other.d);
        const touches = inward > 0 ? Math.abs(far - edge) < EPSILON : Math.abs(near - edge) < EPSILON;
        const span = vertical ? other.z : other.x;
        const lo = Math.max(start, span);
        const hi = Math.min(end, span + (vertical ? other.d : other.w));
        return touches && hi - lo > EPSILON ? [[lo, hi]] : [];
      });
      const cuts = sortedCuts([start, end, ...neighbours.flat()]);
      return cuts.slice(1).flatMap((hi, index) => {
        const lo = cuts[index];
        const shared = neighbours.some(([a, b]) => a <= (lo + hi) / 2 && b >= (lo + hi) / 2);
        if (shared && exteriorOnly) return [];
        const thickness = Math.min(shared ? WALL / 2 : WALL, room.w / 2, room.d / 2);
        const normal = inward > 0 ? edge : edge - thickness;
        return [vertical
          ? { x: normal, z: lo, w: thickness, d: hi - lo }
          : { x: lo, z: normal, w: hi - lo, d: thickness }];
      });
    });
  }));
}

// Split a solid at a rectangular opening, keeping only disjoint outside strips.
export function subtract(rect, hole) {
  const x = Math.max(rect.x, hole.x), z = Math.max(rect.z, hole.z);
  const right = rect.x + rect.w, end = rect.z + rect.d;
  const x2 = Math.min(right, hole.x + hole.w), z2 = Math.min(end, hole.z + hole.d);
  if (x2 <= x + EPSILON || z2 <= z + EPSILON) return [rect];
  return [
    { ...rect, w: x - rect.x }, { ...rect, x: x2, w: right - x2 },
    { x, z: rect.z, w: x2-x, d: z-rect.z }, { x, z: z2, w: x2-x, d: end-z2 },
  ].filter(r => r.w > EPSILON && r.d > EPSILON);
}

// A local facade coordinate system. Positive offsets point outdoors.
export function strip(o, start, length, offset, thickness) {
  const normal = o.edge + (o.sign > 0 ? offset : -offset-thickness);
  const along = o.start + start;
  return o.vertical ? { x: normal, z: along, w: thickness, d: length }
    : { x: along, z: normal, w: length, d: thickness };
}

export function buildHouseGeometry(result, rooms, enteredHeight) {
  const { road_side: side, setbacks, floors } = result;
  const width = metres(result.plot_width_ft);
  const depth = metres(result.plot_depth_ft);
  const roadWidth = metres(result.road_width_ft);
  const [west, north] = {
    south: ["left", "rear"], north: ["left", "front"],
    west: ["front", "left"], east: ["rear", "left"],
  }[side];
  const envelope = {
    x: metres(setbacks[west].value_ft), z: metres(setbacks[north].value_ft),
    w: metres(result.buildable_width_ft), d: metres(result.buildable_depth_ft),
  };
  const storeyHeight = Number(enteredHeight || result.building_height_m) / floors;
  const storeys = Array.from({ length: floors }, (_, index) => {
    const floor = index + 1;
    const floorRooms = evaluateFloorRooms(rooms, floor, Number(result.buildable_width_ft), Number(result.buildable_depth_ft));
    if (result.traced_polygon) floorRooms.forEach(room => {
      if (!roomInsideTrace(room, result.traced_polygon)) {
        room.flags.push("Outside the traced plot");
        room.hasIssue = true;
      }
    });
    const rectangles = floorRooms.map((room) => ({
      x: envelope.x + metres(room.x), z: envelope.z + metres(room.y),
      w: metres(room.width), d: metres(room.depth),
    }));
    const openings = floorRooms.flatMap(room => (room.openings || []).flatMap(o => {
      const { error, shared, clearance } = inspect(floorRooms, room, o);
      if (error) return [];
      const { vertical, edge, sign, start } = wall(room, o.side);
      return [{ ...o, vertical, sign, shared, clearance: metres(clearance),
        edge: (vertical ? envelope.x : envelope.z) + metres(edge),
        start: (vertical ? envelope.z : envelope.x) + metres(start + o.position),
        width: metres(o.width) }];
    }));
    const walls = edgeWalls(rectangles, false);
    const piers = openings.reduce((parts,o) => {
      const hole = strip(o, 0, o.width, o.shared ? -WALL/2 : -WALL, WALL);
      return parts.flatMap(r => subtract(r, hole));
    }, walls);
    return {
      openings, piers, walls, rectangles, floorRooms, stairs: [], landings: [],
      doors: openings.filter(o=>o.type==="door").map(o=>strip(o,-.12,o.width+.24,-1.05,2.1)),
      floor, base: index * storeyHeight, slab: unionRectangles(rectangles),
      issues: floorRooms.filter((room) => room.hasIssue),
    };
  });
  const top = storeys.findLast((storey) => storey.slab.length);
  const roof = top ? { base: top.floor * storeyHeight, slab: top.slab, parapet: edgeWalls(top.slab, true) } : null;
  // Keep the original roof footprint. Only the intermediate slab is pierced.
  storeys.forEach((level,index)=>{
    const above=storeys[index+1];
    level.floorRooms.forEach((room,i)=>{
      if (typeOfRoom(room)!=="staircase") return;
      const stair=above && !room.hasIssue && flight(level.rectangles[i],storeyHeight,
        above.rectangles.filter((_,j)=>!above.floorRooms[j].hasIssue),
        [...level.doors,...above.doors,...level.landings,...above.landings]);
      if (!stair) {
        room.flags.push(above ? "Straight stairs need a clear run and matching landing space in one room above" :
          "Stairs need another floor above");
        room.hasIssue=true;
        if (!level.issues.includes(room)) level.issues.push(room);
        return;
      }
      level.stairs.push({...stair,id:room.id});
      above.landings.push(stair.landing);
      above.slab=above.slab.flatMap(r=>subtract(r,stair.hole));
    });
    level.furniture=level.floorRooms.flatMap((room,i)=>room.hasIssue ? [] :
      furnish(typeOfRoom(room),level.rectangles[i],[...level.doors,...level.landings],
        storeyHeight-Math.min(.14,storeyHeight*.1)));
  });
  return { invalid: openingError(rooms), width, depth, roadWidth, side, envelope, storeyHeight, storeys, roof,
    tracedRoad: result.traced_road,
    tracedPolygon: result.traced_polygon?.map(point => ({ x: metres(point.x), z: metres(point.y) })),
    tracedItems: result.traced_items?.map(item => ({ ...item, x: metres(item.x), z: metres(item.y),
      width: metres(item.width), depth: metres(item.depth) })) };
}

export function houseVisibility(model, hiddenFloors, showRoof) {
  return {
    floors: model.storeys.map(({ floor }) => !hiddenFloors.includes(floor)),
    roof: Boolean(model.roof && showRoof),
  };
}
