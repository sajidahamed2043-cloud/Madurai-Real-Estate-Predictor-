export function canWalkTo(level, x, z, margin = 0.16) {
  if (!level) return false;
  const inRoom = level.rectangles.some((r, i) => !level.floorRooms[i].hasIssue &&
    x >= r.x + margin && x <= r.x + r.w - margin &&
    z >= r.z + margin && z <= r.z + r.d - margin);
  const hitsWall = level.walls.some(r =>
    x >= r.x - margin && x <= r.x + r.w + margin &&
    z >= r.z - margin && z <= r.z + r.d + margin);
  return inRoom && !hitsWall;
}

export function startWalk(storeys) {
  return walkRooms(storeys)[0] ?? null;
}

export function walkRooms(storeys) {
  const entries = [];
  for (const [floor, level] of storeys.entries()) {
    for (const [index, room] of level.rectangles.entries()) {
      const x = room.x + room.w / 2;
      const z = room.z + room.d / 2;
      if (canWalkTo(level, x, z) && !level.floorRooms[index].hasIssue)
        entries.push({ x, z, floor, angle: 0, name: level.floorRooms[index].name });
    }
  }
  return entries;
}

export function walkStep(level, position, action) {
  if (action === "left" || action === "right") {
    return { ...position, angle: position.angle + (action === "right" ? -1 : 1) * Math.PI / 12 };
  }
  const sign = action === "forward" ? 1 : -1;
  let next = position;
  for (let i = 0; i < 6; i++) {
    const x = next.x + sign * 0.04 * Math.sin(position.angle);
    const z = next.z + sign * 0.04 * Math.cos(position.angle);
    if (!canWalkTo(level, x, z)) break;
    next = { ...position, x, z };
  }
  return next;
}
