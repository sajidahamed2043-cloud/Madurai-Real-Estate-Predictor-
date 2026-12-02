import React, { useState } from "react";
import { DEFAULT_PARCEL_FEATURES, checkFairPrice } from "../api/client";

const ZONE_OPTIONS = ["core", "developed", "developing", "peripheral"];
const LAND_TYPE_OPTIONS = ["residential", "commercial", "agricultural"];

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export default function ExplanationPanel({ localities = [] }) {
  const [form, setForm] = useState({ ...DEFAULT_PARCEL_FEATURES });
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  function handleChange(field, value) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  async function handleExplain(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const payload = {
        ...form,
        area_sqft: parseFloat(form.area_sqft),
        road_width_ft: parseFloat(form.road_width_ft),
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
        top feature contributions for this parcel.
      </p>

      <form onSubmit={handleExplain} className="panel-form">
        <div className="form-grid">
          <label className="form-field">
            <span>Locality</span>
            {localities.length > 0 ? (
              <select
                value={form.locality_name}
                onChange={(e) => handleChange("locality_name", e.target.value)}
              >
                {localities.map((loc) => (
                  <option key={loc.locality_id} value={loc.locality_name}>
                    {loc.locality_name}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="text"
                value={form.locality_name}
                onChange={(e) => handleChange("locality_name", e.target.value)}
                required
              />
            )}
          </label>

          <label className="form-field">
            <span>Zone Type</span>
            <select
              value={form.zone_type}
              onChange={(e) => handleChange("zone_type", e.target.value)}
            >
              {ZONE_OPTIONS.map((z) => (
                <option key={z} value={z}>
                  {z}
                </option>
              ))}
            </select>
          </label>

          <label className="form-field">
            <span>Land Type</span>
            <select
              value={form.land_type}
              onChange={(e) => handleChange("land_type", e.target.value)}
            >
              {LAND_TYPE_OPTIONS.map((lt) => (
                <option key={lt} value={lt}>
                  {lt}
                </option>
              ))}
            </select>
          </label>

          <label className="form-field">
            <span>Plot Area (sq ft)</span>
            <input
              type="number"
              step="any"
              value={form.area_sqft}
              onChange={(e) => handleChange("area_sqft", e.target.value)}
              required
            />
          </label>

          <label className="form-field">
            <span>Road Width (ft)</span>
            <input
              type="number"
              step="any"
              value={form.road_width_ft}
              onChange={(e) => handleChange("road_width_ft", e.target.value)}
              required
            />
          </label>
        </div>

        <div className="form-actions">
          <button type="submit" className="btn-primary" disabled={loading}>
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
              <div className="metric-label">Predicted Price / sq ft</div>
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
