import React, { useState } from "react";
import { comparePlots } from "../api/client";
import { MADURAI_LOCALITIES } from "../data/localities";
import ErrorNotice from "./ErrorNotice";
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

function formatSignedInr(value) {
  const num = Number(value);
  const sign = num > 0 ? "+" : num < 0 ? "−" : "";
  return `${sign}₹${formatInr(Math.abs(num))}`;
}

function defaultPlotState(localityId, landType = "residential", area = "1500") {
  return {
    localityId: String(localityId),
    landType,
    areaSqft: area,
    roadWidthFt: "",
    askingPrice: "",
  };
}

function PlotInputColumn({ title, state, onChange, localities, plotError }) {
  return (
    <fieldset className="compare-input-col">
      <legend className="compare-col-legend">{title}</legend>
      {plotError && (
        <div className="alert-error" role="alert" style={{ marginBottom: "0.5rem" }}>
          {plotError}
        </div>
      )}
      <div className="compare-fields-stack">
        <label className="form-field">
          <span>Locality</span>
          <select
            value={state.localityId}
            onChange={(e) => onChange({ ...state, localityId: e.target.value })}
            required
          >
            {localities.map((loc) => (
              <option key={loc.locality_id} value={String(loc.locality_id)}>
                {loc.locality_id} — {loc.locality_name}
              </option>
            ))}
          </select>
        </label>
        <label className="form-field">
          <span>Land Type</span>
          <select
            value={state.landType}
            onChange={(e) => onChange({ ...state, landType: e.target.value })}
          >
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
            value={state.areaSqft}
            onChange={(e) => onChange({ ...state, areaSqft: e.target.value })}
            required
          />
        </label>
        <label className="form-field">
          <span>Road Width in ft (optional)</span>
          <input
            type="number"
            step="any"
            min="1"
            placeholder="Typical for locality"
            value={state.roadWidthFt}
            onChange={(e) => onChange({ ...state, roadWidthFt: e.target.value })}
          />
        </label>
        <label className="form-field">
          <span>Asking Price ₹/sq ft (optional)</span>
          <input
            type="number"
            step="any"
            min="1"
            placeholder="For three-way check"
            value={state.askingPrice}
            onChange={(e) => onChange({ ...state, askingPrice: e.target.value })}
          />
        </label>
      </div>
    </fieldset>
  );
}

function PlotResultCard({ title, plot }) {
  return (
    <div className="compare-result-card">
      <div className="compare-result-header">
        <h3 className="subsection-title" style={{ margin: 0 }}>
          {title}: {plot.locality_name}
        </h3>
        <span className="muted-note" style={{ margin: 0 }}>
          {plot.land_type} · {Number(plot.area_sqft).toLocaleString("en-IN")} sq ft ·{" "}
          {plot.road_width_ft} ft road
        </span>
      </div>

      <div className="metric-grid" style={{ marginTop: "0.55rem" }}>
        <div className="metric-card">
          <div className="metric-label evidence-inline-row">
            <span>Estimate / sq ft</span>
            <EvidenceBadge kind="ml_estimate" />
          </div>
          <div className="metric-value">₹{formatInr(plot.predicted_price_per_sqft)}</div>
        </div>
        <div className="metric-card">
          <div className="metric-label evidence-inline-row">
            <span>Estimated Total</span>
            <EvidenceBadge kind="ml_estimate" />
          </div>
          <div className="metric-value side-panel-value-sm">
            ₹{formatInr(plot.estimated_total_price)}
          </div>
        </div>
      </div>

      <p className="muted-note" style={{ margin: "0.45rem 0 0" }}>
        80% range: <strong>₹{formatInr(plot.interval_80_low)} – ₹{formatInr(plot.interval_80_high)}</strong>{" "}
        / sq ft
        {plot.interval_90_low != null && plot.interval_90_high != null && (
          <>
            {" "}
            · 90% range: ₹{formatInr(plot.interval_90_low)} – ₹{formatInr(plot.interval_90_high)}
          </>
        )}
      </p>

      {plot.asking_price_per_sqft != null && (
        <ThreeWayComparison
          guideline={plot.guideline}
          askingPrice={plot.asking_price_per_sqft}
          predictedPrice={plot.predicted_price_per_sqft}
          interval80Low={plot.interval_80_low}
          interval80High={plot.interval_80_high}
        />
      )}

      <ReliabilityCard
        reliability={plot.reliability}
        comparables={plot.comparables}
        predictedPrice={plot.predicted_price_per_sqft}
      />
    </div>
  );
}

export default function ComparePlotsPanel({ localities = [], localitiesError = "" }) {
  const effectiveLocalities =
    localities.length > 0
      ? localities
      : MADURAI_LOCALITIES.map((loc, idx) => ({
          locality_id: idx + 1,
          locality_name: loc.name,
        }));
  const firstId = effectiveLocalities[0]?.locality_id ?? 1;
  const secondId = effectiveLocalities[1]?.locality_id ?? firstId;

  const [plotA, setPlotA] = useState(() => defaultPlotState(firstId, "residential", "1500"));
  const [plotB, setPlotB] = useState(() => defaultPlotState(secondId, "residential", "1500"));

  const [loading, setLoading] = useState(false);
  const [generalError, setGeneralError] = useState("");
  const [plotErrors, setPlotErrors] = useState({ plot_a: "", plot_b: "" });
  const [result, setResult] = useState(null);

  function buildPayloadPlot(st) {
    const out = {
      locality_id: parseInt(st.localityId, 10),
      land_type: st.landType,
      area_sqft: parseFloat(st.areaSqft),
    };
    if (st.roadWidthFt.trim() !== "") {
      out.road_width_ft = parseFloat(st.roadWidthFt);
    }
    if (st.askingPrice.trim() !== "") {
      out.asking_price = parseFloat(st.askingPrice);
    }
    return out;
  }

  async function handleCompare(e) {
    e.preventDefault();
    setLoading(true);
    setGeneralError("");
    setPlotErrors({ plot_a: "", plot_b: "" });
    try {
      const res = await comparePlots({
        plot_a: buildPayloadPlot(plotA),
        plot_b: buildPayloadPlot(plotB),
      });
      setResult(res);
    } catch (err) {
      setResult(null);
      if (err?.plot === "plot_a" || err?.plot === "plot_b") {
        setPlotErrors({
          plot_a: err.plot === "plot_a" ? err.detail || err.message : "",
          plot_b: err.plot === "plot_b" ? err.detail || err.message : "",
        });
      } else {
        setGeneralError(err?.message || "Could not compare the two plots.");
      }
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel-card">
      <div className="panel-header">
        <h2>Compare Two Plots</h2>
        <span className="demo-chip">Synthetic estimates — comparison only, not advice</span>
      </div>
      <p className="muted-note">
        Compare model estimates, conformal ranges, reliability, and grouped SHAP drivers for two
        plots side by side via <code>POST /api/v1/valuation/compare</code>.
      </p>

      {localitiesError && (
        <ErrorNotice
          title="Backend unreachable"
          message={`Could not load localities (${localitiesError}). Showing static reference list; start the backend to run a comparison.`}
        />
      )}

      <form onSubmit={handleCompare} className="panel-form">
        <div className="compare-inputs-grid">
          <PlotInputColumn
            title="Plot A"
            state={plotA}
            onChange={setPlotA}
            localities={effectiveLocalities}
            plotError={plotErrors.plot_a}
          />
          <PlotInputColumn
            title="Plot B"
            state={plotB}
            onChange={setPlotB}
            localities={effectiveLocalities}
            plotError={plotErrors.plot_b}
          />
        </div>

        <div className="form-actions">
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? "Comparing..." : "Compare Plots"}
          </button>
        </div>
      </form>

      <ErrorNotice message={generalError} />

      {result && (
        <div className="result-box">
          <div className="compare-summary-card" role="region" aria-label="Comparison summary">
            <div className="evidence-inline-row" style={{ marginBottom: "0.45rem" }}>
              <h3 className="subsection-title" style={{ margin: 0 }}>
                Comparison Summary (Plot A vs Plot B)
              </h3>
              <EvidenceBadge
                kind="rule_based"
                sourceNote="Neutral difference summary and grouped SHAP deltas (Plot A minus Plot B)"
              />
            </div>

            <div className="metric-grid" style={{ marginBottom: "0.6rem" }}>
              <div className="metric-card">
                <div className="metric-label">Per sq ft Difference (A − B)</div>
                <div className="metric-value side-panel-value-sm">
                  {formatSignedInr(result.comparison.price_per_sqft_diff)} / sq ft (
                  {result.comparison.price_per_sqft_diff_pct > 0 ? "+" : ""}
                  {result.comparison.price_per_sqft_diff_pct}%)
                </div>
              </div>
              <div className="metric-card">
                <div className="metric-label">Total Estimate Difference (A − B)</div>
                <div className="metric-value side-panel-value-sm">
                  {formatSignedInr(result.comparison.total_price_diff)} (
                  {result.comparison.total_price_diff_pct > 0 ? "+" : ""}
                  {result.comparison.total_price_diff_pct}%)
                </div>
              </div>
              <div className="metric-card">
                <div className="metric-label">80% Range Overlap</div>
                <div className="metric-value side-panel-value-sm">
                  {result.comparison.overlap_80 ? "Overlapping" : "Not overlapping"}
                </div>
              </div>
            </div>

            <ul className="compare-summary-lines">
              {result.comparison.summary.map((line, idx) => (
                <li key={idx}>{line}</li>
              ))}
            </ul>

            <div className="compare-drivers-section">
              <div className="evidence-inline-row" style={{ marginBottom: "0.35rem" }}>
                <h4 className="comparables-title" style={{ margin: 0 }}>
                  What drives the difference (SHAP delta: Plot A − Plot B)
                </h4>
                <EvidenceBadge kind="rule_based" />
              </div>
              {result.comparison.top_drivers.length > 0 ? (
                <ul className="compare-drivers-list">
                  {result.comparison.top_drivers.map((drv) => (
                    <li key={drv.group_id} className="compare-driver-row">
                      <span>{drv.label}</span>
                      <span className="compare-driver-delta">
                        <strong>{formatSignedInr(drv.delta_inr_per_sqft)} / sq ft</strong>{" "}
                        <span className="muted-note">
                          (
                          {drv.direction === "higher_for_a"
                            ? "higher for Plot A"
                            : drv.direction === "higher_for_b"
                            ? "higher for Plot B"
                            : "no difference"}
                          )
                        </span>
                      </span>
                    </li>
                  ))}
                </ul>
              ) : (
                <p className="muted-note" style={{ margin: "0.25rem 0 0" }}>
                  {result.comparison.drivers_note ||
                    "No single feature group stands out; the plots are very similar."}
                </p>
              )}
              <p className="muted-note" style={{ margin: "0.35rem 0 0" }}>
                {result.comparison.drivers_footnote ||
                  "Small contributions can reflect interactions between features rather than a single cause."}
              </p>
            </div>

            <p className="muted-note" style={{ margin: "0.55rem 0 0" }}>
              {result.comparison.disclaimer}
            </p>
          </div>

          <div className="compare-results-grid">
            <PlotResultCard title="Plot A" plot={result.plot_a} />
            <PlotResultCard title="Plot B" plot={result.plot_b} />
          </div>
        </div>
      )}
    </section>
  );
}
