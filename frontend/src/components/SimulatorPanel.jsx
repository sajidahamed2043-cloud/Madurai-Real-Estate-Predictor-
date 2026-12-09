import React, { useEffect, useMemo, useState } from "react";
import { simulateInfraScenarios } from "../api/client";
import EvidenceBadge from "./EvidenceBadge";

const PROJECT_TYPES = [
  "metro_or_rail",
  "ring_road",
  "road",
  "it_park",
  "bus_terminal",
  "hospital",
  "school",
  "master_plan_change",
  "airport",
  "industrial_corridor",
  "civic",
  "water_supply",
  "drainage",
  "other",
];

const PROJECT_STATUSES = [
  "announced",
  "tendered",
  "under_construction",
  "completed",
];

const SCENARIO_KEYS = [
  { key: "low", label: "Low Scenario" },
  { key: "base", label: "Base Scenario" },
  { key: "high", label: "High Scenario" },
];

const VALID_EVIDENCE_KINDS = new Set([
  "seeded_project",
  "notice_approved",
  "news_note",
  "rule_based",
  "synthetic",
]);

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

function formatStage(stage) {
  return String(stage || "").replace(/_/g, " ");
}

function resolveBadgeKind(provenanceKind) {
  if (VALID_EVIDENCE_KINDS.has(provenanceKind)) {
    return provenanceKind;
  }
  return "seeded_project";
}

export default function SimulatorPanel({
  localities = [],
  prefill = null,
  onScenarioResult = null,
}) {
  const [localityId, setLocalityId] = useState("1");
  const [areaSqft, setAreaSqft] = useState("");
  const [excludeSnapshotProjects, setExcludeSnapshotProjects] = useState(false);
  const [includeHypothetical, setIncludeHypothetical] = useState(false);
  const [hypoName, setHypoName] = useState("Hypothetical project");
  const [projectType, setProjectType] = useState("metro_or_rail");
  const [status, setStatus] = useState("tendered");
  const [distanceKm, setDistanceKm] = useState("1.5");
  const [prefillSource, setPrefillSource] = useState(null);

  const [activeScenario, setActiveScenario] = useState("base");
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
      const legacyMap = { proposed: "announced", approved: "tendered" };
      setStatus(legacyMap[prefill.status] || prefill.status);
    }
    if (prefill.distanceKm != null) {
      setDistanceKm(String(prefill.distanceKm));
    }
    if (prefill.projectName) {
      setHypoName(prefill.projectName);
    }
    setIncludeHypothetical(false);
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
      const payload = {
        locality_id: parseInt(localityId, 10),
        exclude_snapshot_projects: excludeSnapshotProjects,
      };
      const parsedArea = parseFloat(areaSqft);
      if (areaSqft.trim() !== "" && Number.isFinite(parsedArea) && parsedArea > 0) {
        payload.area_sqft = parsedArea;
      }
      if (includeHypothetical) {
        payload.hypothetical_project = {
          name: hypoName.trim() || "Hypothetical project",
          project_type: projectType,
          status,
          distance_km: parseFloat(distanceKm),
        };
      }
      const res = await simulateInfraScenarios(payload);
      setResult(res);
      if (onScenarioResult) {
        onScenarioResult(res);
      }
    } catch (err) {
      setResult(null);
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }

  const activeScenarioData =
    result?.available && result?.scenarios ? result.scenarios[activeScenario] : null;

  return (
    <section className="panel-card">
      <div className="panel-header">
        <h2>Infrastructure Scenario Overlay (What-If v2)</h2>
        <span className="demo-chip">Rule-based assumptions, not a forecast</span>
      </div>
      <p className="muted-note">
        Layers type-specific Low / Base / High scenario assumptions with distance decay and stage
        confidence onto the unchanged ML locality baseline via{" "}
        <code>POST /api/v1/simulation/scenarios</code>.
      </p>

      {prefillSource && (
        <div className="prefill-banner" role="status">
          Selected locality from project: <strong>{prefillSource.projectName}</strong> (
          {prefillSource.sourceKind === "approved_notice"
            ? `Approved notice - ${prefillSource.provenanceStatus || "unverified"}`
            : "Seeded - assumed/synthetic"}
          , distance {prefillSource.distanceKm} km from locality centroid).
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
            <span>Plot Area in sq ft (optional, for total)</span>
            <input
              type="number"
              step="any"
              min="1"
              placeholder="e.g. 2400"
              value={areaSqft}
              onChange={(e) => setAreaSqft(e.target.value)}
            />
          </label>
        </div>

        <label className="sim-hypo-toggle">
          <input
            type="checkbox"
            checked={excludeSnapshotProjects}
            onChange={(e) => setExcludeSnapshotProjects(e.target.checked)}
          />
          <span>Count only projects not already in the model snapshot</span>
        </label>

        <label className="sim-hypo-toggle">
          <input
            type="checkbox"
            checked={includeHypothetical}
            onChange={(e) => setIncludeHypothetical(e.target.checked)}
          />
          <span>Add a custom hypothetical project to this locality&apos;s scenario</span>
        </label>

        {includeHypothetical && (
          <div className="form-grid">
            <label className="form-field">
              <span>Hypothetical Project Name</span>
              <input
                type="text"
                value={hypoName}
                onChange={(e) => setHypoName(e.target.value)}
                required
              />
            </label>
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
              <span>Project Stage</span>
              <select value={status} onChange={(e) => setStatus(e.target.value)}>
                {PROJECT_STATUSES.map((s) => (
                  <option key={s} value={s}>
                    {formatStage(s)}
                  </option>
                ))}
              </select>
            </label>
            <label className="form-field">
              <span>Distance from Centroid (km)</span>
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
        )}

        <div className="form-actions">
          <button type="submit" className="btn-primary" disabled={loading}>
            {loading ? "Computing Scenarios..." : "Run Scenario Overlay"}
          </button>
        </div>
      </form>

      {error && <div className="alert-error">{error}</div>}

      {result && (
        <div className="result-box">
          <div className="metric-grid" style={{ marginBottom: "0.75rem" }}>
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>ML Baseline Mean Price / sq ft ({result.locality_name})</span>
                <EvidenceBadge
                  kind="ml_estimate"
                  sourceNote="Unchanged mean LightGBM prediction over synthetic parcels in this locality"
                />
              </div>
              <div className="metric-value">
                ₹{formatInr(result.baseline_price_per_sqft)}
              </div>
              {result.baseline_total != null && (
                <div className="muted-note" style={{ margin: "0.2rem 0 0" }}>
                  Baseline total ({result.area_sqft} sq ft): ₹{formatInr(result.baseline_total)}
                </div>
              )}
            </div>
          </div>

          {!result.available ? (
            <p className="muted-note" role="status">
              {result.note || "No linked projects for this locality."}
            </p>
          ) : (
            <>
              <div className="scenario-band-header">
                <div className="evidence-inline-row">
                  <h3 className="subsection-title" style={{ margin: 0 }}>
                    Low / Base / High Scenario Overlay ({result.project_count} linked project
                    {result.project_count === 1 ? "" : "s"})
                  </h3>
                  <EvidenceBadge
                    kind="rule_based"
                    sourceNote="Multiplicative rule-based scenario overlay; not an empirical forecast"
                  />
                </div>
              </div>

              <div className="scenario-grid" role="group" aria-label="Low, Base, and High scenarios">
                {SCENARIO_KEYS.map(({ key, label }) => {
                  const sc = result.scenarios[key];
                  const isActive = activeScenario === key;
                  return (
                    <button
                      key={key}
                      type="button"
                      className={`scenario-card ${isActive ? "scenario-card-active" : ""}`}
                      onClick={() => setActiveScenario(key)}
                      aria-pressed={isActive}
                    >
                      <div className="scenario-card-top">
                        <span className="scenario-card-label">{label}</span>
                        {isActive && <span className="scenario-active-tag">Selected</span>}
                      </div>
                      <div className="scenario-card-price">
                        ₹{formatInr(sc.projected_price_per_sqft)}
                        <span className="scenario-card-unit"> / sq ft</span>
                      </div>
                      <div className="scenario-card-uplift">
                        +{sc.combined_uplift_pct.toFixed(2)}% assumed uplift
                      </div>
                      {sc.projected_total != null && (
                        <div className="scenario-card-total">
                          Total: ₹{formatInr(sc.projected_total)}
                        </div>
                      )}
                      {sc.cap_applied && (
                        <span className="override-chip">
                          Cap applied ({sc.cap_pct}% max)
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>

              {activeScenarioData && (() => {
                const activeRows = activeScenarioData.contributions.filter(
                  (c) => Number(c.uplift_pct) > 0
                );
                const zeroRadiusCount =
                  activeScenarioData.zero_effect_count ??
                  activeScenarioData.contributions.filter(
                    (c) => !c.excluded_by_filter && Number(c.uplift_pct) <= 0
                  ).length;
                const excludedCount = activeScenarioData.contributions.filter(
                  (c) => c.excluded_by_filter
                ).length;

                return (
                  <div className="scenario-table-section">
                    <h4 className="comparables-title" style={{ marginBottom: "0.4rem" }}>
                      Per-Project Contributions ({activeScenario.toUpperCase()} scenario)
                    </h4>
                    {activeRows.length > 0 ? (
                      <div className="reliability-table-wrap">
                        <table className="data-table comparables-table">
                          <thead>
                            <tr>
                              <th>Project</th>
                              <th>Type</th>
                              <th>Stage</th>
                              <th className="num-col">Distance (km)</th>
                              <th className="num-col">Uplift</th>
                            </tr>
                          </thead>
                          <tbody>
                            {activeRows.map((c, idx) => (
                              <tr key={`${c.name}-${idx}`}>
                                <td>
                                  <div className="scenario-proj-cell">
                                    <span>{c.name}</span>
                                    <EvidenceBadge kind={resolveBadgeKind(c.provenance_kind)} />
                                    {c.in_model_snapshot && (
                                      <span className="override-chip">In model snapshot</span>
                                    )}
                                  </div>
                                </td>
                                <td>
                                  {c.resolved_type}
                                  {c.fallback_used && (
                                    <span className="muted-note"> (generic fallback)</span>
                                  )}
                                </td>
                                <td className="land-type-cell">{formatStage(c.canonical_stage)}</td>
                                <td className="num-col">{c.distance_km.toFixed(2)}</td>
                                <td className="num-col">+{c.uplift_pct.toFixed(2)}%</td>
                              </tr>
                            ))}
                          </tbody>
                        </table>
                      </div>
                    ) : (
                      <p className="muted-note" style={{ margin: "0.25rem 0" }}>
                        No projects contributed uplift under the current filter.
                      </p>
                    )}
                    {zeroRadiusCount > 0 && (
                      <p className="muted-note" style={{ margin: "0.4rem 0 0" }}>
                        {zeroRadiusCount} linked project{zeroRadiusCount === 1 ? "" : "s"} had no
                        effect (beyond their decay radius).
                      </p>
                    )}
                    {excludedCount > 0 && (
                      <p className="muted-note" style={{ margin: "0.2rem 0 0" }}>
                        {excludedCount} seeded snapshot project{excludedCount === 1 ? "" : "s"}{" "}
                        excluded by filter.
                      </p>
                    )}
                  </div>
                );
              })()}

              {Array.isArray(result.assumptions_used) && result.assumptions_used.length > 0 && (
                <details className="scenario-assumptions">
                  <summary className="scenario-assumptions-summary">
                    Assumptions used ({result.assumptions_used.length} project type
                    {result.assumptions_used.length === 1 ? "" : "s"})
                  </summary>
                  <div className="reliability-table-wrap" style={{ marginTop: "0.45rem" }}>
                    <table className="data-table comparables-table">
                      <thead>
                        <tr>
                          <th>Type</th>
                          <th className="num-col">Low / Base / High (%)</th>
                          <th>Decay</th>
                          <th>Source Note</th>
                        </tr>
                      </thead>
                      <tbody>
                        {result.assumptions_used.map((a) => (
                          <tr key={a.project_type}>
                            <td>
                              <code>{a.project_type}</code>
                            </td>
                            <td className="num-col">
                              {a.uplift_low_pct}% / {a.uplift_base_pct}% / {a.uplift_high_pct}%
                            </td>
                            <td>
                              {a.decay_radius_km} km ({a.decay_shape})
                            </td>
                            <td>{a.source_note}</td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                </details>
              )}
            </>
          )}

          <p className="muted-note" style={{ marginTop: "0.65rem", marginBottom: 0 }}>
            {result.snapshot_disclosure ||
              "Baseline already reflects the seeded project snapshot, so scenario uplift on those projects may partly overlap with it."}
          </p>

          {Array.isArray(result.disclaimers) && result.disclaimers.length > 0 && (
            <ul className="scenario-disclaimers">
              {result.disclaimers.map((d, idx) => (
                <li key={idx}>{d}</li>
              ))}
            </ul>
          )}
        </div>
      )}
    </section>
  );
}
