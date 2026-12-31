const rad = Math.PI / 180;

// Local solar noon is 12:00. The plan's right and bottom are +X and +Z.
// Rotate east and north together by the user's clockwise bearing from plan top.
export function sunDirection(latitude, day, minutes, bearing) {
  if (!Number.isFinite(latitude) || Math.abs(latitude) > 90 ||
      bearing == null || String(bearing).trim() === "" || !(bearing >= 0 && bearing < 360)) return null;
  const lat = latitude * rad;
  const declination = 23.44 * rad * Math.sin(2 * Math.PI * (day - 81) / 365);
  const hour = (minutes / 60 - 12) * 15 * rad;
  const theta = bearing * rad;
  const meridian = Math.cos(declination) * Math.cos(hour);
  const east = -Math.cos(declination) * Math.sin(hour);
  const north = Math.cos(lat) * Math.sin(declination) - Math.sin(lat) * meridian;
  return {
    x: east * Math.cos(theta) + north * Math.sin(theta),
    y: Math.sin(lat) * Math.sin(declination) + Math.cos(lat) * meridian,
    z: east * Math.sin(theta) - north * Math.cos(theta),
  };
}
