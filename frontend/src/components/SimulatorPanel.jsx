import React, { useEffect, useMemo, useState } from "react";
import { simulateInfraUplift } from "../api/client";
import EvidenceBadge from "./EvidenceBadge";

const PROJECT_TYPES = [
  "road",
  "ring_road",
  "it_park",
  "metro_or_rail",
  "bus_terminal",
  "hospital",
  "school",
  "master_plan_change",
  "other",
];

const PROJECT_STATUSES = [
  "proposed",
  "approved",
  "under_construction",
  "completed",
];

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

export default function SimulatorPanel({ localities = [], prefill = null }) {
  const [localityId, setLocalityId] = useState("1");
  const [projectType, setProjectType] = useState("metro_or_rail");
  const [status, setStatus] = useState("approved");
  const [distanceKm, setDistanceKm] = useState("1.5");
  const [prefillSource, setPrefillSource] = useState(null);

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [result, setResult] = useState(null);

  useEffect(() => {
    if (!prefill) {
      return;
    }
    if (prefill.localityId != null) {
      setLocalityId(String(prefill.localityId));
    }
    if (prefill.projectType) {
      setProjectType(prefill.projectType);
    }
    if (prefill.status) {
      setStatus(prefill.status);
    }
    if (prefill.distanceKm != null) {
      setDistanceKm(String(prefill.distanceKm));
    }
    setPrefillSource(prefill);
    setResult(null);
    setError("");
  }, [prefill]);

  const selectedLocality = useMemo(
    () => localities.find((loc) => String(loc.locality_id) === String(localityId)) || null,
    [localities, localityId]
  );

  async function handleSimulate(e) {
    e.preventDefault();
    setLoading(true);
    setError("");
    try {
      const res = await simulateInfraUplift({
        locality_id: parseInt(localityId, 10),
        project_type: projectType,
        status,
        distance_km: parseFloat(distanceKm),
      });
      setResult(res);
    } catch (err) {
      setResult(null);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section className="panel-card">
      <div className="panel-header">
        <h2>Infrastructure What-If Simulator</h2>
        <span className="demo-chip">What-if: hypothetical project, not approved.</span>
      </div>
      <p className="muted-note">
        Simulates rule-based locality uplift on synthetic demo parcels via{" "}
        <code>POST /api/v1/simulation/infra-uplift</code>. Hypothetical scenario only — not an
        approved project or empirical forecast.
      </p>

      {prefillSource && (
        <div className="prefill-banner" role="status">
          Prefilled from linked project: <strong>{prefillSource.projectName}</strong> (
          {prefillSource.sourceKind === "approved_notice"
            ? `Approved notice - ${prefillSource.provenanceStatus || "unverified"}`
            : "Seeded - assumed/synthetic"}
          , distance {prefillSource.distanceKm} km from locality centroid).
          {Number(distanceKm) > 5.0 && (
            <div className="prefill-warning">
              Outside the 5 km modelled radius, no uplift expected.
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleSimulate} className="panel-form">
        <div className="form-grid">
          <label className="form-field">
            <span>Locality</span>
            {localities.length > 0 ? (
              <select
                value={localityId}
                onChange={(e) => setLocalityId(e.target.value)}
              >
                {localities.map((loc) => (
                  <option key={loc.locality_id} value={String(loc.locality_id)}>
                    {loc.locality_id} — {loc.locality_name}
                  </option>
                ))}
              </select>
            ) : (
              <input
                type="number"
                min="1"
                value={localityId}
                onChange={(e) => setLocalityId(e.target.value)}
                required
              />
            )}
          </label>

          <div className="form-field">
            <span>Classification (auto-derived)</span>
            <div className="readonly-field" aria-readonly="true">
              <span>{selectedLocality ? selectedLocality.zone_type : "—"}</span>
              {selectedLocality?.urban_rural && (
                <span
                  className={`classification-badge classification-${selectedLocality.urban_rural}`}
                >
                  {selectedLocality.urban_rural.toUpperCase()}
                </span>
              )}
            </div>
          </div>

          <label className="form-field">
            <span>Project Type</span>
            <select
              value={projectType}
              onChange={(e) => setProjectType(e.target.value)}
            >
              {PROJECT_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
          </label>

          <label className="form-field">
            <span>Project Status</span>
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              {PROJECT_STATUSES.map((s) => (
                <option key={s} value={s}>
                  {s}
                </option>
              ))}
            </select>
          </label>

          <label className="form-field">
            <span>Distance from Locality (km)</span>
            <input
              type="number"
              step="any"
              min="0"
              value={distanceKm}
              onChange={(e) => setDistanceKm(e.target.value)}
              required
            />
          </label>
        </div>

        <div className="form-actions">
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? "Simulating..." : "Run What-If Simulation"}
          </button>
        </div>
      </form>

      {error && <div className="alert-error">{error}</div>}

      {result && (
        <div className="result-box">
          <div className="whatif-callout">
            What-if: hypothetical project, not approved.
          </div>
          <div className="metric-grid">
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>Baseline Mean Price / sq ft</span>
                <EvidenceBadge
                  kind="ml_estimate"
                  sourceNote="Mean LightGBM prediction over synthetic parcels in the selected locality"
                />
              </div>
              <div className="metric-value">
                ₹{formatInr(result.baseline_mean_price)}
              </div>
            </div>
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>Simulated Mean Price / sq ft</span>
                <EvidenceBadge
                  kind="rule_based"
                  sourceNote={result.assumption_note}
                />
              </div>
              <div className="metric-value">
                ₹{formatInr(result.combined_mean_price)}
              </div>
            </div>
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>Projected Uplift</span>
                <EvidenceBadge
                  kind="rule_based"
                  sourceNote={result.assumption_note}
                />
              </div>
              <div className="metric-value effect-pos">
                +₹{formatInr(result.uplift_mean_amount)} (
                +{(result.uplift_fraction * 100).toFixed(2)}%)
              </div>
            </div>
          </div>
          <p className="muted-note">{result.assumption_note}</p>
        </div>
      )}
    </section>
  );
}
