import React from "react";
import EvidenceBadge from "./EvidenceBadge";
import {
  NEWS_REPORT_BADGE_LABEL,
  getNewsNoteSourceDescription,
  getSourceLinkLabel,
  resolveEvidenceKindFromProvenance,
  shouldShowNewsNoteBadge,
} from "../utils/sourceProvenance";

function formatInr(value) {
  return Number(value).toLocaleString("en-IN", {
    maximumFractionDigits: 2,
    minimumFractionDigits: 2,
  });
}

function provenanceLabel(project) {
  if (project.source_kind === "approved_notice") {
    return `Approved notice - ${project.provenance_status || "unverified"}`;
  }
  return "Seeded - assumed/synthetic";
}

export default function SidePanelLocality({
  locality,
  projects = [],
  isMatchedFromDocument = false,
  onSimulateProject = null,
  onClose,
}) {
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
        {isMatchedFromDocument && (
          <span className="matched-doc-badge">
            Matched locality (centroid only — no parcel geometry)
          </span>
        )}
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
          <div className="metric-label evidence-inline-row">
            <span>Current Average Rate</span>
            <EvidenceBadge
              kind={resolveEvidenceKindFromProvenance(locality?.provenance)}
              sourceNote={
                locality?.provenance?.source_name ||
                "Locality average rate from current dataset"
              }
            />
          </div>
          <div className="metric-value">
            {hasAvgPrice ? `₹${formatInr(locality.avg_price_per_sqft)} / sq ft` : "API offline"}
          </div>
        </div>

        <div className="metric-card">
          <div className="metric-label evidence-inline-row">
            <span>Urban / Rural Classification</span>
            <EvidenceBadge
              kind="rule_based"
              sourceNote="Derived server-side from zone_type via rule-based mapping"
            />
          </div>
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

      <div className="linked-projects-section">
        <h4 className="linked-projects-heading">
          Linked projects ({projects.length})
        </h4>
        {projects.length === 0 ? (
          <p className="muted-note">No linked infrastructure projects for this locality.</p>
        ) : (
          <ul className="linked-projects-list">
            {projects.map((proj) => {
              const isApprovedNotice = proj.source_kind === "approved_notice";
              const canSimulate = Boolean(
                onSimulateProject && proj.simulator_status && proj.simulator_project_type
              );
              return (
                <li
                  key={`${proj.source_kind}-${proj.name}`}
                  className="linked-project-card"
                >
                  <div className="linked-project-name">{proj.name}</div>
                  <div className="linked-project-meta">
                    <span className="zone-chip">Status: {proj.status}</span>
                    <EvidenceBadge
                      kind={
                        proj.provenance
                          ? resolveEvidenceKindFromProvenance(proj.provenance, {
                              context: "project",
                            })
                          : "unverified"
                      }
                      sourceNote={
                        isApprovedNotice
                          ? `Approved notice promoted by reviewer (${proj.source_authority || "local queue"})`
                          : proj.note || "Seeded synthetic infrastructure project"
                      }
                    />
                    {shouldShowNewsNoteBadge(proj) && (
                      <EvidenceBadge
                        kind="news_note"
                        label={NEWS_REPORT_BADGE_LABEL}
                        sourceNote={getNewsNoteSourceDescription(proj)}
                      />
                    )}
                    {proj.source_url && (
                      <a
                        href={proj.source_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="external-link"
                      >
                        {getSourceLinkLabel(proj)} ↗
                      </a>
                    )}
                  </div>
                  {canSimulate && (
                    <button
                      type="button"
                      className="btn-simulate-sm"
                      onClick={() => onSimulateProject(proj)}
                    >
                      Simulate in What-If →
                    </button>
                  )}
                </li>
              );
            })}
          </ul>
        )}
      </div>

      <p className="muted-note" style={{ marginTop: "0.9rem" }}>
        Average rate aggregated from synthetic demo parcel dataset; urban/rural classification is
        derived server-side from <code>zone_type</code>.
      </p>
    </aside>
  );
}
