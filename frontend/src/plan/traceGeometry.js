/** Geometry for user-traced plots. Coordinates are in feet unless noted. */
export function scaleFromPoints(first, second, distanceFt) {
  const pixels = Math.hypot(second.x - first.x, second.y - first.y);
  const distance = Number(distanceFt);
  if (!Number.isFinite(pixels) || pixels <= 0 || !Number.isFinite(distance) || distance <= 0) return null;
  return distance / pixels;
}

export function polygonArea(points) {
  if (points.length < 3) return 0;
  return Math.abs(points.reduce((sum, point, index) => {
    const next = points[(index + 1) % points.length];
    return sum + point.x * next.y - next.x * point.y;
  }, 0)) / 2;
}

function orientation(a, b, c) {
  const cross = (b.x - a.x) * (c.y - a.y) - (b.y - a.y) * (c.x - a.x);
  return Math.abs(cross) < 1e-9 ? 0 : Math.sign(cross);
}

function onSegment(a, b, p) {
  return orientation(a, b, p) === 0 && p.x >= Math.min(a.x, b.x) - 1e-9 &&
    p.x <= Math.max(a.x, b.x) + 1e-9 && p.y >= Math.min(a.y, b.y) - 1e-9 &&
    p.y <= Math.max(a.y, b.y) + 1e-9;
}

export function segmentsIntersect(a, b, c, d) {
  const o1 = orientation(a, b, c), o2 = orientation(a, b, d);
  const o3 = orientation(c, d, a), o4 = orientation(c, d, b);
  return (o1 * o2 < 0 && o3 * o4 < 0) || onSegment(a, b, c) ||
    onSegment(a, b, d) || onSegment(c, d, a) || onSegment(c, d, b);
}

export function isSimplePolygon(points) {
  if (points.length < 3 || polygonArea(points) < 1e-9) return false;
  for (let i = 0; i < points.length; i++) {
    const a = points[i], b = points[(i + 1) % points.length];
    if (![a.x, a.y].every(Number.isFinite) || Math.hypot(a.x - b.x, a.y - b.y) < 1e-9) return false;
    for (let j = i + 1; j < points.length; j++) {
      if (j === i + 1 || (i === 0 && j === points.length - 1)) continue;
      if (segmentsIntersect(a, b, points[j], points[(j + 1) % points.length])) return false;
    }
  }
  return true;
}

export function pointInPolygon(point, polygon) {
  if (!isSimplePolygon(polygon)) return false;
  let inside = false;
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const a = polygon[j], b = polygon[i];
    if (onSegment(a, b, point)) return true;
    if ((a.y > point.y) !== (b.y > point.y) &&
        point.x < (b.x - a.x) * (point.y - a.y) / (b.y - a.y) + a.x) inside = !inside;
  }
  return inside;
}

export function itemCorners(item) {
  const angle = item.rotation * Math.PI / 180;
  const cos = Math.cos(angle), sin = Math.sin(angle);
  return [[-1, -1], [1, -1], [1, 1], [-1, 1]].map(([dx, dy]) => ({
    x: item.x + dx * item.width / 2 * cos - dy * item.depth / 2 * sin,
    y: item.y + dx * item.width / 2 * sin + dy * item.depth / 2 * cos,
  }));
}

export function itemInsidePolygon(item, polygon) {
  const corners = itemCorners(item);
  if (!corners.every(point => pointInPolygon(point, polygon))) return false;
  // A concave boundary may cross an item edge despite all four corners being inside.
  for (let i = 0; i < corners.length; i++) {
    const a = corners[i], b = corners[(i + 1) % corners.length];
    for (let j = 0; j < polygon.length; j++) {
      const c = polygon[j], d = polygon[(j + 1) % polygon.length];
      if (orientation(a, b, c) * orientation(a, b, d) < 0 &&
          orientation(c, d, a) * orientation(c, d, b) < 0) return false;
    }
  }
  return true;
}

/** Translate a traced plot into the room editor's feet-based coordinate frame. */
export function traceToEditor(points) {
  if (!isSimplePolygon(points)) return null;
  const minX = Math.min(...points.map(point => point.x));
  const minY = Math.min(...points.map(point => point.y));
  const maxX = Math.max(...points.map(point => point.x));
  const maxY = Math.max(...points.map(point => point.y));
  return {
    origin: { x: minX, y: minY },
    width: maxX - minX,
    depth: maxY - minY,
    polygon: points.map(point => ({ x: point.x - minX, y: point.y - minY })),
  };
}

/** Room coordinates use the top-left corner, unlike site item centres. */
export function roomInsideTrace(room, polygon) {
  if (![room.x, room.y, room.width, room.depth].every(Number.isFinite) ||
      room.width <= 0 || room.depth <= 0) return false;
  return itemInsidePolygon({ x: room.x + room.width / 2, y: room.y + room.depth / 2,
    width: room.width, depth: room.depth, rotation: 0 }, polygon);
}
