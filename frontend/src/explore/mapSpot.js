export function mapSpot(latitude, longitude) {
  if (!String(latitude ?? "").trim() || !String(longitude ?? "").trim()) return null;
  const lat = Number(latitude);
  const lng = Number(longitude);
  return Math.abs(lat) <= 90 && Math.abs(lng) <= 180 ? { lat, lng } : null;
}

export function pinError(error) {
  if (["out_of_area", "out_of_coverage"].includes(error?.code)) {
    return "This point is outside valuation coverage.";
  }
  return error?.kind === "offline" ? "The valuation service is offline." : "Could not estimate this point. Try again.";
}
