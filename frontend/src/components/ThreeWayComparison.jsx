import React from "react";
import EvidenceBadge from "./EvidenceBadge";
import { resolveGuidelineEvidenceKind } from "../utils/sourceProvenance";

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export default function ThreeWayComparison({
  guideline = null,
  askingPrice = null,
  predictedPrice = null,
  interval80Low = null,
  interval80High = null,
}) {
  if (!guideline || !guideline.available) {
    return (
      <div className="three-way-box" role="region" aria-label="Three-way price comparison">
        <div className="three-way-header">
          <h4 className="three-way-title">Three-Way Comparison (Guideline · Asking · ML Estimate)</h4>
        </div>
        <p className="muted-note" style={{ margin: 0 }}>
          {guideline?.note || "Guideline value not loaded for this locality."}
        </p>
      </div>
    );
  }

  const gMedian = Number(guideline.median);
  const aVal = Number(askingPrice);
  const pVal = Number(predictedPrice);
  const maxVal = Math.max(gMedian, aVal, pVal, 1);

  const gPct = Math.max(2, Math.round((gMedian / maxVal) * 100));
  const aPct = Math.max(2, Math.round((aVal / maxVal) * 100));
  const pPct = Math.max(2, Math.round((pVal / maxVal) * 100));

  const guidelineBadgeKind = resolveGuidelineEvidenceKind(guideline);
  const ratios = guideline.ratios || {};

  return (
    <div className="three-way-box" role="region" aria-label="Three-way price comparison">
      <div className="three-way-header">
        <h4 className="three-way-title">Three-Way Comparison (₹ / sq ft)</h4>
        <div className="evidence-inline-row">
          {guideline.fallback_land_type_used && (
            <span className="override-chip">Using all land types for this locality</span>
          )}
          {guideline.low_support && (
            <span className="override-chip">
              Low support ({guideline.count} record)
            </span>
          )}
        </div>
      </div>

      <div className="three-way-rows">
        <div className="three-way-row">
          <div className="three-way-row-top">
            <span className="evidence-inline-row">
              <strong>Guideline (median)</strong>
              <EvidenceBadge
                kind={guidelineBadgeKind}
                date={guideline.as_of_date || ""}
                sourceNote={`Median of ${guideline.count} street record(s), range ₹${formatInr(guideline.min)}–₹${formatInr(guideline.max)} / sq ft`}
              />
            </span>
            <span className="three-way-val">
              ₹{formatInr(gMedian)}
              {guideline.min != null && guideline.max != null && guideline.count > 1 && (
                <span className="three-way-sub">
                  {" "}
                  (₹{formatInr(guideline.min)}–₹{formatInr(guideline.max)})
                </span>
              )}
            </span>
          </div>
          <div className="three-way-track">
            <div className="three-way-fill three-way-fill-guideline" style={{ width: `${gPct}%` }} />
          </div>
        </div>

        <div className="three-way-row">
          <div className="three-way-row-top">
            <span className="evidence-inline-row">
              <strong>Asking price</strong>
              <EvidenceBadge kind="user_entered" />
            </span>
            <span className="three-way-val">₹{formatInr(aVal)}</span>
          </div>
          <div className="three-way-track">
            <div className="three-way-fill three-way-fill-asking" style={{ width: `${aPct}%` }} />
          </div>
        </div>

        <div className="three-way-row">
          <div className="three-way-row-top">
            <span className="evidence-inline-row">
              <strong>ML estimate</strong>
              <EvidenceBadge
                kind="ml_estimate"
                sourceNote="LightGBM without locality name, trained on synthetic parcels; ranges from split conformal calibration"
              />
            </span>
            <span className="three-way-val">
              ₹{formatInr(pVal)}
              {interval80Low != null && interval80High != null && (
                <span className="three-way-sub">
                  {" "}
                  (80%: ₹{formatInr(interval80Low)}–₹{formatInr(interval80High)})
                </span>
              )}
            </span>
          </div>
          <div className="three-way-track">
            <div className="three-way-fill three-way-fill-estimate" style={{ width: `${pPct}%` }} />
          </div>
        </div>
      </div>

      <p className="three-way-ratios">
        {ratios.asking_vs_guideline != null && (
          <span>
            Asking vs guideline: <strong>{ratios.asking_vs_guideline.toFixed(2)}x</strong>
          </span>
        )}
        {ratios.estimate_vs_guideline != null && (
          <span>
            {" · "}Estimate vs guideline: <strong>{ratios.estimate_vs_guideline.toFixed(2)}x</strong>
          </span>
        )}
        {ratios.asking_vs_estimate != null && (
          <span>
            {" · "}Asking vs estimate: <strong>{ratios.asking_vs_estimate.toFixed(2)}x</strong>
          </span>
        )}
      </p>

      {guideline.note && (
        <p className="muted-note" style={{ marginTop: "0.25rem", marginBottom: 0 }}>
          {guideline.note}
        </p>
      )}
    </div>
  );
}
