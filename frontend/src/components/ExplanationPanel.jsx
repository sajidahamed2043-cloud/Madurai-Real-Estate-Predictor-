import React, { useState } from "react";
import { checkFairPrice } from "../api/client";
import { useParcelLocationForm } from "../hooks/useParcelLocationForm";
import EvidenceBadge from "./EvidenceBadge";
import ParcelLocationInputs from "./ParcelLocationInputs";

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export default function ExplanationPanel({ localities = [] }) {
  const formState = useParcelLocationForm(localities);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  async function handleExplain(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const payload = {
        ...formState.buildPredictPayload(),
        // Backend exposes per-parcel SHAP contributions via /api/v1/valuation/fair-price
        asking_price_per_sqft: 8000,
        tolerance_pct: 10,
      };
      const res = await checkFairPrice(payload);
      setResult(res);
    } catch (err) {
      setResult(null);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const sortedContributions = result
    ? [...result.explanation].sort((a, b) => Math.abs(b.effect) - Math.abs(a.effect))
    : [];
  const maxAbsEffect = sortedContributions.reduce(
    (max, item) => Math.max(max, Math.abs(item.effect)),
    1
  );

  return (
    <section className="panel-card">
      <div className="panel-header">
        <h2>Per-Parcel SHAP Explanation</h2>
        <span className="demo-chip">Synthetic demo data only</span>
      </div>
      <p className="muted-note">
        Uses <code>POST /api/v1/valuation/fair-price</code> to retrieve the LightGBM TreeExplainer
        top feature contributions for this parcel (all 29 features auto-populated from location).
      </p>

      <form onSubmit={handleExplain} className="panel-form">
        <ParcelLocationInputs localities={localities} formState={formState} />

        <div className="form-actions">
          <button
            type="submit"
            className="btn-primary"
            disabled={loading || formState.contextLoading}
          >
            {loading ? "Computing SHAP..." : "Explain Parcel (SHAP)"}
          </button>
        </div>
      </form>

      {error && <div className="alert-error">{error}</div>}

      {result && (
        <div className="result-box">
          <div className="metric-grid">
            <div className="metric-card">
              <div className="metric-label">Base Value</div>
              <div className="metric-value metric-muted">
                Not returned by /api/v1/valuation/fair-price
              </div>
            </div>
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>Predicted Price / sq ft</span>
                <EvidenceBadge
                  kind="ml_estimate"
                  sourceNote="LightGBM without locality name, trained on synthetic parcels; SHAP TreeExplainer breakdown"
                />
              </div>
              <div className="metric-value">
                ₹{formatInr(result.predicted_price_per_sqft)}
              </div>
            </div>
          </div>

          <div className="table-wrap">
            <table className="data-table">
              <thead>
                <tr>
                  <th>Feature</th>
                  <th>Value</th>
                  <th>SHAP Effect (₹/sq ft)</th>
                  <th>Magnitude</th>
                  <th>Explanation</th>
                </tr>
              </thead>
              <tbody>
                {sortedContributions.map((item) => {
                  const pct = Math.round((Math.abs(item.effect) / maxAbsEffect) * 100);
                  const isPos = item.effect >= 0;
                  return (
                    <tr key={item.feature}>
                      <td>
                        <code>{item.feature}</code>
                      </td>
                      <td>{String(item.value)}</td>
                      <td className={isPos ? "effect-pos" : "effect-neg"}>
                        {isPos ? "+" : ""}
                        {formatInr(item.effect)}
                      </td>
                      <td>
                        <div className="bar-track">
                          <div
                            className={`bar-fill ${isPos ? "bar-pos" : "bar-neg"}`}
                            style={{ width: `${pct}%` }}
                          />
                        </div>
                      </td>
                      <td>{item.sentence}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        </div>
      )}
    </section>
  );
}
