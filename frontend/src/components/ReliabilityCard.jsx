import React from "react";
import EvidenceBadge from "./EvidenceBadge";
import { resolveEvidenceKindFromProvenance } from "../utils/sourceProvenance";

const RELIABILITY_NOTE =
  "Reflects how much similar data supports this estimate, not a guarantee of accuracy. Comparables come from the synthetic training dataset.";

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

function formatWhole(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 0,
  });
}

function levelClassName(level) {
  const norm = String(level || "").toLowerCase();
  if (norm === "high") return "reliability-chip reliability-chip-high";
  if (norm === "low") return "reliability-chip reliability-chip-low";
  return "reliability-chip reliability-chip-medium";
}

export default function ReliabilityCard({
  reliability = null,
  comparables = null,
  predictedPrice = null,
}) {
  if (!reliability && !comparables) {
    return null;
  }

  const level = reliability?.level || "Medium";
  const reasons = Array.isArray(reliability?.reasons)
    ? reliability.reasons.slice(0, 4)
    : [];
  const items = Array.isArray(comparables?.items) ? comparables.items : [];
  const hasComparables = items.length > 0 && comparables?.median != null;

  const ratio =
    hasComparables && predictedPrice != null && Number(comparables.median) > 0
      ? Number(predictedPrice) / Number(comparables.median)
      : null;

  return (
    <div
      className="reliability-card"
      role="region"
      aria-label="Estimate reliability and comparable synthetic parcels"
    >
      <div className="reliability-header">
        <div className="evidence-inline-row">
          <h4 className="reliability-title">Estimate Reliability</h4>
          <span className={levelClassName(level)}>Reliability: {level}</span>
          {reliability?.outside_training_range && (
            <span className="reliability-chip reliability-chip-low">
              Outside training range
            </span>
          )}
          <EvidenceBadge
            kind={resolveEvidenceKindFromProvenance(reliability?.provenance)}
            sourceNote="Rule-based reliability score from comparable support, agreement, dispersion, training range, conformal width, and calibration slice size"
          />
        </div>
      </div>

      {reasons.length > 0 && (
        <ul className="reliability-reasons">
          {reasons.map((reason, idx) => (
            <li key={`${idx}-${reason}`}>{reason}</li>
          ))}
        </ul>
      )}

      <p className="reliability-note">{RELIABILITY_NOTE}</p>

      <div className="comparables-section">
        <div className="comparables-header">
          <div className="evidence-inline-row">
            <h5 className="comparables-title">
              Comparable Parcels ({items.length})
            </h5>
            <EvidenceBadge
              kind={resolveEvidenceKindFromProvenance(items[0]?.provenance)}
              sourceNote="Comparable parcels selected from the dataset supporting this estimate"
            />
            {comparables?.relaxed_land_type && (
              <span className="override-chip">Land type filter relaxed</span>
            )}
          </div>
        </div>

        {!hasComparables ? (
          <p className="muted-note reliability-empty">
            Not enough comparable parcels for this combination.
          </p>
        ) : (
          <>
            <p className="comparables-summary">
              Comparable median <strong>₹{formatInr(comparables.median)}/sq ft</strong>{" "}
              (range ₹{formatInr(comparables.min)}–₹{formatInr(comparables.max)})
              {ratio != null && (
                <>
                  ; model estimate is <strong>{ratio.toFixed(2)}x</strong> the comparable median.
                </>
              )}
            </p>

            <div className="reliability-table-wrap">
              <table className="data-table comparables-table">
                <thead>
                  <tr>
                    <th>Locality</th>
                    <th>Land Type</th>
                    <th className="num-col">Area (sq ft)</th>
                    <th className="num-col">Road (ft)</th>
                    <th className="num-col">Price / sq ft</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((item) => (
                    <tr key={item.parcel_id}>
                      <td>
                        <span className="locality-cell">
                          <span
                            className={`locality-dot ${
                              item.same_locality
                                ? "locality-dot-same"
                                : "locality-dot-other"
                            }`}
                            title={
                              item.same_locality
                                ? "Same locality"
                                : "Different locality"
                            }
                            aria-hidden="true"
                          />
                          <span>{item.locality_name}</span>
                          <span className="sr-only">
                            {item.same_locality
                              ? " (same locality)"
                              : " (different locality)"}
                          </span>
                        </span>
                      </td>
                      <td className="land-type-cell">{item.land_type}</td>
                      <td className="num-col">{formatWhole(item.area_sqft)}</td>
                      <td className="num-col">{formatWhole(item.road_width_ft)}</td>
                      <td className="num-col">₹{formatInr(item.price_per_sqft)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </div>
    </div>
  );
}
