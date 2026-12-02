import React from "react";

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export default function SidePanelLocality({ locality, onClose }) {
  if (!locality) {
    return null;
  }

  const urbanRural = locality.urban_rural || null;
  const hasAvgPrice =
    locality.avg_price_per_sqft != null && !Number.isNaN(Number(locality.avg_price_per_sqft));

  return (
    <aside
      className="locality-side-panel"
      role="region"
      aria-label={`Locality details for ${locality.locality_name}`}
    >
      <div className="side-panel-header">
        <div>
          <h3 className="side-panel-title">{locality.locality_name}</h3>
          <p className="side-panel-subtitle">Madurai Micro-Market Summary</p>
        </div>
        <button
          type="button"
          className="side-panel-close"
          onClick={onClose}
          aria-label="Close locality details"
        >
          ×
        </button>
      </div>

      <div className="side-panel-badges">
        {urbanRural ? (
          <span className={`classification-badge classification-${urbanRural}`}>
            {urbanRural.toUpperCase()}
          </span>
        ) : (
          <span className="classification-badge classification-unknown">
            CLASSIFICATION UNAVAILABLE
          </span>
        )}
        <span className="zone-chip">Zone: {locality.zone_type}</span>
      </div>

      <div className="side-panel-metrics">
        <div className="metric-card">
          <div className="metric-label">Current Average Rate</div>
          <div className="metric-value">
            {hasAvgPrice ? `₹${formatInr(locality.avg_price_per_sqft)} / sq ft` : "API offline"}
          </div>
        </div>

        <div className="metric-card">
          <div className="metric-label">Urban / Rural Classification</div>
          <div className="metric-value side-panel-value-sm">
            {urbanRural ? `${urbanRural} (from ${locality.zone_type})` : "Unavailable (API offline)"}
          </div>
        </div>

        <div className="metric-card">
          <div className="metric-label">Reference Coordinates</div>
          <div className="metric-value side-panel-value-sm">
            {Number(locality.latitude).toFixed(4)}° N, {Number(locality.longitude).toFixed(4)}° E
          </div>
        </div>
      </div>

      <p className="muted-note" style={{ marginTop: "1rem" }}>
        Average rate aggregated from synthetic demo parcel dataset; urban/rural classification is
        derived server-side from <code>zone_type</code>.
      </p>
    </aside>
  );
}
