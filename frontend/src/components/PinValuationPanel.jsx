import React, { useEffect, useState } from "react";
import { valuatePin } from "../api/client";
import EvidenceBadge from "./EvidenceBadge";
import ReliabilityCard from "./ReliabilityCard";
import ThreeWayComparison from "./ThreeWayComparison";

const LAND_TYPES = ["residential", "commercial", "agricultural"];

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

function formatVerdictLabel(verdict) {
  return String(verdict || "").replace(/_/g, " ").toUpperCase();
}

function haversineKm(lat1, lon1, lat2, lon2) {
  const toRad = (deg) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 6371.0 * 2 * Math.atan2(Math.sqrt(a), Math.sqrt(Math.max(0, 1 - a)));
}

export default function PinValuationPanel({ pinCoords, localities = [], onClearPin = null }) {
  const [landType, setLandType] = useState("residential");
  const [areaSqft, setAreaSqft] = useState("1500");
  const [roadWidthFt, setRoadWidthFt] = useState("");
  const [askingPrice, setAskingPrice] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [isOutOfArea, setIsOutOfArea] = useState(false);
  const [result, setResult] = useState(null);

  useEffect(() => {
    setResult(null);
    setError("");
    setIsOutOfArea(false);
  }, [pinCoords?.lat, pinCoords?.lng]);

  if (!pinCoords) {
    return null;
  }

  let previewNearest = null;
  if (localities.length > 0) {
    let bestDist = Infinity;
    for (const loc of localities) {
      const d = haversineKm(pinCoords.lat, pinCoords.lng, loc.latitude, loc.longitude);
      if (d < bestDist) {
        bestDist = d;
        previewNearest = { name: loc.locality_name, distanceKm: d };
      }
    }
  }

  async function handleSubmit(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    setIsOutOfArea(false);
    try {
      const payload = {
        lat: pinCoords.lat,
        lng: pinCoords.lng,
        land_type: landType,
        area_sqft: parseFloat(areaSqft),
      };
      if (roadWidthFt.trim() !== "") {
        payload.road_width_ft = parseFloat(roadWidthFt);
      }
      if (askingPrice.trim() !== "") {
        payload.asking_price = parseFloat(askingPrice);
      }
      const res = await valuatePin(payload);
      setResult(res);
    } catch (err) {
      setResult(null);
      if (err?.code === "out_of_area" || err?.code === "out_of_coverage") {
        setIsOutOfArea(true);
        setError(
          err.detail ||
            (err.code === "out_of_coverage"
              ? "This point is too far from the localities the model covers to give a meaningful estimate."
              : "Selected point is outside the supported Madurai coverage area. Drop a pin inside Madurai.")
        );
      } else {
        setError(err?.message || "Could not valuate this point.");
      }
    } finally {
      setLoading(false);
    }
  }

  const displayLocality = result?.pin
    ? `${result.pin.assigned_locality} (${result.pin.distance_km.toFixed(2)} km from centroid)`
    : previewNearest
    ? `Nearest: ${previewNearest.name} (~${previewNearest.distanceKm.toFixed(2)} km)`
    : "Resolving nearest locality...";

  const displayLat = result?.pin ? result.pin.lat_rounded : Number(pinCoords.lat).toFixed(3);
  const displayLng = result?.pin ? result.pin.lng_rounded : Number(pinCoords.lng).toFixed(3);

  return (
    <section
      className="panel-card pin-valuation-panel"
      role="region"
      aria-label="Valuate selected map point"
    >
      <div className="panel-header">
        <div>
          <h3 className="subsection-title" style={{ margin: 0 }}>
            Valuate Selected Point ({displayLat}° N, {displayLng}° E)
          </h3>
          <p className="muted-note" style={{ margin: "0.2rem 0 0" }}>
            {displayLocality}
          </p>
        </div>
        {onClearPin && (
          <button type="button" className="btn-secondary" onClick={onClearPin}>
            Clear pin
          </button>
        )}
      </div>

      <form onSubmit={handleSubmit} className="panel-form">
        <div className="form-grid">
          <label className="form-field">
            <span>Land Type</span>
            <select value={landType} onChange={(e) => setLandType(e.target.value)}>
              {LAND_TYPES.map((lt) => (
                <option key={lt} value={lt}>
                  {lt}
                </option>
              ))}
            </select>
          </label>
          <label className="form-field">
            <span>Area (sq ft)</span>
            <input
              type="number"
              step="any"
              min="1"
              value={areaSqft}
              onChange={(e) => setAreaSqft(e.target.value)}
              required
            />
          </label>
          <label className="form-field">
            <span>Road Width in ft (optional)</span>
            <input
              type="number"
              step="any"
              min="1"
              placeholder="Default 30 ft"
              value={roadWidthFt}
              onChange={(e) => setRoadWidthFt(e.target.value)}
            />
          </label>
          <label className="form-field">
            <span>Asking Price ₹/sq ft (optional)</span>
            <input
              type="number"
              step="any"
              min="1"
              placeholder="For fair-price check"
              value={askingPrice}
              onChange={(e) => setAskingPrice(e.target.value)}
            />
          </label>
        </div>
        <div className="form-actions">
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? "Valuating point..." : "Valuate this point"}
          </button>
        </div>
      </form>

      {error && (
        <div className={isOutOfArea ? "warning-callout" : "alert-error"} role="alert">
          {isOutOfArea && <strong>Outside coverage area: </strong>}
          {error}
        </div>
      )}

      {result && (
        <div className="result-box">
          {result.pin.far_from_known_localities && (
            <div className="warning-callout" role="status">
              <strong>Far from covered localities:</strong> This point is{" "}
              {result.pin.distance_km.toFixed(2)} km from the nearest covered locality centroid (
              {result.pin.assigned_locality}). Reliability is capped at Medium.
            </div>
          )}

          {result.verdict && (
            <div className="verdict-row" style={{ marginBottom: "0.6rem" }}>
              <span className={`verdict-badge verdict-${result.verdict}`}>
                {formatVerdictLabel(result.verdict)}
              </span>
              <EvidenceBadge
                kind="rule_based"
                sourceNote="Graded verdict derived from split conformal 80% and 90% interval boundaries"
              />
              <span className="verdict-meta">
                Asking: ₹{formatInr(result.asking_price_per_sqft)} / sq ft | Gap:{" "}
                {result.price_gap_pct > 0 ? "+" : ""}
                {result.price_gap_pct}%
              </span>
            </div>
          )}

          <div className="metric-grid">
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>Predicted Price / sq ft</span>
                <EvidenceBadge
                  kind="ml_estimate"
                  sourceNote="LightGBM without locality name, features derived from pin coordinates"
                />
              </div>
              <div className="metric-value">₹{formatInr(result.predicted_price_per_sqft)}</div>
            </div>
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>80% Typical Range</span>
                <EvidenceBadge kind="ml_estimate" />
              </div>
              <div className="metric-value side-panel-value-sm">
                ₹{formatInr(result.interval_80_low)} – ₹{formatInr(result.interval_80_high)} / sq ft
              </div>
            </div>
            {result.interval_90_low != null && result.interval_90_high != null && (
              <div className="metric-card">
                <div className="metric-label evidence-inline-row">
                  <span>90% Wider Range</span>
                  <EvidenceBadge kind="ml_estimate" />
                </div>
                <div className="metric-value side-panel-value-sm">
                  ₹{formatInr(result.interval_90_low)} – ₹{formatInr(result.interval_90_high)} / sq ft
                </div>
              </div>
            )}
          </div>

          {result.asking_price_per_sqft != null && (
            <ThreeWayComparison
              guideline={result.guideline}
              askingPrice={result.asking_price_per_sqft}
              predictedPrice={result.predicted_price_per_sqft}
              interval80Low={result.interval_80_low}
              interval80High={result.interval_80_high}
            />
          )}

          <ReliabilityCard
            reliability={result.reliability}
            comparables={result.comparables}
            predictedPrice={result.predicted_price_per_sqft}
          />

          {result.derived_context && (
            <div className="pin-derived-box">
              <div className="evidence-inline-row" style={{ marginBottom: "0.4rem" }}>
                <h4 className="comparables-title" style={{ margin: 0 }}>
                  Auto-Derived Coordinate Context
                </h4>
                <EvidenceBadge
                  kind={result.derived_context.provenance?.landmarks || "synthetic"}
                  label="Landmark distances (reference)"
                />
                <EvidenceBadge
                  kind={result.derived_context.provenance?.project_snapshot || "seeded_project"}
                  label={`Project snapshot (${result.derived_context.project_snapshot.as_of_date})`}
                />
              </div>

              <p className="muted-note" style={{ margin: "0 0 0.4rem" }}>
                Nearest snapshot project:{" "}
                <strong>{result.derived_context.project_snapshot.nearest_project_name}</strong> (
                {result.derived_context.project_snapshot.nearest_project_category},{" "}
                {result.derived_context.project_snapshot.nearest_project_distance_km} km) ·{" "}
                {result.derived_context.project_snapshot.project_count_within_3km} within 3 km ·{" "}
                {result.derived_context.project_snapshot.project_count_within_5km} within 5 km.
              </p>

              <div className="pin-landmarks-grid">
                {Object.entries(result.derived_context.nearest_landmarks || {}).map(
                  ([key, lm]) => (
                    <div key={key} className="pin-landmark-chip">
                      <span className="pin-landmark-key">{key.replace(/_/g, " ")}:</span>{" "}
                      <strong>{lm.distance_km} km</strong>{" "}
                      <span className="muted-note">({lm.name})</span>
                    </div>
                  )
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}
