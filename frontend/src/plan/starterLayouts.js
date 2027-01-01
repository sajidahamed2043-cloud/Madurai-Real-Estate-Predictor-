import { roomInsideTrace } from "./traceGeometry.js";

const hall = ["Living room", "hall"];
const bed = ["Bedroom", "bedroom"];
const kitchen = ["Kitchen", "kitchen"];
const bath = ["Bathroom", "bathroom"];

const layouts = {
  "1BHK": [[hall,0,0,12,12], [kitchen,12,0,8,8], [bath,12,8,8,4], [bed,0,12,11,10]],
  "2BHK": [[hall,0,0,14,12], [kitchen,14,0,9,8], [bath,14,8,9,4],
    [bed,0,12,11,12], [["Bedroom 2","bedroom"],11,12,12,12]],
  "3BHK": [[hall,0,0,16,13], [kitchen,16,0,10,9], [bath,26,0,7,9], [bed,0,13,11,12],
    [["Bedroom 2","bedroom"],11,13,11,12], [["Bedroom 3","bedroom"],22,13,11,12]],
};
export const starterNames = Object.keys(layouts);

export function makeStarterLayout(name, result) {
  const plan = Object.hasOwn(layouts, name) ? layouts[name] : null;
  if (!plan) return null;
  for (const rotate of [false, true]) {
    const rooms = plan.map(([[roomName,type], x, y, width, depth]) => ({
      name:roomName, type, x:rotate ? y : x, y:rotate ? x : y,
      width:rotate ? depth : width, depth:rotate ? width : depth, floor:1,
    }));
    if (rooms.every(room =>
      room.x + room.width <= Number(result?.buildable_width_ft) &&
      room.y + room.depth <= Number(result?.buildable_depth_ft) &&
      (!result?.traced_polygon || roomInsideTrace(room, result.traced_polygon)))) {
      return rooms;
    }
  }
  return null;
}
