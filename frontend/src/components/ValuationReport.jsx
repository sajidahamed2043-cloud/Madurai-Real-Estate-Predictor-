import React, { useMemo, useState } from "react";
import { fetchReportMetaWithClient } from "../api/httpClient";
import { EVIDENCE_KINDS } from "../data/evidenceKinds";
import { useApiRequest } from "../hooks/useApiRequest";
import {
  scenarioMatchesValuation,
  screeningMatchesValuation,
} from "../utils/reportMatching";
import {
  resolveEvidenceKindFromProvenance,
  resolveGuidelineEvidenceKind,
} from "../utils/sourceProvenance";
import { mapScreeningStatusLabel } from "../verify/verifyLogic";
import EvidenceBadge from "./EvidenceBadge";
import ReliabilityCard from "./ReliabilityCard";
import { ErrorState, LoadingState, OfflineState } from "./RequestStates";
import ThreeWayComparison from "./ThreeWayComparison";

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

function formatVerdictLabel(verdict) {
  return String(verdict || "").replace(/_/g, " ").toUpperCase();
}

function screeningStatusMeta(status) {
  const label = mapScreeningStatusLabel(status);
  if (label === "Matched") {
    return { cls: "screening-status screening-status-matched", icon: "✓", label };
  }
  if (label === "Needs attention") {
    return { cls: "screening-status screening-status-attention", icon: "!", label };
  }
  return { cls: "screening-status screening-status-cannot", icon: "?", label };
}

export default function ValuationReport({
  valuation = null,
  scenario = null,
  screening = null,
  onBack = null,
}) {
  const [generatedAt] = useState(() => new Date().toLocaleString());
  const metaReq = useApiRequest(
    ({ signal }) => fetchReportMetaWithClient({ signal }),
    { immediate: true }
  );
  const meta = metaReq.data;

  const inputs = valuation?.inputs || null;
  const result = valuation?.result || null;
  const hasAsking = result?.asking_price_per_sqft != null;
  const hasGuideline = Boolean(result?.guideline && result.guideline.available);
  const showThreeWay = hasAsking && hasGuideline;
  const hasRawScenario = Boolean(scenario && scenario.available && scenario.scenarios);
  const showScenario = scenarioMatchesValuation(scenario, inputs);
  const scenarioOmittedMismatch = hasRawScenario && !showScenario;

  const hasRawScreening = Boolean(
    screening && screening.review_status === "confirmed" && Array.isArray(screening.checks)
  );
  const showScreening = screeningMatchesValuation(screening, inputs);
  const screeningOmittedMismatch = hasRawScreening && !showScreening;

  // Collect ONLY the evidence kinds that actually appear in this report
  const usedEvidenceKinds = useMemo(() => {
    const kinds = new Set([
      resolveEvidenceKindFromProvenance(result?.provenance),
      resolveEvidenceKindFromProvenance(result?.reliability?.provenance),
      resolveEvidenceKindFromProvenance(result?.comparables?.items?.[0]?.provenance),
    ]);
    if (hasAsking) {
      kinds.add("user_entered");
    }
    if (showThreeWay && result?.guideline) {
      kinds.add(resolveGuidelineEvidenceKind(result.guideline));
    }
    if (showScreening) {
      kinds.add("doc_confirmed");
    }
    return Array.from(kinds).filter((k) => Boolean(EVIDENCE_KINDS[k]));
  }, [hasAsking, showThreeWay, showScreening, result]);

  if (!valuation || !result || !inputs) {
    return (
      <section className="panel-card">
        <h2>Valuation Report</h2>
        <p className="muted-note">
          Run a valuation or fair-price check first to assemble a printable report.
        </p>
        {onBack && (
          <button type="button" className="btn-secondary" onClick={onBack}>
            Back to Valuation
          </button>
        )}
      </section>
    );
  }

  const areaNum = Number(inputs.areaSqft) || 0;
  const predicted = Number(result.predicted_price_per_sqft);
  const estimatedTotal = areaNum > 0 ? predicted * areaNum : null;
  const interval80Low = result.interval_80_low ?? result.band_low ?? null;
  const interval80High = result.interval_80_high ?? result.band_high ?? null;

  return (
    <div className="report-shell">
      <div className="report-actions no-print">
        {onBack && (
          <button type="button" className="btn-secondary" onClick={onBack}>
            Back to Valuation
          </button>
        )}
        <button
          type="button"
          className="btn-primary"
          aria-label="Print or save valuation report as PDF"
          onClick={() => window.print()}
        >
          Print / Save as PDF
        </button>
      </div>

      {(scenarioOmittedMismatch || screeningOmittedMismatch) && (
        <div className="muted-note no-print" role="status" style={{ marginBottom: "0.6rem" }}>
          {scenarioOmittedMismatch && (
            <div>Scenario results are for a different locality, so they are not included.</div>
          )}
          {screeningOmittedMismatch && (
            <div>
              Document screening results are for different plot inputs, so they are not included.
            </div>
          )}
        </div>
      )}

      <article className="report-sheet" aria-label="Printable valuation report">
        {/* 1. Header */}
        <header className="report-header">
          <div className="report-header-top">
            <div>
              <h1 className="report-title">
                {meta?.app_name || "Madurai Land Price Intelligence"} — Valuation Report
              </h1>
              <p className="report-subtitle">Generated: {generatedAt}</p>
            </div>
            <span className="demo-chip">Synthetic demo data only</span>
          </div>
        </header>

        {/* 2. Inputs (never raw coordinates) */}
        <section className="report-section">
          <h2 className="report-section-title">1. Plot Inputs</h2>
          <div className="report-kv-grid">
            <div className="report-kv">
              <span className="report-kv-label">Locality</span>
              <strong>{inputs.localityName}</strong>
            </div>
            <div className="report-kv">
              <span className="report-kv-label">Land Type</span>
              <strong className="land-type-cell">{inputs.landType}</strong>
            </div>
            <div className="report-kv">
              <span className="report-kv-label">Area</span>
              <strong>{Number(inputs.areaSqft).toLocaleString("en-IN")} sq ft</strong>
            </div>
            <div className="report-kv">
              <span className="report-kv-label">Road Width</span>
              <strong>{inputs.roadWidthFt} ft</strong>
            </div>
            {hasAsking && (
              <div className="report-kv">
                <span className="report-kv-label evidence-inline-row">
                  <span>Asking Price</span>
                  <EvidenceBadge kind="user_entered" />
                </span>
                <strong>₹{formatInr(result.asking_price_per_sqft)} / sq ft</strong>
              </div>
            )}
          </div>
        </section>

        {/* 3. Estimate */}
        <section className="report-section">
          <h2 className="report-section-title">2. Model Estimate &amp; Conformal Ranges</h2>
          <div className="metric-grid">
            <div className="metric-card">
              <div className="metric-label evidence-inline-row">
                <span>Predicted Price / sq ft</span>
                <EvidenceBadge kind="ml_estimate" />
              </div>
              <div className="metric-value">₹{formatInr(predicted)}</div>
            </div>
            {estimatedTotal != null && (
              <div className="metric-card">
                <div className="metric-label evidence-inline-row">
                  <span>Estimated Total ({areaNum.toLocaleString("en-IN")} sq ft)</span>
                  <EvidenceBadge kind="ml_estimate" />
                </div>
                <div className="metric-value side-panel-value-sm">
                  ₹{formatInr(estimatedTotal)}
                </div>
              </div>
            )}
            {interval80Low != null && interval80High != null && (
              <div className="metric-card">
                <div className="metric-label evidence-inline-row">
                  <span>80% Typical Range</span>
                  <EvidenceBadge kind="ml_estimate" />
                </div>
                <div className="metric-value side-panel-value-sm">
                  ₹{formatInr(interval80Low)} – ₹{formatInr(interval80High)} / sq ft
                </div>
              </div>
            )}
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
          {result.verdict && (
            <div className="verdict-row" style={{ marginTop: "0.5rem" }}>
              <span className={`verdict-badge verdict-${result.verdict}`}>
                {formatVerdictLabel(result.verdict)}
              </span>
              <EvidenceBadge kind="rule_based" />
              <span className="verdict-meta">
                Gap vs model: {result.price_gap_pct > 0 ? "+" : ""}
                {result.price_gap_pct}%
              </span>
            </div>
          )}
        </section>

        {/* 4. Reliability & Comparables */}
        {(result.reliability || result.comparables) && (
          <section className="report-section">
            <h2 className="report-section-title">3. Reliability &amp; Comparable Synthetic Parcels</h2>
            <ReliabilityCard
              reliability={result.reliability}
              comparables={result.comparables}
              predictedPrice={predicted}
            />
          </section>
        )}

        {/* 5. Three-Way Comparison (only when guideline available + asking price given) */}
        {showThreeWay && (
          <section className="report-section">
            <h2 className="report-section-title">Three-Way Price Comparison</h2>
            <ThreeWayComparison
              guideline={result.guideline}
              askingPrice={result.asking_price_per_sqft}
              predictedPrice={predicted}
              interval80Low={interval80Low}
              interval80High={interval80High}
            />
          </section>
        )}

        {/* 6. Scenario Overlay Summary (only if run) */}
        {showScenario && (
          <section className="report-section">
            <div className="evidence-inline-row" style={{ marginBottom: "0.4rem" }}>
              <h2 className="report-section-title" style={{ margin: 0 }}>
                Infrastructure Scenario Overlay ({scenario.locality_name})
              </h2>
              <EvidenceBadge kind="rule_based" />
            </div>
            <div className="scenario-grid">
              {(["low", "base", "high"]).map((key) => {
                const sc = scenario.scenarios[key];
                return (
                  <div key={key} className="scenario-card">
                    <span className="scenario-card-label">{key.toUpperCase()} Scenario</span>
                    <div className="scenario-card-price">
                      ₹{formatInr(sc.projected_price_per_sqft)}
                      <span className="scenario-card-unit"> / sq ft</span>
                    </div>
                    <div className="scenario-card-uplift">
                      +{sc.combined_uplift_pct.toFixed(2)}% assumed uplift
                    </div>
                  </div>
                );
              })}
            </div>
            {scenario.snapshot_disclosure && (
              <p className="muted-note" style={{ margin: "0.35rem 0 0" }}>
                {scenario.snapshot_disclosure}
              </p>
            )}
          </section>
        )}

        {/* 7. Document Consistency Checklist (only if confirmed & screened; no OCR or owner info) */}
        {showScreening && (
          <section className="report-section">
            <div className="evidence-inline-row" style={{ marginBottom: "0.4rem" }}>
              <h2 className="report-section-title" style={{ margin: 0 }}>
                Patta / Chitta Consistency Checklist (Document #{screening.document_id})
              </h2>
              <EvidenceBadge kind="doc_confirmed" />
              <EvidenceBadge kind="rule_based" />
            </div>
            <ul className="screening-list">
              {screening.checks.map((chk) => {
                const sm = screeningStatusMeta(chk.status);
                return (
                  <li key={chk.id} className="screening-item">
                    <div className="screening-item-top">
                      <strong className="screening-item-label">{chk.label}</strong>
                      <span className={sm.cls}>
                        <span aria-hidden="true">{sm.icon}</span> {sm.label}
                      </span>
                    </div>
                    <p className="screening-item-detail">{chk.detail}</p>
                  </li>
                );
              })}
            </ul>
            <p className="muted-note" style={{ margin: "0.35rem 0 0" }}>
              {screening.disclaimer}
            </p>
          </section>
        )}

        {/* 8. Evidence Key (only kinds that appear in this report) */}
        <section className="report-section">
          <h2 className="report-section-title">Evidence Key (Provenance Badges Used)</h2>
          <ul className="report-evidence-list">
            {usedEvidenceKinds.map((kind) => (
              <li key={kind} className="report-evidence-row">
                <EvidenceBadge kind={kind} />
                <span>{EVIDENCE_KINDS[kind].meaning}</span>
              </li>
            ))}
          </ul>
        </section>

        {/* 9. Model & Data */}
        <section className="report-section">
          <h2 className="report-section-title">Model &amp; Data Metadata</h2>
          {metaReq.state === "loading" && (
            <LoadingState label="Loading model and data metadata…" compact />
          )}
          {metaReq.state === "offline" && (
            <OfflineState
              message="Backend is offline — model metadata could not be loaded."
              onRetry={metaReq.retry}
            />
          )}
          {metaReq.state === "error" && (
            <ErrorState
              error={metaReq.error}
              fallbackMessage="Could not load model metadata."
              onRetry={metaReq.retry}
            />
          )}
          {meta && (
            <div className="report-kv-grid">
              <div className="report-kv">
                <span className="report-kv-label">Model</span>
                <strong>
                  {meta.model_name} ({meta.model_version})
                </strong>
              </div>
              <div className="report-kv">
                <span className="report-kv-label">Trained On</span>
                <strong>{meta.trained_on}</strong>
              </div>
              {meta.conformal_method && (
                <div className="report-kv">
                  <span className="report-kv-label">Conformal Calibration</span>
                  <strong>
                    {meta.conformal_method} (n={meta.n_calibration})
                  </strong>
                </div>
              )}
              <div className="report-kv">
                <span className="report-kv-label">Project Snapshot Date</span>
                <strong>{meta.project_snapshot_as_of_date}</strong>
              </div>
              {meta.guideline_as_of_range && (
                <div className="report-kv">
                  <span className="report-kv-label">Guideline Values Date Range</span>
                  <strong>
                    {meta.guideline_as_of_range.min} to {meta.guideline_as_of_range.max}
                  </strong>
                </div>
              )}
              <div className="report-kv">
                <span className="report-kv-label">Reliability Thresholds</span>
                <strong>{meta.reliability_thresholds_version}</strong>
              </div>
            </div>
          )}
        </section>

        {/* 10. Disclaimers & 11. Limitations */}
        {meta && (
          <>
            <section className="report-section">
              <h2 className="report-section-title">Disclaimers</h2>
              <ul className="report-bullet-list">
                {meta.disclaimers.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </section>
            <section className="report-section">
              <h2 className="report-section-title">Limitations</h2>
              <ul className="report-bullet-list">
                {meta.limitations.map((item, idx) => (
                  <li key={idx}>{item}</li>
                ))}
              </ul>
            </section>
          </>
        )}
      </article>
    </div>
  );
}
