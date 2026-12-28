export const sides = ["north", "south", "west", "east"];
export function wall(r, side) {
  const vertical = side === "west" || side === "east";
  const sign = side === "west" || side === "north" ? -1 : 1;
  return {
    vertical, sign, start: vertical ? r.y : r.x, length: vertical ? r.depth : r.width,
    edge: vertical ? r.x + (sign > 0 ? r.width : 0) : r.y + (sign > 0 ? r.depth : 0),
  };
}

// Feet, measured from the west or north end. A shared door belongs to one
// room and cuts both halves of the partition in one operation.
export function inspect(rooms, r, o, skip = o) {
  const error = (message) => ({ error: message });
  if (!o || !["door", "window"].includes(o.type) || !sides.includes(o.side) ||
      Object.keys(o).some(k => !["type", "side", "position", "width"].includes(k)) ||
      !Number.isFinite(o.position) || !Number.isFinite(o.width) || o.width < 1)
    return error("Choose a door or window, a wall and a width of at least 1 ft.");
  const a = wall(r, o.side);
  const start = a.start + o.position, end = start + o.width;
  if (o.position < .5 || o.position + o.width > a.length - .5 || Math.min(r.width,r.depth) < 1)
    return error("Leave at least 0.5 ft at both ends of the wall.");
  let shared = false;
  let clearance = Infinity;
  for (const other of rooms) {
    if (other.floor !== r.floor) continue;
    if (other.id !== r.id) {
      const b = wall(other, o.side);
      const near = a.vertical ? other.x : other.y;
      const far = near + (a.vertical ? other.width : other.depth);
      const gap = a.sign > 0 ? near - a.edge : a.edge - far;
      if (start < b.start + b.length && end > b.start && (a.sign > 0 ? far > a.edge : near < a.edge)) {
        clearance = Math.min(clearance, gap);
        if (gap <= 1e-6) {
          if (shared || gap < -1e-6 || o.type !== "door" || start < b.start + .5 || end > b.start + b.length - .5 ||
              Math.min(other.width,other.depth) < 1)
            return error("This opening is blocked by another room. Only a door fully within a shared wall can connect rooms.");
          shared = true;
        }
      }
    }
    for (const p of other.openings || []) {
      if (!p || p === skip) continue;
      const b = wall(other, p.side);
      if (a.vertical === b.vertical && Math.abs(a.edge - b.edge) < 1e-6 &&
          start < b.start + p.position + p.width + .25 && end + .25 > b.start + p.position)
        return error("Leave 0.25 ft between openings.");
    }
  }
  return { shared, clearance };
}

export function openingError(rooms) {
  for (const room of rooms) {
    for (const item of room.openings || []) {
      const { error } = inspect(rooms, room, item);
      if (error) return "Floor " + room.floor + ", " + room.name + ". " + error;
    }
  }
  return "";
}

export function typical(rooms, road) {
  const plan = rooms.map(r => ({ ...r, openings: [...(r.openings || [])] }));
  const distance = r => -wall(r, road).edge * wall(r, road).sign;
  const ground = plan.filter(r => r.floor === 1).sort((a,b) => distance(a) - distance(b));
  function add(room, side, type, width, entry = false) {
    const { length } = wall(room, side);
    if (room.openings.some(p => p.side === side && p.type === type &&
        (!entry || inspect(plan,room,p).clearance === Infinity))) return false;
    const middle = (length - width) / 2;
    // Bounded search even for unusually large imported dimensions.
    const positions = [middle, .5, length - width - .5];
    for (let i = .5; i < Math.min(middle, 50); i += .5) positions.push(middle-i,middle+i);
    for (const position of positions) {
      const o = { type, side, position, width };
      const result = inspect(plan, room, o);
      if (result.error || result.shared || (entry && result.clearance !== Infinity)) continue;
      room.openings.push(o);
      return true;
    }
    return false;
  }
  const hasEntry = ground.some(r => r.openings.some(o => o.side === road && o.type === "door" &&
    inspect(plan,r,o).clearance === Infinity));
  const entry = hasEntry || ground.some(r => add(r, road, "door", 3.5, true));
  for (const room of plan) for (const side of sides) {
    if (!add(room, side, "window", 4)) add(room, side, "window", 2.5);
  }
  return { plan, entry };
}
